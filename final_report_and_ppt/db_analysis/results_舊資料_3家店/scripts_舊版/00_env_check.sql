-- 還原環境檢查：版本、locale、pg_trgm 對中文的處理、各表筆數、索引、外鍵動作
\pset footer off
\echo '=== version ==='
SELECT version();
\echo '=== database locale ==='
SELECT datname, pg_encoding_to_char(encoding) AS encoding, datcollate, datctype
FROM pg_database WHERE datname = current_database();
\echo '=== show_trgm ==='
SELECT show_trgm('珍珠') AS two_chars, show_trgm('珍珠奶茶') AS four_chars;
\echo '=== exact row counts ==='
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
\echo '=== table sizes (pages) ==='
SELECT relname, relpages, pg_size_pretty(pg_total_relation_size(oid)) AS total_size
FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY relname;
\echo '=== indexes ==='
SELECT tablename, indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY tablename, indexname;
\echo '=== foreign keys and referential actions ==='
SELECT conrelid::regclass AS child, conname,
       pg_get_constraintdef(oid) AS definition
FROM pg_constraint WHERE contype = 'f' AND connamespace = 'public'::regnamespace ORDER BY 1, 2;
\echo '=== check constraints ==='
SELECT conrelid::regclass AS tbl, conname, pg_get_constraintdef(oid) AS definition
FROM pg_constraint WHERE contype = 'c' AND connamespace = 'public'::regnamespace ORDER BY 1, 2;
\echo '=== rls ==='
SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' ORDER BY relname;
\echo '=== rating facts ==='
SELECT count(*) AS ratings, count(*) FILTER (WHERE is_deleted) AS deleted, count(*) FILTER (WHERE is_edited) AS edited,
       count(*) FILTER (WHERE comment IS NOT NULL AND btrim(comment) <> '') AS with_comment,
       count(DISTINCT user_id) AS raters, count(DISTINCT (store_id, product_id)) AS rated_items,
       min(updated_at) AS first_ts, max(updated_at) AS last_ts
FROM product_ratings;
SELECT store_id, count(*) AS menu_items, count(*) FILTER (WHERE is_available) AS available FROM store_products GROUP BY store_id ORDER BY store_id;
SELECT role, count(*) FROM users GROUP BY role ORDER BY role;
SELECT p.brand_name, pc.category_name, count(*) FROM products p JOIN product_categories pc USING (product_id) GROUP BY 1, 2 ORDER BY 1, 2;
SELECT product_id, count(*) AS n_categories FROM product_categories GROUP BY product_id HAVING count(*) > 1;
