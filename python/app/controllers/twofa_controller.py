# Two-factor authentication (TOTP, RFC 6238) for the CORRECT login (Part 1.1 challenge).
# Works with any authenticator app (Microsoft Authenticator, Google Authenticator, ...).
import time
from flask import Blueprint, render_template, request, current_app, session, redirect, url_for
import psycopg2
import pyotp
import segno
from utils.database import get_db
from utils.auth import (
    login_required, is_valid_csrf_token, is_locked_out, record_failed_login, clear_failed_logins,
)

twofa_bp = Blueprint('twofa', __name__)

ISSUER = "DDSS A2"
# Time the user has to enter the code after a correct password.
PENDING_SECONDS = 5 * 60
# Accept the code of the previous and next 30 s step too (clock drift).
VALID_WINDOW = 1


def get_totp(username):
    """(secret, last_timecode) of the user, or None if 2FA is not enabled"""
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT secret, last_timecode FROM user_totp WHERE username = %s", (username,))
        return cur.fetchone()
    finally:
        conn.close()


def check_code(secret, code, after=None):
    """Timecode of a valid code, or None. With after, older or reused codes are rejected."""
    code = (code or '').strip()
    if not (len(code) == 6 and code.isdigit()):
        return None
    try:
        timecode = pyotp.TOTP(secret).verify_and_get_timecode(code, valid_window=VALID_WINDOW)
    except pyotp.exceptions.OTPVerificationError:
        return None
    if after is not None and timecode <= after:
        return None  # replay: this code (or an older one) was already used
    return timecode


def start_pending_login(username, remember):
    """Password was correct: wait for the code before logging in"""
    session.clear()  # nothing from before survives, and the user is NOT logged in yet
    session['pending_2fa'] = username
    session['pending_remember'] = remember
    session['pending_since'] = time.time()
    return render_template("part1_2fa.html")


@twofa_bp.route("/part1_2fa", methods=['POST'])
def part1_2fa():
    """Second step of the correct login: check the authenticator code"""
    username = session.get('pending_2fa')

    def again(message, status=200):
        return render_template("part1_2fa.html", message=message), status

    if not is_valid_csrf_token(request.form.get('csrf_token')):
        current_app.logger.warning("2FA rejected: missing or invalid CSRF token")
        return again("Your session expired. Please try again.", 400)
    if not username or time.time() - session.get('pending_since', 0) > PENDING_SECONDS:
        session.clear()
        return render_template("part1.html", c_message="Please log in again."), 400

    # Same counter as the password: wrong codes also lead to the lockout.
    if is_locked_out(username):
        session.clear()
        current_app.logger.warning("2FA refused for %r: too many failed attempts", username)
        return render_template("part1.html", c_message="Too many failed attempts. Please try again in a few minutes."), 429

    try:
        row = get_totp(username)
        timecode = check_code(row[0], request.form.get('code'), after=row[1]) if row else None
        if timecode is not None:
            conn = get_db()
            try:
                cur = conn.cursor()
                # Only one request can move last_timecode forward, so a code can't be used twice in parallel.
                cur.execute("UPDATE user_totp SET last_timecode = %s WHERE username = %s AND last_timecode < %s",
                            (timecode, username, timecode))
                conn.commit()
                if cur.rowcount != 1:
                    timecode = None
            finally:
                conn.close()
    except psycopg2.Error:
        current_app.logger.exception("Database error during 2FA")
        return again("Login is temporarily unavailable. Please try again later.", 500)

    if timecode is None:
        record_failed_login(username)
        current_app.logger.info("Failed 2FA code for %r", username)
        return again("Invalid code.")

    remember = session.get('pending_remember', False)
    clear_failed_logins(username)
    session.clear()  # fresh session for the logged-in user
    session['user'] = username
    session.permanent = remember
    current_app.logger.info("Successful login with 2FA for %r", username)
    return redirect(url_for('twofa.account'))  # PRG: a refresh doesn't resend the code


@twofa_bp.route("/account", methods=['GET'])
@login_required
def account():
    """Account page: who is logged in, 2FA status and logout"""
    try:
        enabled = get_totp(session['user']) is not None
    except psycopg2.Error:
        current_app.logger.exception("Database error loading 2FA")
        enabled = None  # shown as unavailable
    return render_template("account.html", twofa_enabled=enabled)


@twofa_bp.route("/setup_2fa", methods=['GET', 'POST'])
@login_required
def setup_2fa():
    """Enable 2FA: show a QR code, then save the secret once a first code is correct"""
    username = session['user']

    def page(message=None, status=200, **context):
        return render_template("setup_2fa.html", message=message, **context), status

    try:
        enabled = get_totp(username) is not None
    except psycopg2.Error:
        current_app.logger.exception("Database error loading 2FA")
        return page("2FA is temporarily unavailable.", 500)
    # Once enabled it can't be replaced here, so a stolen session can't take over the second factor.
    if enabled:
        return page(enabled=True)

    if request.method == 'POST':
        if not is_valid_csrf_token(request.form.get('csrf_token')):
            return page("Your session expired. Please try again.", 400)
        secret = session.get('totp_setup')
        timecode = check_code(secret, request.form.get('code')) if secret else None
        if timecode is None:
            return page("Invalid code. Scan the QR code again and enter the current code.", **qr(username, secret))
        try:
            conn = get_db()
            try:
                cur = conn.cursor()
                cur.execute("INSERT INTO user_totp (username, secret, last_timecode) VALUES (%s, %s, %s)",
                            (username, secret, timecode))
                conn.commit()
            finally:
                conn.close()
        except psycopg2.Error:
            current_app.logger.exception("Database error saving 2FA")
            return page("2FA is temporarily unavailable.", 500)
        session.pop('totp_setup', None)
        current_app.logger.info("2FA enabled for %r", username)
        return page("Two-factor authentication is now enabled.", enabled=True)

    # New secret for this setup, kept in the session until the first code confirms it.
    session['totp_setup'] = pyotp.random_base32()
    return page(**qr(username, session['totp_setup']))


def qr(username, secret):
    """QR code (data URI) and the secret, for the setup page"""
    if not secret:
        session['totp_setup'] = secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=ISSUER)
    return {'qr': segno.make(uri).svg_data_uri(scale=5), 'secret': secret}
