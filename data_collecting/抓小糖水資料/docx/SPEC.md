==================================================
一、目標資料庫 Schema（共 13 張表，PostgreSQL / Supabase）
==================================================
請嚴格遵守每個欄位名稱、順序、資料型別、Primary Key、Unique、Nullable 與 Foreign Key：

1. cities
   - city_name (varchar, PK, NOT NULL)

2. districts
   - city_name (varchar, PK, FK -> cities.city_name, NOT NULL)
   - district_name (varchar, PK, NOT NULL)
   * 複合主鍵: (city_name, district_name)

3. brands
   - brand_name (varchar, PK, NOT NULL)

4. categories
   - category_name (varchar, PK, NOT NULL)

5. users
   - user_id (varchar, PK, NOT NULL)
   - password_hashed (text, NOT NULL) -> 必須是合法的 bcrypt hash ($2b$...)
   - bind_email (varchar, UNIQUE, NULLABLE) -> 非 NULL 值不得重複
   - role (varchar, NOT NULL) -> 僅允許 'normal_user' 或 'store_owner'
   - failed_login_attempts (int4, NOT NULL) -> >= 0
   - locked_until (timestamptz, NULLABLE) -> ISO-8601 含時區 (+08:00)
   - created_at (timestamptz, NOT NULL) -> ISO-8601 含時區 (+08:00)

6. stores
   - store_id (int4, PK, Identity, NOT NULL) -> 由 1 開始遞增的正整數
   - owner_id (varchar, FK -> users.user_id, NOT NULL) -> 對應的 user 必須是 role = 'store_owner'
   - brand_name (varchar, FK -> brands.brand_name, NOT NULL)
   - city_name (varchar, FK -> districts.city_name, NOT NULL)
   - district_name (varchar, FK -> districts.district_name, NOT NULL)
   - store_name (varchar, NOT NULL)
   - operating_status (varchar, NOT NULL) -> 僅允許 'OPEN' 或 'CLOSED'
   - created_at (timestamptz, NOT NULL)
   - updated_at (timestamptz, NOT NULL) -> 必須 >= created_at

7. products
   - product_id (int8, PK, Identity, NOT NULL) -> 由 1 開始遞增的正整數
   - brand_name (varchar, FK -> brands.brand_name, NOT NULL)
   - product_name (varchar, NOT NULL)
   - default_price (int4, NOT NULL) -> 必須全為「大杯 (L)」價格（正整數，合理區間 20~180）

8. product_categories
   - product_id (int8, PK, FK -> products.product_id, NOT NULL)
   - category_name (varchar, PK, FK -> categories.category_name, NOT NULL)
   * 複合主鍵: (product_id, category_name)

9. store_products
   - store_id (int4, PK, FK -> stores.store_id, NOT NULL)
   - product_id (int8, PK, FK -> products.product_id, NOT NULL)
   - sell_price (int4, NOT NULL) -> 必須全為「大杯 (L)」價格（正整數）
   - is_available (bool, NOT NULL) -> true / false
   * 複合主鍵: (store_id, product_id)
   * 商業邏輯約束：store_products 中每筆 (store_id, product_id) 必須滿足該 store 的 brand_name === 該 product 的 brand_name！

10. store_monthly_views
    - store_id (int4, PK, FK -> stores.store_id, NOT NULL)
    - year_month (bpchar, PK, NOT NULL) -> 固定為 '2026-12'
    - view_count (int4, NOT NULL) -> >= 0
    * 複合主鍵: (store_id, year_month)

11. user_favorites
    - user_id (varchar, PK, FK -> users.user_id, NOT NULL) -> 對應 role = 'normal_user'
    - store_id (int4, PK, FK -> store_products.store_id, NOT NULL)
    - product_id (int8, PK, FK -> store_products.product_id, NOT NULL)
    - created_at (timestamptz, NOT NULL)
    * 複合主鍵: (user_id, store_id, product_id)
    * 關鍵外鍵約束：(store_id, product_id) 必須真實存在於 store_products 中！

