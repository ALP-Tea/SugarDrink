-- 08_rating_summary.sql（新資料版）：「已知限制」一節引用的統計。全部唯讀。
\pset footer off
\qecho '=== L1 店主後台：前端拿「不加條件搜尋」的前 50 間店再篩出自己的店，有多少店主看得到自己的店？ ==='
WITH first50 AS (SELECT store_id, owner_id FROM stores ORDER BY store_id LIMIT 50),
owners AS (
    SELECT s.owner_id, count(*) AS stores, count(f.store_id) AS visible
    FROM stores s LEFT JOIN first50 f ON f.store_id = s.store_id
    GROUP BY s.owner_id
)
SELECT count(*) AS owners_with_stores,
       count(*) FILTER (WHERE visible > 0) AS see_any_store,
       count(*) FILTER (WHERE visible = stores) AS see_all_stores,
       round(100.0 * count(*) FILTER (WHERE visible > 0) / count(*), 1) AS see_any_pct
FROM owners;
SELECT count(*) AS store_owner_accounts FROM users WHERE role = 'store_owner';

\qecho '=== L2 評論歷史：店名靠同一份前 50 間店的清單對照，對不到的只顯示「分店 #編號」 ==='
SELECT pr.user_id, count(*) AS ratings, count(*) FILTER (WHERE pr.store_id NOT IN (SELECT store_id FROM stores ORDER BY store_id LIMIT 50)) AS no_store_name
FROM product_ratings pr
WHERE pr.user_id IN ('demo_user_1', 'demo_user_2') AND pr.is_deleted = FALSE
GROUP BY pr.user_id ORDER BY pr.user_id;

\qecho '=== L3 搜尋一次最多回傳 50 間：門市超過 50 間的縣市 ==='
SELECT city_name, count(*) AS stores FROM stores GROUP BY city_name HAVING count(*) > 50 ORDER BY stores DESC;

\qecho '=== L4 菜單平均分數沒有排除已刪除的評分：受影響的「分店×飲品」 ==='
SELECT count(*) AS rated_store_products,
       count(*) FILTER (WHERE n_deleted > 0) AS with_deleted_rating,
       round(100.0 * count(*) FILTER (WHERE n_deleted > 0) / count(*), 1) AS pct
FROM (
    SELECT store_id, product_id, count(*) FILTER (WHERE is_deleted) AS n_deleted
    FROM product_ratings GROUP BY store_id, product_id
) t;

\qecho '=== L5 評分資料概況 ==='
SELECT count(*) AS ratings, count(DISTINCT user_id) AS raters,
       count(*) FILTER (WHERE is_edited) AS edited, count(*) FILTER (WHERE is_deleted) AS deleted,
       count(*) FILTER (WHERE comment IS NOT NULL AND btrim(comment) <> '') AS with_comment,
       round(avg(score) FILTER (WHERE NOT is_deleted), 2) AS avg_score
FROM product_ratings;

\qecho '=== L6 每杯飲品的評論列表最多回傳 50 則（list_product_ratings 的 LIMIT 50，前端沒有分頁）：超過 50 則有效評分的「分店×飲品」 ==='
SELECT count(*) AS store_products_over_50, max(n) AS max_active_ratings
FROM (
    SELECT store_id, product_id, count(*) AS n
    FROM product_ratings WHERE is_deleted = FALSE
    GROUP BY store_id, product_id HAVING count(*) > 50
) t;
SELECT count(*) FILTER (WHERE NOT is_deleted) AS store22_active_ratings,
       count(*) FILTER (WHERE NOT is_deleted AND product_id = 28) AS store22_drink28_active
FROM product_ratings WHERE store_id = 22;
