-- 資料分析師的分析查詢（A1–A6）。新資料版（data_collecting 交接包，DB=sugardrink_big）。
-- 全部是唯讀查詢。A1、A2 用的是品牌官網的真實資料（門市、品名；A2b 只用官網標價的品牌）；
-- A3–A6 用到評分、收藏、瀏覽數，這些是模擬資料，結果反映模擬時設定的分佈。
\pset footer on

\qecho '=== A1 各品牌的門市布點：門市數、營業中、涵蓋縣市與行政區、最集中的縣市（真實門市資料） ==='
WITH bc AS (
    SELECT brand_name, city_name, count(*) AS n
    FROM stores
    GROUP BY brand_name, city_name
),
ranked AS (
    SELECT bc.*,
           row_number() OVER (PARTITION BY brand_name ORDER BY n DESC, city_name) AS rk,
           sum(n) OVER (PARTITION BY brand_name) AS total,
           count(*) OVER (PARTITION BY brand_name) AS cities
    FROM bc
),
d AS (
    SELECT brand_name, count(DISTINCT (city_name, district_name)) AS districts,
           count(*) FILTER (WHERE operating_status = 'OPEN') AS open_stores
    FROM stores
    GROUP BY brand_name
)
SELECT r.brand_name, r.total AS stores, d.open_stores, r.cities, d.districts,
       r.city_name AS top_city, round(100.0 * r.n / r.total, 1) AS top_city_share_pct
FROM ranked r JOIN d ON d.brand_name = r.brand_name
WHERE r.rk = 1
ORDER BY stores DESC;

\qecho '=== A1b 各縣市的營業中門市數與品牌數（真實門市資料） ==='
SELECT city_name, count(*) AS open_stores, count(DISTINCT brand_name) AS brands,
       count(DISTINCT district_name) AS districts_with_store
FROM stores
WHERE operating_status = 'OPEN'
GROUP BY city_name
ORDER BY open_stores DESC;

\qecho '=== A1c 368 個行政區中：沒有任何營業中門市、只有 1 個品牌的行政區數 ==='
SELECT count(*) AS all_districts,
       count(*) FILTER (WHERE n_stores = 0) AS no_store,
       count(*) FILTER (WHERE n_brands = 1) AS single_brand,
       count(*) FILTER (WHERE n_brands >= 5) AS five_plus_brands
FROM (
    SELECT d.city_name, d.district_name, count(s.store_id) AS n_stores, count(DISTINCT s.brand_name) AS n_brands
    FROM districts d
    LEFT JOIN stores s ON s.city_name = d.city_name AND s.district_name = d.district_name AND s.operating_status = 'OPEN'
    GROUP BY d.city_name, d.district_name
) x;

\qecho '=== A2 各品牌菜單的分類組成（含該分類的飲品占比；一項飲品可屬 1~2 類） ==='
SELECT p.brand_name, count(DISTINCT p.product_id) AS drinks,
       round(100.0 * count(*) FILTER (WHERE pc.category_name = '純茶') / count(DISTINCT p.product_id), 1) AS tea_pct,
       round(100.0 * count(*) FILTER (WHERE pc.category_name = '奶類') / count(DISTINCT p.product_id), 1) AS milk_pct,
       round(100.0 * count(*) FILTER (WHERE pc.category_name = '果茶') / count(DISTINCT p.product_id), 1) AS fruit_pct,
       round(100.0 * count(*) FILTER (WHERE pc.category_name = '調飲') / count(DISTINCT p.product_id), 1) AS mixed_pct,
       round(100.0 * count(*) FILTER (WHERE pc.category_name = '其他') / count(DISTINCT p.product_id), 1) AS other_pct
FROM products p
JOIN product_categories pc ON pc.product_id = p.product_id
GROUP BY p.brand_name
ORDER BY drinks DESC;

\qecho '=== A2b 官網有文字標價的三個品牌：各分類的大杯價格（真實價格；其餘品牌多為推估價，不納入） ==='
SELECT p.brand_name, pc.category_name, count(*) AS items,
       min(p.default_price) AS min_price,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY p.default_price) AS median_price,
       max(p.default_price) AS max_price