12. product_ratings
    - user_id (varchar, PK, FK -> users.user_id, NOT NULL) -> 對應 role = 'normal_user'
    - store_id (int4, PK, FK -> store_products.store_id, NOT NULL)
    - product_id (int8, PK, FK -> store_products.product_id, NOT NULL)
    - score (int2, NOT NULL) -> 整數 1~10（資料庫 CHECK：score >= 1 AND score <= 10）
    - updated_at (timestamptz, NOT NULL)
    - comment (varchar, NULLABLE) -> 繁體中文手搖飲真實風格評論，約 40%~50% 有內容，其餘為 NULL
    - is_edited (bool, NOT NULL) -> 約 10%~15% 為 true
    - is_deleted (bool, NOT NULL) -> 軟刪除標記，約 2%~5% 為 true（使用者刪除的評分仍保留在表中），其餘為 false
    * 複合主鍵: (user_id, store_id, product_id)
    * 關鍵外鍵約束：(store_id, product_id) 必須真實存在於 store_products 中！

13. ip_rate_limits
    - ip_address (varchar, PK, NOT NULL)
    - failed_attempts (int4, NOT NULL)
    - banned_until (timestamptz, NULLABLE)
    - last_attempt_at (timestamptz, NOT NULL)

==================================================
二、資料採集策略（採用路線三：Python 靜態解析 + 開放資料）
==================================================
請盡最大努力抓取「真實公開資料」，無法抓取的行為／帳號資料再用符合現實分佈的腳本生成：

1. 真實資料表（優先用 Python requests + BeautifulSoup 靜態解析與政府開放資料）：
   - cities & districts：
     建立完整的台灣 22 縣市與 368 鄉鎮市區真實清單。
     請統一縣市用字為「台」（例如：台北市、台中市、台南市、台東縣），並在清洗所有地址時自動將「臺」轉成「台」，確保 100% 對齊不報外鍵錯。
   - brands, categories, products, product_categories：
     先撰寫探測腳本，優先檢查台灣純文字／靜態 HTML 菜單彙整站（例如 findrink.tw）及台灣主流手搖飲品牌官網靜態頁面（目標鎖定 20~35 個知名品牌，如 50嵐、得正、可不可熟成紅茶、迷客夏、清心福全、麻古茶坊、一沐日、鶴茶樓、龜記茗品、大苑子、五桐號、珍煮丹、茶湯會、CoCo都可、COMEBUY、烏弄、先喝道、八曜和茶、約翰紅茶公司、萬波島嶼紅茶等）。
     * 爬蟲禮儀：必須先將抓到的原始 HTML 緩存到 data/raw/，設定合理 User-Agent 與 time.sleep(1.5~2.0)，不對同一網址重複狂刷。只抓取事實資料（品牌、分類、品名、價格），不下載圖片、不抓個人評論。
     * 價格規則（嚴格執行）：products.default_price 必須統一為「大杯 (L)」價格。若網頁同時列出 M/L 或北中南價格，優先取「北部大杯 (L)」；若該品項僅有單一尺寸（例如固定 L 或單一規格），保留該價格並在報告說明；若只有中杯價或價格異常/缺失，請做清楚的過濾或推算紀錄並寫入 log。
     * 分類整理（嚴格映射規則，禁止自創分類）：
      Supabase 的 `categories` 表已固定為以下 5 個值，所有抓到的商品都必須依規則對應至這 5 個分類之一（允許多對多，每項商品對應 1~2 個最貼切的分類寫入 `product_categories`）：
      1. `純茶`：原葉茶、紅茶、綠茶、青茶、烏龍、鐵觀音、無加奶無加果的單品茶（如：四季春、春烏龍、熟成紅茶）。
      2. `奶類`：奶茶、鮮奶茶、拿鐵、歐蕾、厚奶、珍珠奶茶、椰奶、燕麥奶等含乳或奶精飲品（如：波霸奶茶、紅茶拿鐵）。
      3. `果茶`：含鮮果、果汁、果粒、梅子、檸檬、柚子、百香果、楊枝甘露等水果系飲品（如：翡翠檸檬、柳橙綠茶、芝芝芒果）。
      4. `調飲`：奶蓋／芝士系、冬瓜系、多多／養樂多系、蜂蜜／焦糖／黑糖特調、冰沙、咀嚼複合特調（如：冬瓜檸檬可同時對應 `果茶` + `調飲`，芝士奶蓋烏龍可對應 `純茶` + `調飲`）。
      5. `其他`：不屬於上述四類之品項，例如咖啡、可可／巧克力、穀物／杏仁／養生茶、純仙草／純豆漿／純加料飲品等。
     * 如果某網站改版、為純 SPA 無法靜態抓或回傳 403/404，請在執行過程中自動記錄 log 並切換其他可靜態解析的台灣手搖飲公開文字來源／品牌官網，盡量把可靜態抓到的真實品牌與品項全抓齊。
     * 匯出範圍：交接包只保留「同時有門市與商品資料」的品牌。有門市但沒有任何商品（例如茶湯會，菜單只有圖片）、或有商品但抓不到門市（例如可不可熟成紅茶、大苑子、日出茶太、八曜和茶）的品牌，連同其門市與商品一併不匯出；原始抓取結果仍保留在 data/processed/ 作為紀錄。
   - stores：
     優先從「經濟部商業署政府資料開放平台（飲料店業商業登記／公司登記 CSV）」或各品牌官網的靜態門市列表抓取真實營業門市，篩選出屬於我們 brands 表中品牌的真實門市（全部收錄，至少 800 間、不設上限），解析其縣市與行政區對齊 districts 表。
     * operating_status：真實營業中標為 'OPEN'（約 92%~95%），少部分標為 'CLOSED'（約 5%~8%），方便系統測試篩選與狀態功能。

