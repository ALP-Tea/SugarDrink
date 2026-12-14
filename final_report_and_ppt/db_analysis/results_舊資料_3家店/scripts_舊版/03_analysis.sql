-- 03_analysis.sql
-- 分析功能 A1–A6：給店主、平台營運者與資料分析師使用，全部是唯讀查詢。
-- 評分者的帳號一律以 R1、R2… 代號呈現。
\pset footer on

\qecho '=== A1 各店、各分類的價格結構（上架中品項） ==='
SELECT
    s.brand_name,
    COALESCE(pc.category_name, '（全店）') AS category_name,
    count(*) AS items,
    min(sp.sell_price) AS min_price,
    round(avg(sp.sell_price), 1) AS avg_price,
    percentile_cont(0.5) WITHIN GROUP (ORDER BY sp.sell_price) AS median_price,
    max(sp.sell_price) AS max_price
FROM store_products sp
JOIN stores s ON s.store_id = sp.store_id
JOIN product_categories pc ON pc.product_id = sp.product_id
WHERE sp.is_available
GROUP BY GROUPING SETS ((s.store_id, s.brand_name, pc.category_name), (s.store_id, s.brand_name))
ORDER BY s.store_id, GROUPING(pc.category_name), avg_price DESC;

\qecho '=== A1b 品名含「珍珠」的品項：各店價差 ==='
SELECT s.brand_name, p.product_name, sp.sell_price
FROM store_products sp
JOIN stores s ON s.store_id = sp.store_id
JOIN products p ON p.product_id = sp.product_id
WHERE sp.is_available AND p.product_name LIKE '%珍珠%'
ORDER BY sp.sell_price, s.store_id;

\qecho '=== A2 各店菜單的分類占比與上架率 ==='
SELECT
    s.brand_name,
    pc.category_name,
    count(*) AS items,
    round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY s.store_id), 1) AS share_pct,
    round(100.0 * avg(sp.is_available::int), 1) AS available_pct
FROM store_products sp
JOIN stores s ON s.store_id = sp.store_id
JOIN product_categories pc ON pc.product_id = sp.product_id
GROUP BY s.store_id, s.brand_name, pc.category_name
ORDER BY s.store_id, items DESC;

\qecho '=== A2b 價格帶分布（每 20 元一帶） ==='
SELECT
    s.brand_name,
    count(*) FILTER (WHERE sp.sell_price < 40)                AS under_40,
    count(*) FILTER (WHERE sp.sell_price BETWEEN 40 AND 59)   AS p40_59,
    count(*) FILTER (WHERE sp.sell_price BETWEEN 60 AND 79)   AS p60_79,
    count(*) FILTER (WHERE sp.sell_price >= 80)               AS p80_up
FROM store_products sp
JOIN stores s ON s.store_id = sp.store_id
WHERE sp.is_available
GROUP BY s.store_id, s.brand_name
ORDER BY s.store_id;

\qecho '=== A3 單純平均 vs. tanh 壓縮後的貝氏加權（全部未刪除評分） ==='
WITH r AS (
    SELECT product_id, score,
           5.5 + 4.0 * tanh(0.35 * (score - 5.5)) AS adj
    FROM product_ratings
    WHERE is_deleted = FALSE
      AND updated_at >= NOW() - INTERVAL '30 days'
),
c AS (SELECT avg(adj) AS c_avg FROM r),
stats AS (
    SELECT product_id, count(*) AS v, avg(score) AS raw_avg, avg(adj) AS adj_avg
    FROM r
    GROUP BY product_id
),
scored AS (
    SELECT stats.*, c.c_avg,
           (v::float / (v + 5)) * adj_avg + (5::float / (v + 5)) * c.c_avg AS weighted
    FROM stats CROSS JOIN c
)
SELECT p.product_name,
       v AS ratings,
       round(raw_avg, 2) AS raw_avg,
       rank() OVER (ORDER BY raw_avg DESC) AS rank_raw,
       round(adj_avg::numeric, 2) AS adj_avg,
       round(weighted::numeric, 3) AS weighted,
       rank() OVER (ORDER BY weighted DESC) AS rank_weighted,
       v > 5 AS enters_top5
FROM scored
JOIN products p ON p.product_id = scored.product_id
ORDER BY rank_weighted, p.product_id;

