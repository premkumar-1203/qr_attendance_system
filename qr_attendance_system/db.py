import os
import psycopg
from psycopg.rows import dict_row


def get_db():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    return psycopg.connect(
        database_url,
        sslmode="require",
        row_factory=dict_row
    )


def query(sql, params=(), one=False):
    conn = get_db()

    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

            if one:
                return rows[0] if rows else None

            return rows

    finally:
        conn.close()


def execute(sql, params=()):
    conn = get_db()

    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)

            result = None

            if cur.description:
                row = cur.fetchone()
                result = row[0] if row else None

            conn.commit()
            return result

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()