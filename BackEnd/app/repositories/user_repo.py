from datetime import datetime
from typing import Optional
import psycopg

def get_user_by_id(conn: psycopg.Connection, user_id: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE user_id = %s;", (user_id,))
        return cur.fetchone()

def create_user(
    conn: psycopg.Connection, user_id: str, password_hashed: str, bind_email: Optional[str], role: str
) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (user_id, password_hashed, bind_email, role)
            VALUES (%s, %s, %s, %s)
            RETURNING user_id, bind_email, role, created_at;
            """,
            (user_id, password_hashed, bind_email, role),
        )
        return cur.fetchone()

def update_login_failure(
    conn: psycopg.Connection, user_id: str, attempts: int, locked_until: Optional[datetime]
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE users
            SET failed_login_attempts = %s, locked_until = %s
            WHERE user_id = %s;
            """,
            (attempts, locked_until, user_id),
        )

def reset_login_failure(conn: psycopg.Connection, user_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE users
            SET failed_login_attempts = 0, locked_until = NULL
            WHERE user_id = %s;
            """,
            (user_id,),
        )