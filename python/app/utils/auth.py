# Authentication utilities
import hashlib, hmac, secrets, re, threading, time
from functools import wraps
from flask import session, flash, redirect, url_for

PBKDF2_ITERATIONS = 600_000

MAX_USERNAME_LENGTH = 32  # size of users.username
# New accounts are limited to the size of messages.author, so every user can submit messages.
MAX_SIGNUP_USERNAME_LENGTH = 16

# Brute-force protection: after MAX_FAILED_LOGINS failures for a username,
# further attempts are refused until LOCKOUT_SECONDS have passed since the first failure.
MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 5 * 60
_failed_logins = {}  # username -> (failure count, monotonic time of first failure)
_failed_logins_lock = threading.Lock()

# Hashed when the username does not exist, so a login for an unknown user
# takes as long as one for a real user (no user enumeration through timing).
_DUMMY_SALT = secrets.token_hex(16)


def hash_password(password: str, salt: str = None) -> tuple:
    """Hash password using PBKDF2-HMAC-SHA256"""
    if salt is None:
        salt = secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        'sha256', password.encode('utf-8'), salt.encode('utf-8'), PBKDF2_ITERATIONS
    ).hex()
    return password_hash, salt


def verify_password(password: str, salt: str, stored_hash: str) -> bool:
    """Check a password against a stored PBKDF2 hash, in constant time"""
    password_hash, _ = hash_password(password, salt)
    return hmac.compare_digest(password_hash, stored_hash)


def burn_hash_time(password: str) -> None:
    """Do the same hashing work as a real check, for logins with an unknown username"""
    hash_password(password, _DUMMY_SALT)


def is_locked_out(username: str) -> bool:
    with _failed_logins_lock:
        entry = _failed_logins.get(username)
        if entry is None:
            return False
        count, since = entry
        if time.monotonic() - since > LOCKOUT_SECONDS:
            del _failed_logins[username]
            return False
        return count >= MAX_FAILED_LOGINS


def record_failed_login(username: str) -> None:
    with _failed_logins_lock:
        now = time.monotonic()
        count, since = _failed_logins.get(username, (0, now))
        if now - since > LOCKOUT_SECONDS:
            count, since = 0, now
        _failed_logins[username] = (count + 1, since)


def clear_failed_logins(username: str) -> None:
    with _failed_logins_lock:
        _failed_logins.pop(username, None)


def get_csrf_token() -> str:
    """Per-session anti-CSRF token, exposed to templates as csrf_token()"""
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']


def is_valid_csrf_token(token) -> bool:
    expected = session.get('csrf_token')
    return bool(expected and token) and hmac.compare_digest(expected, token)


def login_required(view):
    """Restrict a route to logged-in users (for Parts 1.2 and 1.3)"""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('user'):
            flash('Please log in first.', 'error')
            return redirect(url_for('part1.login'))
        return view(*args, **kwargs)
    return wrapped


def validate_password(password: str) -> bool:
    """Validate password meets requirements"""
    if len(password) <= 8:
        return False, "Password must be more than 8 characters."
    if not re.search(r'[^A-Za-z0-9]', password):
        return False, "Password must contain at least one special character."
    return True, ""


def validate_username(username: str, max_length: int = MAX_USERNAME_LENGTH) -> tuple:
    """Validate username meets requirements"""
    if not username or len(username) > max_length:
        return False, f"Username must be 1-{max_length} characters."
    return True, ""
