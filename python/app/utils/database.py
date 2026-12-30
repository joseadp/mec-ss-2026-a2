# Database utilities
import psycopg2


def get_db():
    """Get database connection"""
    db = psycopg2.connect(
        user="ddss-database-assignment-2",
        password="ddss-database-assignment-2",
        host="db",
        port="5432",
        database="ddss-database-assignment-2"
    )
    return db