2. 合理模擬資料表（滿足資料庫課程「上萬筆～十萬筆規模」與索引效能測試需求）：
   - users（normal_user 約 8,000 筆以上；store_owner 人數依門市數而定，總筆數不設上限）：
     * 包含足夠數量的 store_owner（每位 store_owner 管理 1~3 間門市）與大量 normal_user。
     * 預留 5 組方便隊友 Demo 登入的固定測試帳號（例如 demo_user_1, demo_owner_1 等），並在 README_FOR_TEAMMATE.md 列出明文測試密碼。
     * bcrypt 效能優化：為了避免雜湊 10,000 次耗時過長，請先為固定測試帳號各別生成獨立 bcrypt hash，其餘大量模擬帳號請先用 bcrypt (rounds=10) 預先產生一組 50 個不同的真實 bcrypt hash 池隨機指派（全部皆為真實可驗證的 $2b$10$... 格式），確保執行速度在數十秒內完成。
     * bind_email 約 85% 有值且全域 UNIQUE，15% 為 NULL；約 2% 帳號模擬有 failed_login_attempts > 0 與 locked_until。
   - store_products（依全部真實門市數 × 該品牌商品數展開，至少 25,000 筆、不設上限）：
     * 每間門市上架其所屬品牌 85%~100% 的商品。
     * sell_price 全為大杯價格：多數等於 default_price，並合理模擬北中南區域價差（例如台北市/新北市部分門市 +5 元，中南部部分門市 -5 元，且確保為正整數）。
     * is_available：若該店為 OPEN 約 93% 為 true、7% 為 false；若為 CLOSED 可設為 false。
   - store_monthly_views（每間門市 1 筆，筆數等於門市數）：
     * year_month 固定為 '2026-12'。
     * view_count 使用對數常態 / Zipf 長尾分佈（台北市/熱門品牌門市瀏覽量高，冷門或 CLOSED 門市低）。
   - user_favorites（至少 30,000 筆、不設上限）：
     * 使用 Zipf 長尾分佈，熱門品牌與熱門飲品被收藏次數顯著較高。
     * 嚴格從合法的 store_products (store_id, product_id) 與 normal_user 中抽樣，絕不重複主鍵。
   - product_ratings（至少 80,000 筆、不設上限，作為 SQL JOIN 與索引調校的主力大表）：
     * 使用 Zipf 長尾分佈挑選熱門門市與品項，時間集中在 2026 年中午 11:30-13:30 與下午 14:30-17:00。
     * score 採 1~10 分制，依品項品質基準呈現合理偏態分佈（熱門品項偏 8~10 分，少數雷品偏 3~5 分，切勿用 1~10 均勻亂數）。
     * is_deleted 約 2%~5% 為 true（模擬使用者刪除評分後保留的軟刪除紀錄），其餘為 false。
     * comment 準備豐富多樣的台灣手搖飲繁體中文真實短評模板與組合（含甜度冰塊心得，如「微糖去冰剛剛好，茶味很香」「珍珠很Q但全糖偏甜」等），約 45% 有評論，55% 為 NULL。
   - ip_rate_limits（約 300 筆）：
     * 模擬合理 IPv4 位址，包含未封鎖（failed_attempts 1~4, banned_until=NULL）與已封鎖（failed_attempts >= 5, banned_until 有值）情境。

