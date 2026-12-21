import mysql.connector
import config


def get_db():
    return mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
    )


def query(sql, params=(), one=False):
    """Run a SELECT. Returns a list of dicts, or one dict/None when one=True."""
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
        if one:
            return rows[0] if rows else None
        return rows
    finally:
        cur.close()
        conn.close()


def execute(sql, params=()):
    """Run INSERT/UPDATE/DELETE. Returns the new row id (for INSERT)."""
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        cur.close()
        conn.close()
