-- 02_user_functions.sql
-- 一般使用者與店主的常用功能（U1–U7、O1–O2）。新資料版（data_collecting 交接包，DB=sugardrink_big）。
-- 每段 SQL 與 BackEnd/app/repositories/*.py 逐字相同，只把 %s 換成範例參數。
-- 寫入類操作一律包在 BEGIN ... ROLLBACK 內，本機副本的資料不會被改變。
-- 錯誤示範用 SAVEPOINT 包住，並以 :LAST_ERROR_SQLSTATE / :LAST_ERROR_MESSAGE 印出錯誤。
\pset footer on

\qecho '=== U1a search_stores(city=台北市, product_name=珍珠) ==='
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

\qecho '=== U1b search_stores(category=純茶, product_name=烏龍) ==='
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

\qecho '=== U2 get_store_menu_and_track_view(store_id=22) ==='
BEGIN;
SELECT store_id, owner_id, brand_name, store_name, city_name, district_name, operating_status
FROM stores WHERE store_id = 22;
\qecho '--- view_count before'
SELECT store_id, year_month, view_count FROM store_monthly_views
WHERE store_id = 22 AND year_month = to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM');
SELECT increment_store_view(22);
\qecho '--- view_count after'
SELECT store_id, year_month, view_count FROM store_monthly_views
WHERE store_id = 22 AND year_month = to_char(NOW() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM');
\qecho '--- menu'
-- 注意：這是修正前的菜單查詢（results/02_user_functions.txt 也是用它跑的）。
-- 修正後的寫法（與目前的 store_repo.py 相同）和逐項比對見 02b_menu_fix_check.sql。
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
ORDER BY p.product_id;
ROLLBACK;

\qecho '=== U3 upsert_rating(user=demo_user_3, store=1, product=11) ==='
BEGIN;
\qecho '--- 第一次評分：沒有舊紀錄，走 INSERT'
INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
)
VALUES ('demo_user_3', 1, 11, 9, '茶香很足，甜度剛好', FALSE, FALSE, NOW())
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
\qecho '--- 第二次評分：主鍵衝突，走 DO UPDATE，is_edited 變成 true'
INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
)
VALUES ('demo_user_3', 1, 11, 7, '第二次喝覺得偏苦', FALSE, FALSE, NOW())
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
\qecho '--- 評分迷客夏台北松山店（store 874）沒有賣的清心福全珍珠奶茶（product 11）：複合外鍵擋下'
SAVEPOINT fk_demo;
\set ON_ERROR_STOP 0
INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
)
VALUES ('demo_user_3', 874, 11, 8, '', FALSE, FALSE, NOW())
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
\set ON_ERROR_STOP 1
\qecho 'ERROR' :LAST_ERROR_SQLSTATE :LAST_ERROR_MESSAGE
ROLLBACK TO SAVEPOINT fk_demo;
ROLLBACK;

\qecho '=== U4 soft_delete_rating(user=demo_user_1, store=1092, product=124) ==='
BEGIN;
\qecho '--- 第一次刪除：is_deleted 變 true'
UPDATE product_ratings
SET is_deleted = TRUE, updated_at = NOW()
WHERE user_id = 'demo_user_1'
  AND store_id = 1092
  AND product_id = 124
  AND is_deleted = FALSE
RETURNING *;
\qecho '--- 再刪一次：0 列，API 回 404'
UPDATE product_ratings
SET is_deleted = TRUE, updated_at = NOW()
WHERE user_id = 'demo_user_1'
  AND store_id = 1092
  AND product_id = 124
  AND is_deleted = FALSE
RETURNING *;
\qecho '--- 刪除後重新評分：沿用同一列，is_edited 回到 false'
INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment, is_edited, is_deleted, updated_at
)
VALUES ('demo_user_1', 1092, 124, 6, '', FALSE, FALSE, NOW())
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
ROLLBACK;

\qecho '=== U5 toggle_favorite(user=demo_user_3, store=1, product=11) ==='
BEGIN;
\qecho '--- 第一次按：DELETE 回傳 0 列，改做 INSERT'
DELETE FROM user_favorites
WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 11
RETURNING product_id;
INSERT INTO user_favorites (user_id, store_id, product_id)
VALUES ('demo_user_3', 1, 11);
\qecho '--- 第二次按：DELETE 回傳 1 列，代表取消收藏'
DELETE FROM user_favorites
WHERE user_id = 'demo_user_3' AND store_id = 1 AND product_id = 11
RETURNING product_id;
ROLLBACK;
\qecho '--- list_user_favorites(user=demo_user_1)'
SELECT
    f.store_id, s.brand_name, s.store_name, s.city_name, s.district_name,
    f.product_id, p.product_name, sp.sell_price, sp.is_available, f.created_at
FROM user_favorites f
JOIN store_products sp ON sp.store_id = f.store_id AND sp.product_id = f.product_id
JOIN stores s ON s.store_id = f.store_id
JOIN products p ON p.product_id = f.product_id
WHERE f.user_id = 'demo_user_1'
ORDER BY f.created_at DESC;

\qecho '=== U6a list_user_ratings(user=demo_user_1) ==='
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
LIMIT 50 OFFSET 0;

\qecho '=== U6b list_user_ratings(user=demo_user_1, only_with_comment=true, store_id=1092) ==='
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
WHERE pr.user_id = 'demo_user_1' AND pr.is_deleted = FALSE AND pr.comment IS NOT NULL AND BTRIM(pr.comment) <> '' AND pr.store_id = 1092
ORDER BY pr.updated_at DESC
LIMIT 50 OFFSET 0;

\qecho '=== U7 get_monthly_top5_drinks(min_ratings=5, tanh_k=0.35) ==='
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

\qecho '=== O1 add_product_to_store(store=1, owner=demo_owner_1, 桂花冬瓜青, 45 元, [調飲]) ==='
BEGIN;
\qecho '--- _assert_store_owner：owner_id 必須等於 JWT 裡的 demo_owner_1'
SELECT store_id, owner_id, brand_name, store_name, city_name, district_name, operating_status
FROM stores WHERE store_id = 1;
\qecho '--- upsert_brand_product：品牌層級新增商品'
INSERT INTO products (brand_name, product_name, default_price)
VALUES ('清心福全', '桂花冬瓜青', 45)
ON CONFLICT (brand_name, product_name)
DO UPDATE SET product_name = EXCLUDED.product_name
RETURNING product_id \gset
\qecho 'product_id =' :product_id
\qecho '--- attach_categories'
INSERT INTO categories (category_name) VALUES ('調飲') ON CONFLICT DO NOTHING;
INSERT INTO product_categories (product_id, category_name)
VALUES (:product_id, '調飲') ON CONFLICT DO NOTHING;
\qecho '--- upsert_store_product：分店層級上架'
INSERT INTO store_products (store_id, product_id, sell_price, is_available)
VALUES (1, :product_id, 45, true)
ON CONFLICT (store_id, product_id)
DO UPDATE SET sell_price = EXCLUDED.sell_price, is_available = EXCLUDED.is_available
RETURNING *;
\qecho '--- 同品牌已有的品名：回傳既有 product_id，不會產生重複商品，也不改品牌定價'
INSERT INTO products (brand_name, product_name, default_price)
VALUES ('清心福全', '珍珠奶茶', 65)
ON CONFLICT (brand_name, product_name)
DO UPDATE SET product_name = EXCLUDED.product_name
RETURNING product_id;
SELECT product_id, brand_name, product_name, default_price FROM products WHERE product_id = 11;
ROLLBACK;

\qecho '=== O1-fail 分類不在五類內：CHECK 擋下，整個請求的交易回滾，前面新增的商品也不會留下 ==='
BEGIN;
INSERT INTO products (brand_name, product_name, default_price)
VALUES ('清心福全', '黑糖拿鐵', 70)
ON CONFLICT (brand_name, product_name)
DO UPDATE SET product_name = EXCLUDED.product_name
RETURNING product_id \gset
\set ON_ERROR_STOP 0
INSERT INTO categories (category_name) VALUES ('咖啡') ON CONFLICT DO NOTHING;
\set ON_ERROR_STOP 1
\qecho 'ERROR' :LAST_ERROR_SQLSTATE :LAST_ERROR_MESSAGE
ROLLBACK;
SELECT count(*) AS left_behind FROM products WHERE brand_name = '清心福全' AND product_name = '黑糖拿鐵';

\qecho '=== O2 update_store_product(store=1, product=11 珍珠奶茶) ==='
BEGIN;
\qecho '--- 改價：sell_price 55 → 60'
UPDATE store_products
SET sell_price = 60
WHERE store_id = 1 AND product_id = 11
RETURNING *;
\qecho '--- 下架：is_available → false'
UPDATE store_products
SET is_available = false
WHERE store_id = 1 AND product_id = 11
RETURNING *;
\qecho '--- 下架後，以「珍珠奶茶」搜尋台北市士林區店家（store 1 應該消失）'
SELECT s.store_id, s.owner_id, s.brand_name, s.store_name, s.city_name, s.district_name, s.operating_status
FROM stores s
WHERE s.city_name = '台北市' AND s.district_name = '士林區' AND
    EXISTS (
        SELECT 1
        FROM store_products sp
        JOIN products p ON p.product_id = sp.product_id
        WHERE sp.store_id = s.store_id AND sp.is_available = TRUE AND p.product_name ILIKE '%珍珠奶茶%'
    )
ORDER BY s.store_id
LIMIT 50;
\qecho '--- 負數價格：CHECK (sell_price >= 0) 擋下'
SAVEPOINT chk_demo;
\set ON_ERROR_STOP 0
UPDATE store_products
SET sell_price = -5
WHERE store_id = 1 AND product_id = 11
RETURNING *;
\set ON_ERROR_STOP 1
\qecho 'ERROR' :LAST_ERROR_SQLSTATE :LAST_ERROR_MESSAGE
ROLLBACK TO SAVEPOINT chk_demo;
ROLLBACK;
\qecho '--- 回滾後的狀態'
SELECT * FROM store_products WHERE store_id = 1 AND product_id = 11;
