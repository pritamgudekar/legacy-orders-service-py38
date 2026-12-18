"""Database helpers: plain psycopg2 against a real PostgreSQL server, no ORM."""
import os

import psycopg2
import psycopg2.extras

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


def connect(dsn):
    conn = psycopg2.connect(dsn, cursor_factory=psycopg2.extras.RealDictCursor)
    ensure_schema(conn)
    return conn


def ensure_schema(conn):
    """Creates the tables if they are missing. Safe to call on every connect."""
    with open(SCHEMA_PATH) as f:
        sql = f.read()
    cur = conn.cursor()
    cur.execute(sql)
    cur.close()
    conn.commit()


def execute(conn, sql, params=()):
    """Runs one statement and returns the open cursor."""
    cur = conn.cursor()
    cur.execute(sql, params)
    return cur


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def fetch_one(conn, sql, params=()):
    cur = execute(conn, sql, params)
    try:
        return row_to_dict(cur.fetchone())
    finally:
        cur.close()


def fetch_all(conn, sql, params=()):
    cur = execute(conn, sql, params)
    try:
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
