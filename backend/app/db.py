import os

import psycopg
from psycopg.rows import dict_row

URL = os.environ.get("DATABASE_URL", "postgresql://nids:nids@localhost:5432/nids")


def query(sql: str, params=None) -> list[dict]:
    with psycopg.connect(URL, row_factory=dict_row) as conn:
        return conn.execute(sql, params).fetchall()


def one(sql: str, params=None) -> dict | None:
    rows = query(sql, params)
    return rows[0] if rows else None
