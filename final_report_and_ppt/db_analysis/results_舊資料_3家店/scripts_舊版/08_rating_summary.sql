-- 評分資料概況（報告 §3.1 的「19 則評分來自 8 位評分者、4 個品項，7 則修改過、0 則刪除、1 則有留言」）
-- 唯讀查詢；結果寫到 results/08_rating_summary.txt
SELECT count(*) AS n, count(DISTINCT user_id) AS raters, count(DISTINCT (store_id, product_id)) AS items,
       count(*) FILTER (WHERE is_edited) AS edited, count(*) FILTER (WHERE is_deleted) AS deleted,
       count(*) FILTER (WHERE comment IS NOT NULL AND btrim(comment) <> '') AS with_comment,
       min(store_id) AS min_store, max(store_id) AS max_store
FROM product_ratings;
