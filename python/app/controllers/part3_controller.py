# Part 3 Controller
from flask import Blueprint, render_template, request, current_app
import psycopg2
from utils.auth import login_required
from utils.book_search import parse_filters, build_query, build_query_vulnerable, run_query, SearchError

part3_bp = Blueprint('part3', __name__)


@part3_bp.before_request
@login_required
def require_login():
    """Login required for all routes"""
    return None


@part3_bp.route("/part3.html", methods=['GET'])
def part3():
    """Render the part3 page"""
    return render_template("part3.html")


@part3_bp.route("/part3_vulnerable", methods=['GET', 'POST'])
def part3_vulnerable():
    """VULNERABLE book search"""
    args = request.values
    sql = build_query_vulnerable(args)
    # VULN: raw user input (inside the query) written to the log.
    current_app.logger.info("Vulnerable search: " + sql)

    # VULN: search term shown without escaping (reflected XSS)
    message = "Results for: " + args['v_search_input'] if args.get('v_search_input') else None
    try:
        books = run_query(sql)
    except Exception as e:
        # VULN: database error and query shown to the user
        return render_template("part3.html", raw=True, message="Database error: " + str(e) + "<br>Query: " + sql)

    return render_template("part3.html", books=books, summaries=args.get('v_sp_m', '1') == '1', raw=True, message=message)


@part3_bp.route("/part3_correct", methods=['GET'])
def part3_correct():
    """Secure book search"""
    try:
        filters = parse_filters(request.args)
    except SearchError as e:
        return render_template("part3.html", message=str(e))

    sql, params = build_query(filters)
    try:
        books = run_query(sql, params)
    except psycopg2.Error:
        # Details only in the log
        current_app.logger.exception("Book search failed")
        return render_template("part3.html", message="Search is unavailable. Please try again later.")

    return render_template("part3.html", books=books, summaries=filters['summaries'])
