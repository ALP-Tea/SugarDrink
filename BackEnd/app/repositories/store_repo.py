from typing import Optional
import psycopg

def search_stores(
    conn: psycopg.Connection,
    city: Optional[str],
    district: Optional[str],
    category: Optional[str],
    product_name: Optional[str],
) -> list[dict]:
    conditions = []
    params = []

    if city:
        conditions.append("s.city_name = %s")
        params.append(city)
    if district:
        conditions.append("s.district_name = %s")
        params.append(district)

    if category or product_name:
        sub_conds = ["sp.store_id = s.store_id", "sp.is_available = TRUE"]
        if product_name:
            sub_conds.append("p.product_name ILIKE %s")
            params.append(f"%{product_name}%")
        if category:
            sub_conds.append("""
                EXISTS (
                    SELECT 1 FROM product_categories pc
                    WHERE pc.product_id = p.product_id AND pc.category_name = %s
                )
            """)
            params.append(category)

        conditions.append(f"""
            EXISTS (
                SELECT 1
                FROM store_products sp
                JOIN products p ON p.product_id = sp.product_id
                WHERE {' AND '.join(sub_conds)}
            )
        """)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"""
        SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
        FROM stores s
        {where_clause}
        ORDER BY s.store_id
        LIMIT 50;
    """
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()

def get_top5_by_month(conn: psycopg.Connection, year_month: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT v.view_count, s.store_id, s.brand_name, s.store_name,
                   s.city_name, s.district_name, s.operating_status
            FROM store_monthly_views v
            JOIN stores s ON s.store_id = v.store_id
            WHERE v.year_month = %s
            ORDER BY v.view_count DESC
            LIMIT 5;
            """,
            (year_month,),
        )
        return cur.fetchall()

def get_store_by_id(conn: psycopg.Connection, store_id: int) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT store_id, owner_id, brand_name, store_name, city_name, district_name, operating_status
            FROM stores WHERE store_id = %s;
            """,
            (store_id,),
        )
        return cur.fetchone()

def increment_store_view(conn: psycopg.Connection, store_id: int) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT increment_store_view(%s);", (store_id,))

def get_store_menu(conn: psycopg.Connection, store_id: int) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                sp.sell_price,
                sp.is_available,
                COALESCE(
                    array_agg(DISTINCT pc.category_name) FILTER (WHERE pc.category_name IS NOT NULL),
                    '{}'
                ) AS categories,
                ROUND(AVG(pr.score), 1) AS avg_rating,
                COUNT(DISTINCT pr.user_id) AS rating_count
            FROM store_products sp
            JOIN products p ON p.product_id = sp.product_id
            LEFT JOIN product_categories pc ON pc.product_id = p.product_id
            LEFT JOIN product_ratings pr ON pr.store_id = sp.store_id AND pr.product_id = sp.product_id
            WHERE sp.store_id = %s
            GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
            ORDER BY p.product_id;
            """,
            (store_id,),
        )
        return cur.fetchall()