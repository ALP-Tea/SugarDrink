-- 04_explain.sql（新資料版，DB=sugardrink_big，33 萬筆）
-- 量測主要查詢的執行時間，並比較「有」與「沒有」我們自訂的 10 個索引。
-- 量測方法：每個查詢先暖機 1 次，再執行 5 次，取 EXPLAIN ANALYZE 回報的 Execution Time 中位數（不含規劃時間）。
-- 「沒有索引」：在交易內 DROP 這 10 個索引後重測，最後 ROLLBACK，索引原封不動。
-- 主鍵與 UNIQUE 限制的索引保留，因為它們同時負責資料正確性。
\pset footer off
SET jit = off;
VACUUM ANALYZE;

\qecho '=== P0 各表的大小 ==='
SELECT relname, reltuples::bigint AS est_rows, relpages,
       pg_size_pretty(pg_total_relation_size(oid)) AS total_size
FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
ORDER BY reltuples DESC;

CREATE FUNCTION pg_temp.exec_ms(q text) RETURNS numeric LANGUAGE plpgsql AS $f$
DECLARE j json;
BEGIN
    EXECUTE 'EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) ' || q INTO j;
    RETURN round((j -> 0 ->> 'Execution Time')::numeric, 3);
END $f$;

CREATE FUNCTION pg_temp.bench(q text, n int DEFAULT 5)
RETURNS TABLE (median_ms numeric, min_ms numeric, max_ms numeric) LANGUAGE plpgsql AS $f$
DECLARE t numeric[] := '{}'; i int;
BEGIN
    PERFORM pg_temp.exec_ms(q);  -- 暖機
    FOR i IN 1..n LOOP
        t := t || pg_temp.exec_ms(q);
    END LOOP;
    RETURN QUERY
    SELECT round((percentile_cont(0.5) WITHIN GROUP (ORDER BY x))::numeric, 3), min(x), max(x)
    FROM unnest(t) AS x;
END $f$;

-- 執行計畫裡每個掃描節點：掃描方式 + 資料表（+ 索引名稱）
CREATE FUNCTION pg_temp.plan_info(q text) RETURNS text LANGUAGE plpgsql AS $f$
DECLARE j jsonb; r text;
BEGIN
    EXECUTE 'EXPLAIN (FORMAT JSON) ' || q INTO j;
    SELECT string_agg(DISTINCT (v ->> 'Node Type') || COALESCE(' ' || (v ->> 'Relation Name'), '')
                      || COALESCE('(' || (v ->> 'Index Name') || ')', ''), ' + ')
      INTO r
      FROM jsonb_path_query(j, 'strict $.**') v
     WHERE jsonb_typeof(v) = 'object' AND (v ? 'Relation Name' OR v ? 'Index Name');
    RETURN COALESCE(r, '');
END $f$;

CREATE TEMP TABLE bq (id text PRIMARY KEY, label text, q text);
INSERT INTO bq VALUES
('B1', '搜尋：台北市＋品名含「珍珠」', $q$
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
LIMIT 50$q$),
('B2', '搜尋：分類「純茶」＋品名含「烏龍」', $q$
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
LIMIT 50$q$),
('B3', '店家菜單：新長春店（評分最多，1,360 則）', $q$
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
WHERE sp.store_id = 22
GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
ORDER BY p.product_id$q$),
('B4', '本月熱門飲品 Top 5（加權評分）', $q$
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
LIMIT 5$q$),
('B5', '本月熱門店家 Top 5（瀏覽數）', $q$
SELECT v.view_count, s.store_id, s.brand_name, s.store_name,
       s.city_name, s.district_name, s.operating_status
FROM store_monthly_views v
JOIN stores s ON s.store_id = v.store_id
WHERE v.year_month = '2026-12'
ORDER BY v.view_count DESC
LIMIT 5$q$),
('B6', '評論歷史：demo_user_1', $q$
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
WHERE pr.user_id = 'demo_user_1' AND pr.is_deleted = FALSE
ORDER BY pr.updated_at DESC
LIMIT 50 OFFSET 0$q$),
('B7', '縣市與行政區選單（/stores/regions）', $q$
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
ORDER BY city_name$q$),
('B8', '店主名下店家：demo_owner_1（目前前端未使用）', $q$
SELECT store_id, brand_name, store_name, operating_status
FROM stores
WHERE owner_id = 'demo_owner_1'$q$);

\qecho '=== P1 有索引（目前設計）：執行時間中位數（毫秒）與使用的掃描方式 ==='
\copy (SELECT bq.id, bq.label, b.median_ms, b.min_ms, b.max_ms, pg_temp.plan_info(bq.q) AS plan FROM bq CROSS JOIN LATERAL pg_temp.bench(bq.q) b ORDER BY bq.id) TO 'perf_with.csv' WITH (FORMAT csv)

\qecho '=== P2 拿掉 10 個自訂索引（交易內 DROP INDEX，量完 ROLLBACK） ==='
BEGIN;
DROP INDEX idx_monthly_views_rank, idx_product_categories_cat_prod, idx_products_brand, idx_products_name_trgm,
           idx_ratings_store_prod_score, idx_ratings_updated_prod_score, idx_store_products_prod_store,
           idx_store_products_store_cover, idx_stores_loc_cover, idx_stores_owner;
