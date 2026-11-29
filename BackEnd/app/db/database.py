import psycopg
from psycopg.rows import dict_row
from app.core.config import settings

def get_db():
    conn = psycopg.connect(
        settings.DATABASE_URL,
        row_factory=dict_row,
        prepare_threshold=None,  # Supabase Transaction Pooler (Port 6543) 必備
    )
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()