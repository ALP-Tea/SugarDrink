-- 菜單查詢修正前後的比較（BackEnd/app/repositories/store_repo.py 的 get_store_menu）
-- 修正前：菜單、分類、評分三張表 JOIN 後再分組，沒有排除已刪除（is_deleted = TRUE）的評分。
-- 修正後：先在子查詢中只彙總未刪除的評分，再和菜單合併（下方「修正後」的 SQL 由程式碼原文取出，只把參數換成 22）。
\pset footer off

CREATE TEMP TABLE menu_old AS
SELECT p.product_id, p.product_name, sp.sell_price, sp.is_available,
       COALESCE(array_agg(DISTINCT pc.category_name) FILTER (WHERE pc.category_name IS NOT NULL),
                '{}') AS categories,
       ROUND(AVG(pr.score), 1) AS avg_rating, COUNT(DISTINCT pr.user_id) AS rating_count
FROM store_products sp
JOIN products p ON p.product_id = sp.product_id
LEFT JOIN product_categories pc ON pc.product_id = p.product_id
LEFT JOIN product_ratings pr ON pr.store_id = sp.store_id AND pr.product_id = sp.product_id
WHERE sp.store_id = 22
GROUP BY p.product_id, p.product_name, sp.sell_price, sp.is_available
ORDER BY p.product_id;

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
            WHERE sp.store_id = 22
            ORDER BY p.product_id;

\qecho '=== 1. 新長春店（store 22）：菜單筆數與結果不同的品項數'
SELECT (SELECT count(*) FROM menu_old) AS old_rows, (SELECT count(*) FROM menu_new) AS new_rows,
       (SELECT count(*) FROM menu_old o JOIN menu_new n USING (product_id)
         WHERE (o.avg_rating, o.rating_count) IS DISTINCT FROM (n.avg_rating, n.rating_count)) AS rating_changed,
       (SELECT count(*) FROM menu_old o JOIN menu_new n USING (product_id)
         WHERE (o.product_name, o.sell_price, o.is_available, o.categories)
               IS DISTINCT FROM (n.product_name, n.sell_price, n.is_available, n.categories)) AS other_columns_changed;

\qecho '=== 2. 新長春店：平均分數或評分人數改變的品項（修正前 → 修正後）'
SELECT o.product_id, o.product_name, o.avg_rating AS old_avg, o.rating_count AS old_n,
       n.avg_rating AS new_avg, n.rating_count AS new_n,
       (SELECT count(*) FROM product_ratings r WHERE r.store_id = 22 AND r.product_id = o.product_id AND r.is_deleted) AS deleted_ratings
FROM menu_old o JOIN menu_new n USING (product_id)
WHERE (o.avg_rating, o.rating_count) IS DISTINCT FROM (n.avg_rating, n.rating_count)
ORDER BY o.product_id;

\qecho '=== 3. 修正後的值是否等於「只算未刪除評分」的正確值（新長春店，應為 0）'
SELECT count(*) AS mismatches
FROM menu_new n
LEFT JOIN (SELECT product_id, ROUND(AVG(score), 1) AS avg_rating, COUNT(*) AS rating_count
           FROM product_ratings WHERE store_id = 22 AND NOT is_deleted GROUP BY product_id) ref USING (product_id)
WHERE (n.avg_rating, n.rating_count) IS DISTINCT FROM (ref.avg_rating, COALESCE(ref.rating_count, 0));

\qecho '=== 4. 全庫：修正前的寫法有多少「分店×飲料」的平均分數或人數不正確'
WITH per_item AS (
  SELECT sp.store_id, sp.product_id,
         ROUND(AVG(pr.score), 1) AS old_avg, COUNT(pr.user_id) AS old_n,
         ROUND(AVG(pr.score) FILTER (WHERE NOT pr.is_deleted), 1) AS new_avg,
         COUNT(pr.user_id) FILTER (WHERE NOT pr.is_deleted) AS new_n
  FROM store_products sp
  JOIN product_ratings pr ON pr.store_id = sp.store_id AND pr.product_id = sp.product_id
  GROUP BY sp.store_id, sp.product_id)
SELECT count(*) AS rated_items,
       count(*) FILTER (WHERE (old_avg, old_n) IS DISTINCT FROM (new_avg, new_n)) AS wrong_before_fix,
       round(100.0 * count(*) FILTER (WHERE (old_avg, old_n) IS DISTINCT FROM (new_avg, new_n)) / count(*), 1) AS pct
FROM per_item;

\qecho '=== 5. 報告 U2 引用的兩杯飲料（修正前 → 修正後）'
SELECT o.product_name, o.avg_rating AS old_avg, o.rating_count AS old_n, n.avg_rating AS new_avg, n.rating_count AS new_n
FROM menu_old o JOIN menu_new n USING (product_id)
WHERE o.product_name IN ('極品菁茶', '珍珠奶茶') ORDER BY o.product_id;
