import psycopg

def delete_favorite(conn: psycopg.Connection, user_id: str, store_id: int, product_id: int) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM user_favorites
            WHERE user_id = %s AND store_id = %s AND product_id = %s
            RETURNING product_id;
            """,
            (user_id, store_id, product_id),
        )
        return cur.fetchone() is not None

def insert_favorite(conn: psycopg.Connection, user_id: str, store_id: int, product_id: int) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO user_favorites (user_id, store_id, product_id)
            VALUES (%s, %s, %s);
            """,
            (user_id, store_id, product_id),
        )

def list_user_favorites(conn: psycopg.Connection, user_id: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                f.store_id, s.brand_name, s.store_name, s.city_name, s.district_name,
                f.product_id, p.product_name, sp.sell_price, sp.is_available, f.created_at
            FROM user_favorites f
            JOIN store_products sp ON sp.store_id = f.store_id AND sp.product_id = f.product_id
            JOIN stores s ON s.store_id = f.store_id
            JOIN products p ON p.product_id = f.product_id
            WHERE f.user_id = %s
            ORDER BY f.created_at DESC;
            """,
            (user_id,),
        )
        return cur.fetchall()