==================================================
三、自動化驗證與隊友交接產出物（必須全部產出並驗證通過）
==================================================
請務必寫一支獨立驗證腳本 src/validate_data.py，針對 output/csv/ 的所有檔案檢查以下項目，全部 PASS 才算完成：
1. 欄位名稱與順序 100% 符合上述 13 張表定義。
2. 所有 NOT NULL 欄位無空值；UNIQUE 欄位（users.bind_email 非空值）無重複；所有單一/複合 PK 無重複。
3. 所有 Foreign Key 100% 存在於父表（特別檢查 stores.owner_id 皆為 store_owner、store_products 品牌一致、user_favorites 與 product_ratings 的 (store_id, product_id) 皆存在於 store_products）。
4. 列舉值與固定分類檢查：
   - users.role 僅含 normal_user / store_owner
   - stores.operating_status 僅含 OPEN / CLOSED
   - store_monthly_views.year_month 皆為 '2026-12'
   - password_hashed 皆以 '$2b$' 開頭、價格皆為合理正整數
   - product_ratings.score 皆為 1~10 的整數；is_edited 與 is_deleted 皆為 true / false
   - 04_categories.csv 的值集合必須完全等於 {'純茶', '奶類', '果茶', '調飲', '其他'}
   - 08_product_categories.csv 的每筆 category_name 都必須在該 5 類集合中，且每個 product_id 至少對應 1 個分類

最終交接包請放在 output/：
1. output/csv/：依外鍵拓樸順序編號的 UTF-8 (無 BOM) CSV 檔：
   01_cities.csv
   02_districts.csv
   03_brands.csv
   04_categories.csv
   05_users.csv
   06_stores.csv
   07_products.csv
   08_product_categories.csv
   09_store_products.csv
   10_store_monthly_views.csv
   11_user_favorites.csv
   12_product_ratings.csv
   13_ip_rate_limits.csv
2. output/sql/（2026-12-14 起分成三個檔案，用來在全新的 Supabase 專案建立包含全部 CSV 資料的資料庫）：
   - import_supabase.sql（步驟 1，可直接貼到 Supabase SQL Editor 執行，不含 psql 專用指令）：依 docx/supabase_schema.sql（目前 Supabase 資料庫的 pg_dump，已移除所有資料）建立 13 張資料表與索引、外鍵、CHECK、Identity、RLS、權限與函式。
   - import_csv.psql（步驟 2 的 psql 版）：支援 psql 使用 \copy 依外鍵順序匯入 CSV（正確處理 NULL 空字串與 header）；不用 psql 時改用 Dashboard Table Editor 逐表匯入。
   - finish_import.sql（步驟 3，貼到 SQL Editor）：Identity 改回 GENERATED ALWAYS、重設 Identity Sequence、檢查匯入結果。
   - 【重要防撞主鍵處理】因為 Supabase 已經預先存在 categories 的 5 筆資料，第 4 張表 categories 請不要直接用無保護的 \copy，改用以下安全語法（放在 import_supabase.sql），避免觸發 Primary Key 重複錯誤：
     INSERT INTO categories (category_name) VALUES
       ('其他'), ('奶類'), ('果茶'), ('純茶'), ('調飲')
     ON CONFLICT (category_name) DO NOTHING;
   - 匯入完成後（finish_import.sql），自動執行重設 Identity Sequence 的 SQL：
     SELECT setval(pg_get_serial_sequence('stores', 'store_id'), COALESCE((SELECT MAX(store_id) FROM stores), 1));
     SELECT setval(pg_get_serial_sequence('products', 'product_id'), COALESCE((SELECT MAX(product_id) FROM products), 1));
3. README_FOR_TEAMMATE.md：
   - 給隊友的極簡匯入教學（同時提供 psql 批次指令匯入法，以及 Supabase Dashboard 網頁手動匯入順序：特別提醒隊友若已預建 categories 可跳過 04_categories.csv，並附上最後必跑的 Sequence 重設 SQL）。
   - 附上固定 Demo 測試帳號與明文密碼。
4. DATA_REPORT.md：
   - 自動統計每張表的實際筆數、真實來源清單（實際抓到哪些網站／品牌／門市）、清洗規則與模擬分佈參數，方便我直接寫進資料庫管理期末書面報告。