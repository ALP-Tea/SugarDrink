-- 還原環境檢查：版本、locale、pg_trgm 對中文的處理、各表筆數、索引、外鍵動作（新資料版，DB=sugardrink_big）
\pset footer off
\qecho '=== version ==='
SELECT version();
\qecho '=== database locale ==='
SELECT datname, pg_encoding_to_char(encoding) AS encoding, datcollate, datctype
FROM pg_database WHERE datname = current_database();
\qecho '=== show_trgm ==='
SELECT show_trgm('珍珠') AS two_chars, show_trgm('珍珠奶茶') AS four_chars;
\qecho '=== exact row counts ==='
SELECT 'users' AS table_name, count(*) FROM users
UNION ALL SELECT 'ip_rate_limits', count(*) FROM ip_rate_limits
UNION ALL SELECT 'brands', count(*) FROM brands
UNION ALL SELECT 'products', count(*) FROM products
UNION ALL SELECT 'categories', count(*) FROM categories
UNION ALL SELECT 'product_categories', count(*) FROM product_categories
UNION ALL SELECT 'cities', count(*) FROM cities
UNION ALL SELECT 'districts', count(*) FROM districts
UNION ALL SELECT 'stores', count(*) FROM stores
UNION ALL SELECT 'store_products', count(*) FROM store_products
UNION ALL SELECT 'product_ratings', count(*) FROM product_ratings
UNION ALL SELECT 'user_favorites', count(*) FROM user_favorites
UNION ALL SELECT 'store_monthly_views', count(*) FROM store_monthly_views;
\qecho '=== table sizes (pages) ==='
SELECT relname, relpages, pg_size_pretty(pg_total_relation_size(oid)) AS total_size
FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY relname;
\qecho '=== indexes ==='
SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY tablename, indexname;
\qecho '=== foreign keys and referential actions ==='
SELECT conrelid::regclass AS child, conname,
       pg_get_constraintdef(oid) AS definition
FROM pg_constraint WHERE contype = 'f' AND connamespace = 'public'::regnamespace ORDER BY 1, 2;
\qecho '=== check constraints ==='
SELECT conrelid::regclass AS tbl, conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint WHERE contype = 'c' AND connamespace = 'public'::regnamespace ORDER BY 1, 2;
\qecho '=== rls ==='
SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY relname;
\qecho '=== rating facts ==='
SELECT count(*) AS ratings, count(*) FILTER (WHERE is_deleted) AS deleted, count(*) FILTER (WHERE is_edited) AS edited,
       count(*) FILTER (WHERE comment IS NOT NULL AND btrim(comment) <> '') AS with_comment,
       count(DISTINCT user_id) AS raters, count(DISTINCT (store_id, product_id)) AS rated_items,
       min(updated_at) AS first_ts, max(updated_at) AS last_ts
FROM product_ratings;
\qecho '=== stores by status / users by role ==='
SELECT operating_status, count(*) FROM stores GROUP BY 1 ORDER BY 1;
SELECT role, count(*) FROM users GROUP BY role ORDER BY role;
\qecho '=== menu size per store (store_products) ==='
SELECT count(*) AS stores, round(avg(n), 1) AS avg_items, min(n) AS min_items, max(n) AS max_items,
       round(100.0 * sum(n_avail) / sum(n), 1) AS available_pct
FROM (SELECT store_id, count(*) AS n, count(*) FILTER (WHERE is_available) AS n_avail FROM store_products GROUP BY store_id) t;
\qecho '=== categories (a drink can have 1-2 categories) ==='
SELECT category_name, count(*) FROM product_categories GROUP BY 1 ORDER BY 2 DESC;
SELECT n_categories, count(*) AS products FROM (SELECT product_id, count(*) AS n_categories FROM product_categories GROUP BY product_id) t GROUP BY 1 ORDER BY 1;
\qecho '=== default_price distribution (L size) ==='
SELECT min(default_price), percentile_cont(0.5) WITHIN GROUP (ORDER BY default_price) AS median, max(default_price) FROM products;
\qecho '=== stores per brand share / ratings per brand share (top 3) ==='
SELECT s.brand_name, count(DISTINCT s.store_id) AS stores, count(pr.*) AS ratings,
       round(100.0 * count(pr.*) / (SELECT count(*) FROM product_ratings), 1) AS ratings_pct
FROM stores s LEFT JOIN product_ratings pr ON pr.store_id = s.store_id
GROUP BY 1 ORDER BY ratings DESC LIMIT 3;
\qecho '=== monthly views 2026-12 ==='
SELECT count(*) AS stores, sum(view_count) AS total_views,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY view_count) AS median_views, max(view_count) AS max_views
FROM store_monthly_views WHERE year_month = '2026-12';
\qecho '=== favorites / ip_rate_limits ==='
SELECT count(*) AS favorites, count(DISTINCT user_id) AS users_with_favorites FROM user_favorites;
SELECT count(*) AS ip_rows, min(ip_address::text) AS min_ip, max(ip_address::text) AS max_ip FROM ip_rate_limits;
