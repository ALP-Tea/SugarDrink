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
            INSERT INTO product_ratings (
                user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, FALSE, FALSE, NOW())
            ON CONFLICT (user_id, store_id, product_id)
            DO UPDATE SET
                score = EXCLUDED.score,
                comment = EXCLUDED.comment,
                is_edited = CASE
                    WHEN product_ratings.is_deleted THEN FALSE
                    ELSE TRUE
                END,
                is_deleted = FALSE,
                updated_at = NOW()
            RETURNING *;
            """,
            (user_id, store_id, product_id, score, comment),
        )
        return cur.fetchone()


def soft_delete_rating(
    conn: psycopg.Connection, user_id: str, store_id: int, product_id: int
) -> Optional[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE product_ratings
            SET is_deleted = TRUE, updated_at = NOW()
            WHERE user_id = %s
              AND store_id = %s
              AND product_id = %s
              AND is_deleted = FALSE
            RETURNING *;
            """,
            (user_id, store_id, product_id),
        )
        return cur.fetchone()


def list_product_ratings(
    conn: psycopg.Connection, store_id: int, product_id: int
) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT user_id, score, comment, is_edited, updated_at
            FROM product_ratings
            WHERE store_id = %s
              AND product_id = %s
              AND is_deleted = FALSE
            ORDER BY updated_at DESC
            LIMIT 50;
            """,
            (store_id, product_id),
        )
        return cur.fetchall()


def list_user_ratings(
    conn: psycopg.Connection,
    user_id: str,
    *,
    only_with_comment: bool = False,
    store_id: Optional[int] = None,
    product_id: Optional[int] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    conditions = ["pr.user_id = %s", "pr.is_deleted = FALSE"]
    params: list[object] = [user_id]

    if only_with_comment:
        conditions.append("pr.comment IS NOT NULL AND BTRIM(pr.comment) <> ''")

    if store_id is not None:
        conditions.append("pr.store_id = %s")
        params.append(store_id)

    if product_id is not None:
        conditions.append("pr.product_id = %s")
        params.append(product_id)

    where_clause = " AND ".join(conditions)
    params.extend([limit, offset])

    sql = f"""
        SELECT
            pr.store_id,
            pr.product_id,
            p.brand_name,
            p.product_name,
            pr.score,
            pr.comment,
            pr.is_edited,
            pr.updated_at
        FROM product_ratings pr
        JOIN products p ON p.product_id = pr.product_id
        WHERE {where_clause}
        ORDER BY pr.updated_at DESC
        LIMIT %s OFFSET %s;
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def get_monthly_top5_drinks(
    conn: psycopg.Connection, min_ratings: int, tanh_k: float
) -> list[dict]:
    sql = """
        WITH recent_ratings AS (
            SELECT
                product_id,
                5.5 + 4.0 * TANH(%s * (score - 5.5)) AS adj_score
            FROM product_ratings
            WHERE updated_at >= NOW() - INTERVAL '30 days'
              AND is_deleted = FALSE
        ),
        global_avg AS (
            SELECT COALESCE(AVG(adj_score), 5.5) AS c_avg
            FROM recent_ratings
        ),
        product_stats AS (
            SELECT
                product_id,
                COUNT(*) AS v,
                AVG(adj_score) AS r_avg
            FROM recent_ratings
            GROUP BY product_id
            HAVING COUNT(*) > %s
        )
        SELECT
            p.product_id,
            p.brand_name,
            p.product_name,
            ps.v AS rating_count,
            ROUND(ps.r_avg::numeric, 2) AS balanced_avg,
            ROUND(
                (
                    (ps.v::float / (ps.v + %s)) * ps.r_avg +
                    (%s::float / (ps.v + %s)) * ga.c_avg
                )::numeric,
                3
            ) AS weighted_score
        FROM product_stats ps
        CROSS JOIN global_avg ga
        JOIN products p ON p.product_id = ps.product_id
        ORDER BY weighted_score DESC, ps.v DESC, p.product_id ASC
        LIMIT 5;
    """
    with conn.cursor() as cur:
        cur.execute(
            sql,
            (tanh_k, min_ratings, min_ratings, min_ratings, min_ratings),
        )
        return cur.fetchall()