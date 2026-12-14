-- 04_explain.sql
-- 主要查詢的執行計畫。先看預設設定（資料很小，planner 會選 Seq Scan），
-- 再用 SET enable_seqscan = off 確認每個索引都能被目標查詢使用。
-- 最後是菜單查詢的改寫：先彙總評分再 JOIN，並排除已軟刪除的評分。
\pset footer off
SET jit = off;
VACUUM ANALYZE;  -- 先前腳本回滾的 UPDATE 會清掉 visibility map，先 VACUUM 讓 index-only scan 不必回表

\qecho '=== P0 表的頁數與成本參數 ==='
SELECT relname, relpages, reltuples::int AS est_rows
FROM pg_class
WHERE relname IN ('stores', 'store_products', 'products', 'product_categories',
                  'product_ratings', 'store_monthly_views', 'users')
ORDER BY relname;
SELECT name, setting FROM pg_settings
WHERE name IN ('seq_page_cost', 'random_page_cost', 'cpu_tuple_cost', 'cpu_index_tuple_cost', 'effective_cache_size')
ORDER BY name;

\qecho '=== P1 預設設定｜U1a 搜尋：台北市 + 珍珠 ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
FROM stores s
WHERE s.city_name = '台北市' AND
    EXISTS (
        SELECT 1
        FROM store_products sp
        JOIN products p ON p.product_id = sp.product_id
        WHERE sp.store_id = s.store_id AND sp.is_available = TRUE AND p.product_name ILIKE '%珍珠%'
    )
ORDER BY s.store_id
LIMIT 50;

\qecho '=== P2 預設設定｜U2 菜單：store 4 ==='
EXPLAIN (ANALYZE, BUFFERS)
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
WHERE sp.store_id = 4
GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
ORDER BY p.product_id;

\qecho '=== P3 預設設定｜U7 熱門 Top 5 飲品 ==='
EXPLAIN (ANALYZE, BUFFERS)
WITH recent_ratings AS (
    SELECT
        product_id,
        5.5 + 4.0 * TANH(0.35 * (score - 5.5)) AS adj_score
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
    HAVING COUNT(*) > 5
)
SELECT
    p.product_id,
    p.brand_name,
    p.product_name,
    ps.v AS rating_count,
    ROUND(ps.r_avg::numeric, 2) AS balanced_avg,
    ROUND(
        (
            (ps.v::float / (ps.v + 5)) * ps.r_avg +
            (5::float / (ps.v + 5)) * ga.c_avg
        )::numeric,
        3
    ) AS weighted_score
FROM product_stats ps
CROSS JOIN global_avg ga
JOIN products p ON p.product_id = ps.product_id
ORDER BY weighted_score DESC, ps.v DESC, p.product_id ASC
LIMIT 5;

SET enable_seqscan = off;

\qecho '=== Q1 enable_seqscan=off｜U1a 搜尋：二字關鍵字「珍珠」 ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
FROM stores s
WHERE s.city_name = '台北市' AND
    EXISTS (
        SELECT 1
        FROM store_products sp
        JOIN products p ON p.product_id = sp.product_id
        WHERE sp.store_id = s.store_id AND sp.is_available = TRUE AND p.product_name ILIKE '%珍珠%'
    )
ORDER BY s.store_id
LIMIT 50;

\qecho '=== Q2 enable_seqscan=off｜同一查詢改用四字關鍵字「珍珠奶茶」 ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
FROM stores s
WHERE s.city_name = '台北市' AND
    EXISTS (
        SELECT 1
        FROM store_products sp
        JOIN products p ON p.product_id = sp.product_id
        WHERE sp.store_id = s.store_id AND sp.is_available = TRUE AND p.product_name ILIKE '%珍珠奶茶%'
    )
ORDER BY s.store_id
LIMIT 50;

\qecho '=== Q2b trigram 索引單獨比較：二字 vs 四字（只查 products） ==='
EXPLAIN (ANALYZE, BUFFERS) SELECT product_id FROM products WHERE product_name ILIKE '%珍珠%';
EXPLAIN (ANALYZE, BUFFERS) SELECT product_id FROM products WHERE product_name ILIKE '%珍珠奶茶%';

\qecho '=== Q3 enable_seqscan=off｜U1b 分類 + 品名：純茶 + 烏龍 ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
FROM stores s
WHERE
    EXISTS (
        SELECT 1
        FROM store_products sp
        JOIN products p ON p.product_id = sp.product_id
        WHERE sp.store_id = s.store_id AND sp.is_available = TRUE AND p.product_name ILIKE '%烏龍%' AND
            EXISTS (
                SELECT 1 FROM product_categories pc
                WHERE pc.product_id = p.product_id AND pc.category_name = '純茶'
            )
    )
ORDER BY s.store_id
LIMIT 50;