\copy (SELECT bq.id, bq.label, b.median_ms, b.min_ms, b.max_ms, pg_temp.plan_info(bq.q) AS plan FROM bq CROSS JOIN LATERAL pg_temp.bench(bq.q) b ORDER BY bq.id) TO 'perf_without.csv' WITH (FORMAT csv)
\qecho '--- 沒有自訂索引時，菜單查詢的執行計畫'
EXPLAIN (ANALYZE, BUFFERS) SELECT p.product_id, ROUND(AVG(pr.score), 1) AS avg_rating, COUNT(DISTINCT pr.user_id) AS rating_count
FROM store_products sp JOIN products p ON p.product_id = sp.product_id
LEFT JOIN product_ratings pr ON pr.store_id = sp.store_id AND pr.product_id = sp.product_id
WHERE sp.store_id = 22 GROUP BY p.product_id ORDER BY p.product_id;
ROLLBACK;
SELECT count(*) AS custom_indexes_after_rollback FROM pg_indexes WHERE schemaname = 'public' AND indexname LIKE 'idx\_%';

\qecho '=== P3 比較表：有索引 vs 沒有自訂索引 ==='
CREATE TEMP TABLE res_with (id text, label text, median_ms numeric, min_ms numeric, max_ms numeric, plan text);
CREATE TEMP TABLE res_without (LIKE res_with);
\copy res_with FROM 'perf_with.csv' WITH (FORMAT csv)
\copy res_without FROM 'perf_without.csv' WITH (FORMAT csv)
\pset format aligned
SELECT w.id, w.label, w.median_ms AS with_idx_ms, o.median_ms AS without_idx_ms,
       round(o.median_ms / NULLIF(w.median_ms, 0), 1) AS times_slower
FROM res_with w JOIN res_without o USING (id) ORDER BY w.id;
\qecho '--- 有索引時的掃描方式'
SELECT id, plan FROM res_with ORDER BY id;
\qecho '--- 沒有自訂索引時的掃描方式'
SELECT id, plan FROM res_without ORDER BY id;
\copy (SELECT w.id, w.label, w.median_ms AS with_ms, o.median_ms AS without_ms, w.min_ms AS with_min, w.max_ms AS with_max, o.min_ms AS without_min, o.max_ms AS without_max FROM res_with w JOIN res_without o USING (id) ORDER BY w.id) TO 'perf_compare.csv' WITH (FORMAT csv, HEADER)

\qecho '=== P4 有索引時，菜單查詢的執行計畫（新長春店 store 22） ==='
EXPLAIN (ANALYZE, BUFFERS) SELECT p.product_id, ROUND(AVG(pr.score), 1) AS avg_rating, COUNT(DISTINCT pr.user_id) AS rating_count
FROM store_products sp JOIN products p ON p.product_id = sp.product_id
LEFT JOIN product_ratings pr ON pr.store_id = sp.store_id AND pr.product_id = sp.product_id
WHERE sp.store_id = 22 GROUP BY p.product_id ORDER BY p.product_id;

\qecho '=== R1 菜單查詢改寫：先在子查詢彙總評分並排除已刪除評分（新長春店 store 22） ==='
CREATE TEMP TABLE menu_old AS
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
WHERE sp.store_id = 22
GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available;
CREATE TEMP TABLE menu_new AS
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
    WHERE store_id = 22 AND is_deleted = FALSE
    GROUP BY product_id
) r ON r.product_id = sp.product_id
WHERE sp.store_id = 22;
\qecho '--- 兩種寫法結果不同的品項（原寫法把已刪除的評分也算進平均與則數）'
SELECT o.product_id, o.product_name, o.avg_rating AS old_avg, n.avg_rating AS new_avg,
       o.rating_count AS old_count, n.rating_count AS new_count
FROM menu_old o JOIN menu_new n USING (product_id)
WHERE o.avg_rating IS DISTINCT FROM n.avg_rating OR o.rating_count <> n.rating_count
ORDER BY abs(COALESCE(o.avg_rating, 0) - COALESCE(n.avg_rating, 0)) DESC, o.product_id
LIMIT 8;
SELECT count(*) AS menu_items,
       count(*) FILTER (WHERE o.avg_rating IS DISTINCT FROM n.avg_rating OR o.rating_count <> n.rating_count) AS items_differ
FROM menu_old o JOIN menu_new n USING (product_id);
\qecho '--- 執行時間（中位數，毫秒）'
SELECT 'old' AS version, * FROM pg_temp.bench((SELECT q FROM bq WHERE id = 'B3'))
UNION ALL
SELECT 'new', * FROM pg_temp.bench($q$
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
    WHERE store_id = 22 AND is_deleted = FALSE
    GROUP BY product_id
) r ON r.product_id = sp.product_id
WHERE sp.store_id = 22
ORDER BY p.product_id$q$);
