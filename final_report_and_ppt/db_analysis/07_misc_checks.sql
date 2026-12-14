-- 07_misc_checks.sql：交易章節引用的小實驗（本機副本）
\pset footer off
\qecho '=== S1 ROLLBACK 不會讓 identity 序列倒退 ==='
SELECT max(product_id) AS max_product_id, pg_get_serial_sequence('products', 'product_id') AS seq FROM products;
BEGIN;
INSERT INTO products (brand_name, product_name, default_price) VALUES ('清心福全', '序列測試 A', 1) RETURNING product_id;
ROLLBACK;
BEGIN;
INSERT INTO products (brand_name, product_name, default_price) VALUES ('清心福全', '序列測試 B', 1) RETURNING product_id;
ROLLBACK;
SELECT count(*) AS rows_left FROM products WHERE product_name LIKE '序列測試%';

\qecho '=== S1b ON CONFLICT DO UPDATE 撞到既有品名時，同樣會用掉一個序號 ==='
SELECT last_value AS seq_before FROM products_product_id_seq;
BEGIN;
INSERT INTO products (brand_name, product_name, default_price) VALUES ('清心福全', '珍珠奶茶', 55)
ON CONFLICT (brand_name, product_name) DO UPDATE SET product_name = EXCLUDED.product_name
RETURNING product_id;
ROLLBACK;
SELECT last_value AS seq_after FROM products_product_id_seq;

\qecho '=== S2 同一交易內 NOW() 固定為交易開始時間 ==='
BEGIN;
SELECT NOW() = transaction_timestamp() AS now_is_tx_start, NOW() <> clock_timestamp() AS differs_from_clock;
SELECT pg_sleep(0.2);
SELECT NOW() = transaction_timestamp() AS still_same;
ROLLBACK;

\qecho '=== S3 店主評自家店：stores.owner_id = product_ratings.user_id 的評分 ==='
SELECT s.brand_name, count(*) AS self_ratings
FROM product_ratings pr JOIN stores s ON s.store_id = pr.store_id AND s.owner_id = pr.user_id
GROUP BY s.brand_name;