\qecho '=== Q4 enable_seqscan=off｜U2 菜單：store 4 ==='
EXPLAIN (ANALYZE, BUFFERS)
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
WHERE sp.store_id = 4
GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
ORDER BY p.product_id;

\qecho '=== Q5 enable_seqscan=off｜U7 熱門 Top 5 飲品 ==='
EXPLAIN (ANALYZE, BUFFERS)
WITH recent_ratings AS (
    SELECT
        product_id,
        5.5 + 4.0 * TANH(0.35 * (score - 5.5)) AS adj_score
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
    HAVING COUNT(*) > 5
)
SELECT
    p.product_id,
    p.brand_name,
    p.product_name,
    ps.v AS rating_count,
    ROUND(ps.r_avg::numeric, 2) AS balanced_avg,
    ROUND(
        (
            (ps.v::float / (ps.v + 5)) * ps.r_avg +
            (5::float / (ps.v + 5)) * ga.c_avg
        )::numeric,
        3
    ) AS weighted_score
FROM product_stats ps
CROSS JOIN global_avg ga
JOIN products p ON p.product_id = ps.product_id
ORDER BY weighted_score DESC, ps.v DESC, p.product_id ASC
LIMIT 5;

\qecho '=== Q6 enable_seqscan=off｜本月熱門店家 get_top5_by_month(2026-12) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT v.view_count, s.store_id, s.brand_name, s.store_name,
       s.city_name, s.district_name, s.operating_status
FROM store_monthly_views v
JOIN stores s ON s.store_id = v.store_id
WHERE v.year_month = '2026-12'
ORDER BY v.view_count DESC
LIMIT 5;

\qecho '=== Q7 enable_seqscan=off｜U6 評論歷史：user 13 ==='
EXPLAIN (ANALYZE, BUFFERS)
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
WHERE pr.user_id = '13' AND pr.is_deleted = FALSE
ORDER BY pr.updated_at DESC
LIMIT 50 OFFSET 0;

\qecho '=== Q8 enable_seqscan=off｜依地區找店（只取 idx_stores_loc_cover 有包含的欄位） ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT store_id, brand_name, store_name, operating_status
FROM stores
WHERE city_name = '台北市' AND district_name = '中正區';

\qecho '=== Q9 enable_seqscan=off｜店主名下店家（idx_stores_owner，目前沒有應用查詢使用） ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT store_id FROM stores WHERE owner_id = 'fiftylan';

RESET enable_seqscan;

\qecho '=== R1 菜單查詢改寫：先在子查詢彙總評分，並排除已刪除評分 ==='
BEGIN;
\qecho '--- 模擬使用者 11 刪除他對白鶴烏龍（store 4, product 1）的 9 分評論'
UPDATE product_ratings
SET is_deleted = TRUE, updated_at = NOW()
WHERE user_id = '11'
  AND store_id = 4
  AND product_id = 1
  AND is_deleted = FALSE
RETURNING user_id, store_id, product_id, score, is_deleted;
\qecho '--- 原寫法（只列出有評分的品項）'
WITH m AS (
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
    WHERE sp.store_id = 4
    GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
    ORDER BY p.product_id
)
SELECT * FROM m WHERE rating_count > 0;
\qecho '--- 改寫後（只列出有評分的品項）'
WITH m AS (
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
        WHERE store_id = 4 AND is_deleted = FALSE
        GROUP BY product_id
    ) r ON r.product_id = sp.product_id
    WHERE sp.store_id = 4
    ORDER BY p.product_id
)
SELECT * FROM m WHERE rating_count > 0;
ROLLBACK;

\qecho '--- 回滾後：兩種寫法對 39 個品項的結果是否完全相同'
WITH a AS (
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
    WHERE sp.store_id = 4
    GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
),
b AS (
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
        WHERE store_id = 4 AND is_deleted = FALSE
        GROUP BY product_id
    ) r ON r.product_id = sp.product_id
    WHERE sp.store_id = 4
)
SELECT (SELECT count(*) FROM a) AS rows_a,
       (SELECT count(*) FROM b) AS rows_b,
       (SELECT count(*) FROM (SELECT * FROM a EXCEPT SELECT * FROM b) d) AS a_minus_b,
       (SELECT count(*) FROM (SELECT * FROM b EXCEPT SELECT * FROM a) d) AS b_minus_a;

\qecho '--- 改寫後的執行計畫（enable_seqscan=off）'
SET enable_seqscan = off;
EXPLAIN (ANALYZE, BUFFERS)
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
    WHERE store_id = 4 AND is_deleted = FALSE
    GROUP BY product_id
) r ON r.product_id = sp.product_id
WHERE sp.store_id = 4
ORDER BY p.product_id;
RESET enable_seqscan;