FROM products p
JOIN product_categories pc ON pc.product_id = p.product_id
WHERE p.brand_name IN ('一沐日', '烏弄', '拾汣茶屋')
GROUP BY p.brand_name, pc.category_name
ORDER BY p.brand_name, median_price DESC;
\qecho '--- A2b 品牌整體（每項飲品只算一次）'
SELECT brand_name, count(*) AS items, min(default_price) AS min_price,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY default_price) AS median_price,
       max(default_price) AS max_price
FROM products
WHERE brand_name IN ('一沐日', '烏弄', '拾汣茶屋')
GROUP BY brand_name
ORDER BY brand_name;

\qecho '=== A3 近 30 天：單純平均的前 10 名，與加權後的名次比較 ==='
WITH r AS (
    SELECT product_id, score, 5.5 + 4.0 * tanh(0.35 * (score - 5.5)) AS adj
    FROM product_ratings
    WHERE is_deleted = FALSE AND updated_at >= NOW() - INTERVAL '30 days'
),
c AS (SELECT avg(adj) AS c_avg FROM r),
stats AS (
    SELECT product_id, count(*) AS v, avg(score) AS raw_avg, avg(adj) AS adj_avg
    FROM r GROUP BY product_id
),
scored AS (
    SELECT stats.*, c.c_avg,
           (v::float / (v + 5)) * adj_avg + (5::float / (v + 5)) * c.c_avg AS weighted
    FROM stats CROSS JOIN c
)
SELECT p.brand_name, p.product_name, v AS ratings, round(raw_avg, 2) AS raw_avg,
       rank() OVER (ORDER BY raw_avg DESC) AS rank_raw,
       round(weighted::numeric, 3) AS weighted, rank() OVER (ORDER BY weighted DESC) AS rank_weighted,
       v > 5 AS enters_top5
FROM scored JOIN products p ON p.product_id = scored.product_id
ORDER BY rank_raw, p.product_id
LIMIT 10;

\qecho '--- A3 摘要：近 30 天有評分的飲品數、達到門檻（> 5 則）的飲品數、全體調整後平均 C'
WITH r AS (
    SELECT product_id, 5.5 + 4.0 * tanh(0.35 * (score - 5.5)) AS adj
    FROM product_ratings
    WHERE is_deleted = FALSE AND updated_at >= NOW() - INTERVAL '30 days'
)
SELECT count(*) AS ratings_30d, count(DISTINCT product_id) AS rated_drinks,
       (SELECT count(*) FROM (SELECT product_id FROM r GROUP BY product_id HAVING count(*) > 5) t) AS drinks_over_threshold,
       round(avg(adj)::numeric, 3) AS c_avg
FROM r;

\qecho '=== A3b 情境：一杯新飲品只拿到 v 個 10 分，加權分數是多少？（C 取目前近 30 天平均） ==='
WITH c AS (
    SELECT avg(5.5 + 4.0 * tanh(0.35 * (score - 5.5))) AS c_avg
    FROM product_ratings
    WHERE is_deleted = FALSE AND updated_at >= NOW() - INTERVAL '30 days'
),
adj10 AS (SELECT 5.5 + 4.0 * tanh(0.35 * (10 - 5.5)) AS a)
SELECT v, round(adj10.a::numeric, 3) AS adj_of_10, round(c.c_avg::numeric, 3) AS c_avg,
       round(((v::float / (v + 5)) * adj10.a + (5::float / (v + 5)) * c.c_avg)::numeric, 3) AS weighted,
       v > 5 AS passes_threshold
FROM generate_series(1, 10) AS v CROSS JOIN c CROSS JOIN adj10
ORDER BY v;