\qecho '=== A3b 情境：一杯新飲品只拿到 v 個 10 分，加權分數是多少？（C 取目前近 30 天平均） ==='
WITH c AS (
    SELECT avg(5.5 + 4.0 * tanh(0.35 * (score - 5.5))) AS c_avg
    FROM product_ratings
    WHERE is_deleted = FALSE AND updated_at >= NOW() - INTERVAL '30 days'
),
adj10 AS (SELECT 5.5 + 4.0 * tanh(0.35 * (10 - 5.5)) AS a)
SELECT v,
       round(adj10.a::numeric, 3) AS adj_of_10,
       round(c.c_avg::numeric, 3) AS c_avg,
       round(((v::float / (v + 5)) * adj10.a + (5::float / (v + 5)) * c.c_avg)::numeric, 3) AS weighted,
       v > 5 AS passes_threshold
FROM generate_series(1, 10) AS v CROSS JOIN c CROSS JOIN adj10
ORDER BY v;

\qecho '=== A4 評分者偏誤：每位評分者的平均、標準差與相對全體的 z 分數 ==='
WITH r AS (
    SELECT user_id, score FROM product_ratings WHERE is_deleted = FALSE
),
g AS (
    SELECT avg(score) AS mu, stddev_samp(score) AS sd FROM r
),
per_user AS (
    SELECT user_id, count(*) AS n, avg(score) AS mean_score,
           stddev_samp(score) AS sd_score, min(score) AS min_score, max(score) AS max_score
    FROM r
    GROUP BY user_id
)
SELECT 'R' || row_number() OVER (ORDER BY (mean_score - g.mu) / g.sd DESC, per_user.user_id) AS rater,
       n,
       round(mean_score, 2) AS mean_score,
       round(sd_score, 2) AS sd_score,
       min_score, max_score,
       round((mean_score - g.mu) / g.sd, 2) AS z_of_mean,
       u.role
FROM per_user
CROSS JOIN g
JOIN users u ON u.user_id = per_user.user_id
ORDER BY z_of_mean DESC, per_user.user_id;

\qecho '--- 全體平均與標準差'
SELECT round(avg(score), 2) AS mu, round(stddev_samp(score), 2) AS sd, count(*) AS n
FROM product_ratings WHERE is_deleted = FALSE;

\qecho '=== A4b 店主替自己名下分店評分 ==='
SELECT count(*) AS self_ratings,
       count(DISTINCT pr.user_id) AS owners,
       round(avg(pr.score), 2) AS avg_self_score,
       (SELECT round(avg(score), 2) FROM product_ratings x
         WHERE x.is_deleted = FALSE
           AND NOT EXISTS (SELECT 1 FROM stores s2 WHERE s2.store_id = x.store_id AND s2.owner_id = x.user_id)
       ) AS avg_other_score
FROM product_ratings pr
JOIN stores s ON s.store_id = pr.store_id AND s.owner_id = pr.user_id
WHERE pr.is_deleted = FALSE;

\qecho '=== A5 收藏了但還沒評分的缺口 ==='
SELECT count(*) AS favorites,
       count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) AS favorited_not_rated,
       round(100.0 * count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) / count(*), 1) AS gap_pct
FROM user_favorites f
LEFT JOIN product_ratings pr
       ON pr.user_id = f.user_id AND pr.store_id = f.store_id AND pr.product_id = f.product_id;

\qecho '--- 依飲品彙總（不列出帳號）'
SELECT p.product_name,
       count(*) AS favorites,
       count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) AS not_rated
FROM user_favorites f
JOIN products p ON p.product_id = f.product_id
LEFT JOIN product_ratings pr
       ON pr.user_id = f.user_id AND pr.store_id = f.store_id AND pr.product_id = f.product_id
GROUP BY p.product_id, p.product_name
ORDER BY not_rated DESC, p.product_id;

\qecho '=== A6 月瀏覽數與評分數的轉換率 ==='
WITH r AS (
    SELECT store_id,
           to_char(updated_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM') AS ym,
           count(*) AS ratings,
           count(DISTINCT user_id) AS raters
    FROM product_ratings
    WHERE is_deleted = FALSE
    GROUP BY store_id, ym
)
SELECT s.brand_name,
       v.year_month,
       v.view_count,
       COALESCE(r.ratings, 0) AS ratings,
       COALESCE(r.raters, 0) AS raters,
       round(100.0 * COALESCE(r.ratings, 0) / NULLIF(v.view_count, 0), 1) AS ratings_per_100_views
FROM store_monthly_views v
JOIN stores s ON s.store_id = v.store_id
LEFT JOIN r ON r.store_id = v.store_id AND r.ym = v.year_month
ORDER BY v.view_count DESC;
