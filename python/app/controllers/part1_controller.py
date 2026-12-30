# Part 1 Controller - Authentication (Part 1.1)
from flask import Blueprint, render_template, request, current_app, session, redirect, url_for, flash
import psycopg2
from utils.database import get_db
from utils.auth import (
    verify_password, burn_hash_time, validate_username,
    is_locked_out, record_failed_login, clear_failed_logins, is_valid_csrf_token,
)
from controllers.twofa_controller import start_pending_login

part1_bp = Blueprint('part1', __name__)

# Upper bound on accepted password length, so huge inputs can't be used to waste server time.
MAX_PASSWORD_LENGTH = 1024
LOGIN_FAILED = "Invalid username or password."


@part1_bp.route("/sign_in", methods=['GET'])
def login():
    """Render the login page"""
    return render_template("part1.html")


@part1_bp.route("/part1.html", methods=['GET'])
def part1_html():
    """Render the part1/login page (legacy route)"""
    return render_template("part1.html")


@part1_bp.route("/part1_vulnerable", methods=['GET', 'POST'])
def part1_vulnerable():
    """Part 1.0 - VULNERABLE login. Insecure on purpose; every weakness is marked VULN."""
    # VULN: the form uses GET, so the password ends up in the URL, browser history and access logs.
    data = request.args if request.method == 'GET' else request.form
    username = data.get('v_username', '')
    password = data.get('v_password', '')
    remember = data.get('v_remember')

    # VULN: credentials written to the log in plaintext.
    current_app.logger.info("v_password  -> " + password)
    current_app.logger.info("v_username  -> " + username)
    current_app.logger.info("v_remember  -> " + str(remember))

    # VULN: no CSRF token and no limit on failed attempts (brute force).

    # VULN: SQL injection - user input is concatenated into the query.
    query = "SELECT username, password, salt FROM users WHERE username = '" + username + "'"
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(query)
        row = cur.fetchone()
    except Exception as e:
        # VULN: database error and query shown to the user (helps error-based SQL injection).
        return render_template("part1.html", v_message="Database error: " + str(e) + "<br>Query: " + query)
    finally:
        conn.close()

    # VULN: different messages reveal whether a username exists (user enumeration).
    # VULN: the username is put into HTML that the template renders unescaped (reflected XSS).
    if row is None:
        message = "Login failed: user <b>" + username + "</b> does not exist."
    elif not verify_password(password, row[2], row[1]):
        message = "Login failed: wrong password for user <b>" + username + "</b>."
    else:
        # VULN: 2FA is never checked, so the password alone logs in to an account that enabled it.
        session['user'] = row[0]
        session.permanent = bool(remember)
        message = "Login successful. Welcome, <b>" + row[0] + "</b>!"

    return render_template("part1.html", v_message=message)


@part1_bp.route("/part1_correct", methods=['POST'])
def part1_correct():
    """Part 1.1 - CORRECT login"""
    username = request.form.get('c_username', '').strip()
    password = request.form.get('c_password', '')
    remember = request.form.get('c_remember') is not None

    def result(message, success=False, status=200):
        return render_template("part1.html", c_message=message, c_success=success), status

    # Login CSRF: the form must carry this session's anti-CSRF token.
    if not is_valid_csrf_token(request.form.get('csrf_token')):
        current_app.logger.warning("Login rejected: missing or invalid CSRF token")
        return result("Your session expired. Please try again.", status=400)

    valid_username, _ = validate_username(username)
    if not valid_username or not password or len(password) > MAX_PASSWORD_LENGTH:
        return result(LOGIN_FAILED)

    # Brute-force protection. Applies to any username, so it reveals nothing about which ones exist.
    if is_locked_out(username):
        current_app.logger.warning("Login refused for %r: too many failed attempts", username)
        return result("Too many failed attempts. Please try again in a few minutes.", status=429)

    conn = get_db()
    try:
        cur = conn.cursor()
        # Parameterized query: input is never part of the SQL text.
        # row[3]: whether the user enabled 2FA
        cur.execute("SELECT u.username, u.password, u.salt, t.username IS NOT NULL FROM users u "
                    "LEFT JOIN user_totp t ON t.username = u.username WHERE u.username = %s", (username,))
        row = cur.fetchone()
    except psycopg2.Error:
        # Details go to the log only, never to the user.
        current_app.logger.exception("Database error during login")
        return result("Login is temporarily unavailable. Please try again later.", status=500)
    finally:
        conn.close()

    if row is None:
        burn_hash_time(password)  # same work as a real check, so timing doesn't reveal unknown users
        authenticated = False
    else:
        authenticated = verify_password(password, row[2], row[1])  # constant-time comparison

    # Same message whether the username or the password was wrong.
    if not authenticated:
        record_failed_login(username)
        current_app.logger.info("Failed login for %r", username)  # %r escapes newlines (no log forging)
        return result(LOGIN_FAILED)

    # 2FA enabled: the password alone does not log in. The failure counter is kept
    # until the code is right, so re-entering the password doesn't reset the lockout.
    if row[3]:
        return start_pending_login(row[0], remember)

    clear_failed_logins(username)
    session.clear()  # start a fresh session on login, dropping anything set before authentication
    session['user'] = row[0]
    session.permanent = remember  # "Remember me": cookie lasts PERMANENT_SESSION_LIFETIME, else until browser closes
    current_app.logger.info("Successful login for %r", username)
    return result("Login successful. Welcome, " + row[0] + "!", success=True)


@part1_bp.route("/logout", methods=['POST'])
def logout():
    """Log out (POST with CSRF token, so other sites can't log the user out)"""
    if is_valid_csrf_token(request.form.get('csrf_token')):
        session.clear()
        flash('You have been logged out.', 'success')
    return redirect(url_for('part1.login'))
