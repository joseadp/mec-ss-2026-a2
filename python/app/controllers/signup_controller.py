# Signup Controller
from flask import Blueprint, render_template, request, redirect, url_for, flash
from utils.database import get_db
from utils.auth import hash_password, validate_password, validate_username, MAX_SIGNUP_USERNAME_LENGTH
import psycopg2

signup_bp = Blueprint('signup', __name__)


@signup_bp.route("/sign_up", methods=['GET', 'POST'])
def sign_up():
    """Handle user signup - GET shows form, POST processes submission"""
    if request.method == 'GET':
        return render_template("register.html")

    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    confirm = request.form.get('confirm_password', '')

    # Validate username
    is_valid, error_msg = validate_username(username, MAX_SIGNUP_USERNAME_LENGTH)
    if not is_valid:
        return render_template("register.html", error=error_msg)

    # Validate password
    is_valid, error_msg = validate_password(password)
    if not is_valid:
        return render_template("register.html", error=error_msg)

    # Check password match
    if password != confirm:
        return render_template("register.html", error="Passwords do not match.")

    # Hash password
    password_hash, salt = hash_password(password)

    # Store user in database
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username, password, salt) VALUES (%s, %s, %s)",
            (username, password_hash, salt)
        )
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return render_template("register.html", error="Username already exists.")
    finally:
        conn.close()

    flash('Registration successful! Please log in.', 'success')
    return redirect(url_for('part1.login'))
