from typing import Optional
import psycopg

def upsert_brand_product(
    conn: psycopg.Connection, brand_name: str, product_name: str, default_price: int
) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO products (brand_name, product_name, default_price)
            VALUES (%s, %s, %s)
            ON CONFLICT (brand_name, product_name)
            DO UPDATE SET product_name = EXCLUDED.product_name
            RETURNING product_id;
            """,
            (brand_name, product_name, default_price),
        )
        return cur.fetchone()["product_id"]

def attach_categories(conn: psycopg.Connection, product_id: int, categories: list[str]) -> None:
    with conn.cursor() as cur:
        for cat in categories:
            cur.execute("INSERT INTO categories (category_name) VALUES (%s) ON CONFLICT DO NOTHING;", (cat,))
            cur.execute(
                """
                INSERT INTO product_categories (product_id, category_name)
                VALUES (%s, %s) ON CONFLICT DO NOTHING;
                """,
                (product_id, cat),
            )

def upsert_store_product(
    conn: psycopg.Connection, store_id: int, product_id: int, sell_price: int, is_available: bool
) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO store_products (store_id, product_id, sell_price, is_available)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (store_id, product_id)
            DO UPDATE SET sell_price = EXCLUDED.sell_price, is_available = EXCLUDED.is_available
            RETURNING *;
            """,
            (store_id, product_id, sell_price, is_available),
        )
        return cur.fetchone()

def update_store_product(
    conn: psycopg.Connection, store_id: int, product_id: int, updates: dict
) -> Optional[dict]:
    set_clause = ", ".join(f"{k} = %s" for k in updates.keys())
    params = list(updates.values()) + [store_id, product_id]
    with conn.cursor() as cur:
        cur.execute(
            f"""
            UPDATE store_products
            SET {set_clause}
            WHERE store_id = %s AND product_id = %s
            RETURNING *;
            """,
            params,
        )
        return cur.fetchone()

def upsert_rating(
    conn: psycopg.Connection,
    user_id: str,
    store_id: int,
    product_id: int,
    score: int,
    comment: Optional[str],
) -> dict:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO product_ratings (user_id, store_id, product_id, score, comment, updated_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id, store_id, product_id)
            DO UPDATE SET
                score = EXCLUDED.score,
                comment = EXCLUDED.comment,
                updated_at = NOW()
            RETURNING *;
            """,
            (user_id, store_id, product_id, score, comment),
        )
        return cur.fetchone()

def list_product_ratings(
    conn: psycopg.Connection, store_id: int, product_id: int
) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT user_id, score, comment, updated_at
            FROM product_ratings
            WHERE store_id = %s AND product_id = %s
            ORDER BY updated_at DESC
            LIMIT 50;
            """,
            (store_id, product_id),
        )
        return cur.fetchall()