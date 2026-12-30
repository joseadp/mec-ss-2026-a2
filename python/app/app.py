#!/usr/bin/env python
# -*- coding: utf-8 -*-

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask
from datetime import timedelta
import logging

# Initialize Flask app
app = Flask(__name__)
# Signs the session cookie (used by flash messages). Loaded from .env via docker-compose.
app.secret_key = os.environ.get('FLASK_SECRET_KEY')
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is not set. Create a .env file in the project root (see .env.example).")

# Session cookie: not readable by JavaScript, not sent on cross-site POSTs,
# and "Remember me" sessions expire after 7 days.
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

from utils.auth import get_csrf_token
app.jinja_env.globals['csrf_token'] = get_csrf_token

# Initialize logger
handler = logging.StreamHandler()
handler.setLevel(logging.DEBUG)
formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(name)s:  %(message)s')
handler.setFormatter(formatter)

logger = logging.getLogger('logger')
logger.setLevel(logging.DEBUG)
logger.addHandler(handler)

# Register Blueprints (Controllers)
from controllers.home_controller import home_bp
from controllers.signup_controller import signup_bp
from controllers.part1_controller import part1_bp
from controllers.part2_controller import part2_bp
from controllers.part3_controller import part3_bp
from controllers.addbook_controller import addbook_bp
from controllers.demo_controller import demo_bp
from controllers.twofa_controller import twofa_bp

app.register_blueprint(home_bp)
app.register_blueprint(signup_bp)
app.register_blueprint(part1_bp)
app.register_blueprint(part2_bp)
app.register_blueprint(part3_bp)
app.register_blueprint(addbook_bp)
app.register_blueprint(demo_bp)
app.register_blueprint(twofa_bp)

# Make logger available to controllers
app.logger = logger

if __name__ == "__main__":
    logging.basicConfig(filename="log_file.log")
    logger.info("\n---------------------\n\n")
    app.run(host="0.0.0.0", debug=True, threaded=True)
