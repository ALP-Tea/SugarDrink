SET client_encoding = 'UTF8';
-- (this line comes first on purpose: psql must read the rest of the file as UTF-8 -- on a zh-TW
--  Windows console it starts in BIG5. In the Supabase SQL Editor it changes nothing.)
-- ====================================================================================================
-- 小糖水系統：在新的 Supabase 專案建立資料庫 — 步驟 3／3：收尾與檢查
-- 由 src/build_handoff.py 依 output/csv/ 與 docx/supabase_schema.sql 自動產生，請勿手動修改。
-- 資料指紋（13 個 CSV 的 SHA-256）：`e71f538995212aff`
--
-- 用法：12 個 CSV 都匯入後（步驟 2），SQL Editor → New query → 貼上本檔全部內容 → Run。
--   最後的結果表 ok 欄應全部是 true。可以重複執行。
-- ====================================================================================================

-- 1. 空白欄位存成 NULL（保險：Table Editor 預設已把空白儲存格存成 NULL，psql 的 \copy 也是）
UPDATE public.product_ratings SET comment = NULL WHERE comment = '';
UPDATE public.users SET bind_email = NULL WHERE bind_email = '';

-- 2. Identity 改回 GENERATED ALWAYS，與原資料庫相同（匯入時暫時是 BY DEFAULT）
ALTER TABLE public.products ALTER COLUMN product_id SET GENERATED ALWAYS;
ALTER TABLE public.stores ALTER COLUMN store_id SET GENERATED ALWAYS;

-- 3. 重設 Identity Sequence：CSV 直接寫入了編號，要把序列推到目前最大值，
--    App 之後新增門市或飲品時才不會撞到既有編號（SPEC 指定語法）
SELECT setval(pg_get_serial_sequence('stores', 'store_id'), COALESCE((SELECT MAX(store_id) FROM stores), 1));
SELECT setval(pg_get_serial_sequence('products', 'product_id'), COALESCE((SELECT MAX(product_id) FROM products), 1));

-- 4. 更新統計資訊，讓查詢規劃器立即依正確的筆數規劃
ANALYZE public.cities, public.districts, public.brands, public.categories, public.users, public.stores, public.products, public.product_categories, public.store_products, public.store_monthly_views, public.user_favorites, public.product_ratings, public.ip_rate_limits;

-- 5. 匯入結果檢查：每一列的 ok 都應該是 true
WITH checks(item, expected, actual) AS (
  SELECT '01 cities 筆數', '22', (SELECT count(*) FROM public.cities)::text
  UNION ALL SELECT '02 districts 筆數', '368', (SELECT count(*) FROM public.districts)::text
  UNION ALL SELECT '03 brands 筆數', '19', (SELECT count(*) FROM public.brands)::text
  UNION ALL SELECT '04 categories 筆數', '5', (SELECT count(*) FROM public.categories)::text
  UNION ALL SELECT '05 users 筆數', '10198', (SELECT count(*) FROM public.users)::text
  UNION ALL SELECT '06 stores 筆數', '3102', (SELECT count(*) FROM public.stores)::text
  UNION ALL SELECT '07 products 筆數', '814', (SELECT count(*) FROM public.products)::text
  UNION ALL SELECT '08 product_categories 筆數', '1056', (SELECT count(*) FROM public.product_categories)::text
  UNION ALL SELECT '09 store_products 筆數', '176283', (SELECT count(*) FROM public.store_products)::text
  UNION ALL SELECT '10 store_monthly_views 筆數', '3102', (SELECT count(*) FROM public.store_monthly_views)::text
  UNION ALL SELECT '11 user_favorites 筆數', '40186', (SELECT count(*) FROM public.user_favorites)::text
  UNION ALL SELECT '12 product_ratings 筆數', '98915', (SELECT count(*) FROM public.product_ratings)::text
  UNION ALL SELECT '13 ip_rate_limits 筆數', '300', (SELECT count(*) FROM public.ip_rate_limits)::text
  UNION ALL SELECT 'products.product_id 為 GENERATED ALWAYS', 'ALWAYS', (SELECT CASE attidentity WHEN 'a' THEN 'ALWAYS' WHEN 'd' THEN 'BY DEFAULT' ELSE 'none' END FROM pg_attribute WHERE attrelid = 'public.products'::regclass AND attname = 'product_id')
  UNION ALL SELECT 'products_product_id_seq 目前值 = 最大 product_id', '814', (SELECT last_value::text FROM public.products_product_id_seq)
  UNION ALL SELECT 'stores.store_id 為 GENERATED ALWAYS', 'ALWAYS', (SELECT CASE attidentity WHEN 'a' THEN 'ALWAYS' WHEN 'd' THEN 'BY DEFAULT' ELSE 'none' END FROM pg_attribute WHERE attrelid = 'public.stores'::regclass AND attname = 'store_id')
  UNION ALL SELECT 'stores_store_id_seq 目前值 = 最大 store_id', '3102', (SELECT last_value::text FROM public.stores_store_id_seq)
  UNION ALL SELECT '已啟用 RLS 的資料表', '13', (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relrowsecurity AND c.relname IN ('cities', 'districts', 'brands', 'categories', 'users', 'stores', 'products', 'product_categories', 'store_products', 'store_monthly_views', 'user_favorites', 'product_ratings', 'ip_rate_limits'))::text
  UNION ALL SELECT '索引', '10', (SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' AND indexname IN ('idx_monthly_views_rank', 'idx_product_categories_cat_prod', 'idx_products_brand', 'idx_products_name_trgm', 'idx_ratings_store_prod_score', 'idx_ratings_updated_prod_score', 'idx_store_products_prod_store', 'idx_store_products_store_cover', 'idx_stores_loc_cover', 'idx_stores_owner'))::text
  UNION ALL SELECT '主鍵與 UNIQUE', '16', (SELECT count(*) FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relname IN ('cities', 'districts', 'brands', 'categories', 'users', 'stores', 'products', 'product_categories', 'store_products', 'store_monthly_views', 'user_favorites', 'product_ratings', 'ip_rate_limits') AND k.contype IN ('p', 'u'))::text
  UNION ALL SELECT '外鍵', '14', (SELECT count(*) FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relname IN ('cities', 'districts', 'brands', 'categories', 'users', 'stores', 'products', 'product_categories', 'store_products', 'store_monthly_views', 'user_favorites', 'product_ratings', 'ip_rate_limits') AND k.contype IN ('f'))::text
  UNION ALL SELECT 'CHECK 限制', '9', (SELECT count(*) FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relname IN ('cities', 'districts', 'brands', 'categories', 'users', 'stores', 'products', 'product_categories', 'store_products', 'store_monthly_views', 'user_favorites', 'product_ratings', 'ip_rate_limits') AND k.contype IN ('c'))::text
  UNION ALL SELECT '空字串（應為 NULL）', '0', ((SELECT count(*) FROM public.product_ratings WHERE comment = '') + (SELECT count(*) FROM public.users WHERE bind_email = ''))::text
)
SELECT item, expected, actual, actual = expected AS ok FROM checks;
