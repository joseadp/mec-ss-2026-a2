# Add Book Controller - extra feature (group of two): add books to the catalog.
#
# This feature exists in two versions, like the others. The VULNERABLE version is
# built to demonstrate a SECOND-ORDER SQL injection:
#
#   1. /add_book_vulnerable stores the book with a PARAMETERISED insert, so the
#      store itself is safe - there is no injection at insert time (first order).
#   2. The catalog summary, rebuilt every time anyone opens /add_book, reads each
#      stored `category` back FROM THE DATABASE and concatenates it into a new
#      query. That read-back is the injection sink.
#
# So a category stored earlier (e.g. "x' UNION SELECT password FROM users --")
# lies dormant in the table and then executes on a LATER request, when some other
# user simply opens the page. Every weakness is marked VULN.
from decimal import Decimal, InvalidOperation
from flask import Blueprint, render_template, request, current_app, session
import psycopg2
from utils.database import get_db
from utils.auth import login_required, is_valid_csrf_token

addbook_bp = Blueprint('addbook', __name__)

# Whitelist used by the CORRECT form only.
CATEGORIES = ['Programming', 'Databases', 'HTML & Web design']

# Sizes of the matching columns in the books table.
MAX_TITLE = 128
MAX_AUTHORS = 256
MAX_CATEGORY = 128
MAX_PRICE = 999999.99


@addbook_bp.before_request
@login_required
def require_login():
    """Login required for all add-book routes (the feature is only for logged-in users)."""
    return None


# --------------------------------------------------------------------------- #
# Catalog summary - the two versions of the read-back that the page displays.
# --------------------------------------------------------------------------- #

def vulnerable_summary():
    """VULN (second-order SQLi sink).

    For every distinct category already in the table, show the most expensive
    book's title. The category value comes from the DATABASE and is concatenated
    straight into the query, so a payload stored via the vulnerable form runs here.
    """
    conn = get_db()
    conn.autocommit = True  # each summary query is independent; an error must not poison the next
    rows = []
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT category FROM books WHERE category IS NOT NULL ORDER BY category")
        categories = [r[0] for r in cur.fetchall()]
        for category in categories:
            # VULN: stored value concatenated into SQL. The INSERT was safe; the sink is HERE.
            query = "SELECT title FROM books WHERE category = '" + category + "' ORDER BY price DESC LIMIT 1"
            try:
                cur.execute(query)
                result = cur.fetchone()
                rows.append({'category': category, 'featured': result[0] if result else '(none)'})
            except psycopg2.Error as e:
                # VULN: the database error (and the query) are shown to the user.
                rows.append({'category': category, 'featured': 'DB error: ' + str(e).strip() +
                             ' | Query: ' + query, 'error': True})
    finally:
        conn.close()
    return rows


def correct_summary():
    """Same feature, done safely: the category is a bound parameter, never SQL text."""
    conn = get_db()
    rows = []
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT category FROM books WHERE category IS NOT NULL ORDER BY category")
        categories = [r[0] for r in cur.fetchall()]
        for category in categories:
            cur.execute(
                "SELECT title FROM books WHERE category = %s ORDER BY price DESC LIMIT 1",
                (category,),
            )
            result = cur.fetchone()
            rows.append({'category': category, 'featured': result[0] if result else '(none)'})
    finally:
        conn.close()
    return rows


def render_page(summary, status=200, **context):
    """Render the Add Book page with one catalog summary (vulnerable_summary or correct_summary)."""
    try:
        rows = summary()
    except psycopg2.Error:
        current_app.logger.exception("Catalog summary failed")
        rows = []
    return render_template(
        "addbook.html",
        categories=CATEGORIES,
        summary=rows,
        raw=summary is vulnerable_summary,
        **context,
    ), status


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #

@addbook_bp.route("/add_book", methods=['GET'])
def add_book():
    """Render the Add Book page (both forms + the vulnerable catalog summary)."""
    return render_page(vulnerable_summary)


@addbook_bp.route("/add_book_vulnerable", methods=['GET', 'POST'])
def add_book_vulnerable():
    """VULNERABLE add-book form.

    The INSERT is parameterised, so storing the book is safe. The vulnerability is
    second order: the stored category is later concatenated into SQL by the catalog
    summary above. There is no validation and no CSRF token.
    """
    # VULN: no CSRF token, and GET is accepted too, so a simple link can add a book.
    # VULN: no validation of any field.
    data = request.values
    title = data.get('v_title', '')
    authors = data.get('v_authors', '')
    category = data.get('v_category', '')
    price = data.get('v_price', '') or None

    error = None
    if title:
        conn = get_db()
        try:
            cur = conn.cursor()
            # The store itself is parameterised (safe). The danger is what later reads `category`.
            cur.execute(
                "INSERT INTO books (title, authors, category, price) VALUES (%s, %s, %s, %s)",
                (title, authors or None, category or None, price),
            )
            conn.commit()
        except psycopg2.Error as e:
            conn.rollback()
            # VULN: database error shown to the user.
            error = "Database error: " + str(e).strip()
        finally:
            conn.close()

    return render_page(vulnerable_summary, v_message=error)


@addbook_bp.route("/add_book_correct", methods=['POST'])
def add_book_correct():
    """CORRECT add-book form: CSRF token, whitelisted category, validated input,
    parameterised insert - and the summary that reads it back is parameterised too."""
    # CSRF: the form must carry this session's anti-CSRF token.
    if not is_valid_csrf_token(request.form.get('csrf_token')):
        current_app.logger.warning("Add book rejected: missing or invalid CSRF token")
        return render_page(correct_summary, c_message="Your session expired. Please try again.", c_ok=False, status=400)

    title = request.form.get('c_title', '').strip()
    authors = request.form.get('c_authors', '').strip()
    category = request.form.get('c_category', '')
    price_raw = request.form.get('c_price', '').strip()

    if not title or len(title) > MAX_TITLE:
        return render_page(correct_summary, c_message="Title is required (at most %d characters)." % MAX_TITLE, c_ok=False)
    if len(authors) > MAX_AUTHORS:
        return render_page(correct_summary, c_message="Authors field is too long.", c_ok=False)
    if category and category not in CATEGORIES:
        return render_page(correct_summary, c_message="Please choose a category from the list.", c_ok=False)

    price = None
    if price_raw:
        try:
            # Decimal matches NUMERIC(8,2), no float rounding
            price = Decimal(price_raw).quantize(Decimal('0.01'))
        except InvalidOperation:
            return render_page(correct_summary, c_message="Price must be a number.", c_ok=False)
        if not price.is_finite() or price < 0 or price > MAX_PRICE:
            return render_page(correct_summary, c_message="Price is out of range.", c_ok=False)

    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO books (title, authors, category, price) VALUES (%s, %s, %s, %s)",
            (title, authors or None, category or None, price),
        )
        conn.commit()
    except psycopg2.Error:
        conn.rollback()
        current_app.logger.exception("Database error while adding a book")
        return render_page(correct_summary, c_message="Could not add the book. Please try again later.", c_ok=False)
    finally:
        conn.close()

    current_app.logger.info("Book added by %r", session.get('user'))
    return render_page(correct_summary, c_message="Book added successfully.", c_ok=True)
