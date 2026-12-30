# Demo Controller
from flask import Blueprint, current_app
from utils.database import get_db

demo_bp = Blueprint('demo', __name__)


@demo_bp.route("/demo", methods=['GET', 'POST'])
def demo():
    """Demo endpoint to show database contents"""
    current_app.logger.info("\n DEMO \n")

    conn = get_db()
    cur = conn.cursor()

    current_app.logger.info("---- users  ----")
    cur.execute("SELECT * FROM users")
    rows = cur.fetchall()

    for row in rows:
        current_app.logger.info(row)

    current_app.logger.info("---- messages ----")
    cur.execute("SELECT * FROM messages")
    rows = cur.fetchall()

    for row in rows:
        current_app.logger.info(row)

    current_app.logger.info("---- books ----")
    cur.execute("SELECT * FROM books")
    rows = cur.fetchall()

    for row in rows:
        current_app.logger.info(row)

    conn.close()
    current_app.logger.info("\n---------------------\n\n")

    return "/demo"
