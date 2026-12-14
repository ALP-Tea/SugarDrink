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

def get_regions(conn: psycopg.Connection) -> list[dict]:
    """回傳資料庫中所有城市及其行政區，供前端篩選下拉選單使用。"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                city_name,
                COALESCE(
                    array_agg(DISTINCT district_name ORDER BY district_name)
                        FILTER (WHERE district_name IS NOT NULL AND btrim(district_name) <> ''),
                    '{}'
                ) AS districts
            FROM stores
            WHERE city_name IS NOT NULL AND btrim(city_name) <> ''
            GROUP BY city_name
            ORDER BY city_name;
            """
        )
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
    # 先在子查詢中只彙總「未刪除」的評分，再和菜單合併：
    # 已刪除（is_deleted = TRUE）的評分不會算進平均分數與評分人數，
    # 也避免一杯飲料屬於多個分類時，評分在分組前被重複展開。
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                sp.sell_price,
                sp.is_available,
                COALESCE(c.categories, '{}') AS categories,
                r.avg_rating,
                COALESCE(r.rating_count, 0) AS rating_count
            FROM store_products sp
            JOIN products p ON p.product_id = sp.product_id
            LEFT JOIN LATERAL (
                SELECT array_agg(pc.category_name ORDER BY pc.category_name) AS categories
                FROM product_categories pc
                WHERE pc.product_id = sp.product_id
            ) c ON TRUE
            LEFT JOIN (
                SELECT product_id, ROUND(AVG(score), 1) AS avg_rating, COUNT(*) AS rating_count
                FROM product_ratings
                WHERE store_id = %s AND is_deleted = FALSE
                GROUP BY product_id
            ) r ON r.product_id = sp.product_id
            WHERE sp.store_id = %s
            ORDER BY p.product_id;
            """,
            (store_id, store_id),
        )
        return cur.fetchall()