\qecho '=== A4 評分者偏誤：評過 10 次以上的人，平均分數相對全體的 z 分數（最寬鬆與最嚴格各 5 位，帳號以代號呈現） ==='
WITH r AS (SELECT user_id, score FROM product_ratings WHERE is_deleted = FALSE),
g AS (SELECT avg(score) AS mu, stddev_samp(score) AS sd FROM r),
per_user AS (
    SELECT user_id, count(*) AS n, avg(score) AS mean_score, stddev_samp(score) AS sd_score
    FROM r GROUP BY user_id HAVING count(*) >= 10
),
z AS (
    SELECT per_user.*, (mean_score - g.mu) / g.sd AS z
    FROM per_user CROSS JOIN g
),
ranked AS (
    SELECT z.*, row_number() OVER (ORDER BY z DESC, user_id) AS top_rk,
           row_number() OVER (ORDER BY z ASC, user_id) AS bottom_rk
    FROM z
)
SELECT CASE WHEN top_rk <= 5 THEN '寬鬆 R' || top_rk ELSE '嚴格 R' || bottom_rk END AS rater,
       n, round(mean_score, 2) AS mean_score, round(sd_score, 2) AS sd_score, round(z::numeric, 2) AS z_of_mean
FROM ranked
WHERE top_rk <= 5 OR bottom_rk <= 5
ORDER BY z DESC;

\qecho '--- A4 摘要：全體平均與標準差、評過 10 次以上的人數、平均分數 |z| > 1 的人數'
WITH r AS (SELECT user_id, score FROM product_ratings WHERE is_deleted = FALSE),
g AS (SELECT avg(score) AS mu, stddev_samp(score) AS sd, count(*) AS n FROM r),
per_user AS (SELECT user_id, avg(score) AS mean_score FROM r GROUP BY user_id HAVING count(*) >= 10)
SELECT round(g.mu, 2) AS mu, round(g.sd, 2) AS sd, g.n AS ratings,
       count(*) AS raters_10plus,
       count(*) FILTER (WHERE abs((mean_score - g.mu) / g.sd) > 1) AS abs_z_over_1
FROM per_user CROSS JOIN g
GROUP BY g.mu, g.sd, g.n;

\qecho '=== A4b 店主替自己名下分店評分 ==='
SELECT count(*) AS self_ratings
FROM product_ratings pr JOIN stores s ON s.store_id = pr.store_id
WHERE s.owner_id = pr.user_id;

\qecho '=== A5 收藏了但還沒評分（或評分已刪除）的缺口：全體 ==='
SELECT count(*) AS favorites,
       count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) AS favorited_not_rated,
       round(100.0 * count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) / count(*), 1) AS gap_pct,
       count(DISTINCT f.user_id) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) AS users_to_invite
FROM user_favorites f
LEFT JOIN product_ratings pr
       ON pr.user_id = f.user_id AND pr.store_id = f.store_id AND pr.product_id = f.product_id;

\qecho '--- A5 依品牌（前 5 名）'
SELECT s.brand_name, count(*) AS favorites,
       count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) AS not_rated,
       round(100.0 * count(*) FILTER (WHERE pr.user_id IS NULL OR pr.is_deleted) / count(*), 1) AS gap_pct
FROM user_favorites f
JOIN stores s ON s.store_id = f.store_id
LEFT JOIN product_ratings pr
       ON pr.user_id = f.user_id AND pr.store_id = f.store_id AND pr.product_id = f.product_id
GROUP BY s.brand_name
ORDER BY favorites DESC
LIMIT 5;

\qecho '=== A6 2026 年 12 月：各縣市的瀏覽數與評分數（每千次瀏覽的評分數，瀏覽數前 10 名） ==='
WITH r AS (
    SELECT store_id, count(*) AS ratings
    FROM product_ratings
    WHERE is_deleted = FALSE
      AND to_char(updated_at AT TIME ZONE 'Asia/Taipei', 'YYYY-MM') = '2026-12'
    GROUP BY store_id
)
SELECT s.city_name, count(*) AS stores, sum(v.view_count) AS views,
       sum(COALESCE(r.ratings, 0)) AS ratings,
       round(1000.0 * sum(COALESCE(r.ratings, 0)) / NULLIF(sum(v.view_count), 0), 2) AS ratings_per_1000_views
FROM store_monthly_views v
JOIN stores s ON s.store_id = v.store_id
LEFT JOIN r ON r.store_id = v.store_id
WHERE v.year_month = '2026-12'
GROUP BY s.city_name
ORDER BY views DESC
LIMIT 10;
