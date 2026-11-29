from datetime import datetime
from typing import Optional
import psycopg

def get_ip_record(conn: psycopg.Connection, ip: str) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM ip_rate_limits WHERE ip_address = %s;", (ip,))
        return cur.fetchone()

def upsert_ip_failure(
    conn: psycopg.Connection, ip: str, attempts: int, banned_until: Optional[datetime], now: datetime
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO ip_rate_limits (ip_address, failed_attempts, banned_until, last_attempt_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (ip_address)
            DO UPDATE SET
                failed_attempts = EXCLUDED.failed_attempts,
                banned_until = EXCLUDED.banned_until,
                last_attempt_at = EXCLUDED.last_attempt_at;
            """,
            (ip, attempts, banned_until, now),
        )

def clear_ip_failure(conn: psycopg.Connection, ip: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM ip_rate_limits WHERE ip_address = %s;", (ip,))