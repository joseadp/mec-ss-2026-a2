# Part 2 Controller - Form that stores and displays text (Part 1.2)
from flask import Blueprint, render_template, request, current_app, session
import psycopg2
from utils.database import get_db
from utils.auth import login_required, is_valid_csrf_token

part2_bp = Blueprint('part2', __name__)

# Number of submissions shown in the output boxes.
OUTPUT_BOX_SIZE = 4

# Upper bound on accepted message length, so inputs match the database column.
MAX_MESSAGE_LENGTH = 256


def last_messages():
    """This user's last submitted texts, newest first ([] if the database fails)."""
    try:
        conn = get_db()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT message FROM messages WHERE author = %s ORDER BY message_id DESC LIMIT %s",
                (session['user'], OUTPUT_BOX_SIZE),
            )
            return [row[0] for row in cur.fetchall()]
        finally:
            conn.close()
    except psycopg2.Error:
        current_app.logger.exception("Could not load messages")
        return []


@part2_bp.route("/vulnerable_form", methods=['GET'])
@login_required
def vulnerable_form():
    """Render the Part 1.2 page (only for logged-in users)"""
    return render_template("part2.html")


@part2_bp.route("/part2_vulnerable", methods=['GET', 'POST'])
@login_required
def part2_vulnerable():
    """Part 1.2 - VULNERABLE form. Insecure on purpose; every weakness is marked VULN."""
    # VULN: the form uses GET, so the submitted text ends up in the URL, browser history and access logs.
    data = request.args if request.method == 'GET' else request.form
    text = data.get('v_text', '')
    author = session['user']

    # VULN: submitted text written to the log in plaintext.
    current_app.logger.info("v_text -> " + text)

    # VULN: no CSRF token.

    # VULN: SQL injection - user input is concatenated into the INSERT.
    # e.g. text = "x'), ('attacker', (SELECT string_agg(message, ' | ') FROM messages)) --"
    # lets the submission query the whole output table (WHERE/LIMIT also work in the subquery).
    query = "INSERT INTO messages (author, message) VALUES ('" + author + "', '" + text + "')"

    conn = get_db()
    try:
        cur = conn.cursor()
        try:
            cur.execute(query)
            conn.commit()
            error = None
        except Exception as e:
            conn.rollback()
            # VULN: database error and query shown to the user (helps error-based SQL injection).
            error = "Database error: " + str(e) + "<br>Query: " + query
    finally:
        conn.close()

    return render_template("part2.html", messages=last_messages(), raw=True, v_message=error)


@part2_bp.route("/part2_correct", methods=['POST'])
@login_required
def part2_correct():
    """Part 1.2 - CORRECT form"""
    author = session['user']
    text = request.form.get('c_text', '').strip()

    # CSRF: the form must carry this session's anti-CSRF token.
    if not is_valid_csrf_token(request.form.get('csrf_token')):
        current_app.logger.warning("Message rejected: missing or invalid CSRF token")
        return render_template("part2.html", messages=last_messages(), c_message="Your session expired. Please try again."), 400

    # Server-side validation of length (the textarea's maxlength is not enforced on the client alone).
    if not text:
        return render_template("part2.html", messages=last_messages(), c_message="Message cannot be empty.")
    if len(text) > MAX_MESSAGE_LENGTH:
        return render_template("part2.html", messages=last_messages(), c_message="Message must be at most %d characters." % MAX_MESSAGE_LENGTH)
    # PostgreSQL text can't contain NUL; psycopg2 raises ValueError (not psycopg2.Error) for it.
    if '\x00' in text:
        return render_template("part2.html", messages=last_messages(), c_message="Message contains invalid characters.")

    try:
        conn = get_db()
        try:
            cur = conn.cursor()
            # Parameterized query: input is never part of the SQL text.
            cur.execute("INSERT INTO messages (author, message) VALUES (%s, %s)", (author, text))
            conn.commit()
        finally:
            conn.close()  # also rolls back if the commit was not reached
    except psycopg2.Error:
        # Includes connection failures. Details go to the log only, never to the user.
        # Content is not logged in plaintext.
        current_app.logger.exception("Database error during message submission")
        return render_template("part2.html", messages=last_messages(), c_message="Submission failed. Please try again later.")

    current_app.logger.info("Message submitted by %r", author)
    return render_template("part2.html", messages=last_messages(), c_message="Message submitted successfully.")
