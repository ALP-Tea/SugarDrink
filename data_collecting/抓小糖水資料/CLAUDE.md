# 小糖水系統 — 資料建置專案（Supabase 交接包）

## 專案定位
本專案只負責「靜態資料採集、清洗、合理模擬、驗證與產出 CSV/SQL 交接包」，無前後端程式碼，也不直接連線 Supabase（由隊友匯入）。

## 詳細規格位置（按需閱讀）
- 13 張表完整 Schema、外鍵約束、爬蟲來源與模擬分佈規格：見 `docs/SPEC.md`

## 不可違反的資料鐵律 (CRITICAL)
- **縣市用字統一**：所有 `city_name` 與地址一律將「臺」轉為「台」（如 `台北市`、`台中市`）。
- **價格口徑**：`products.default_price` 與 `store_products.sell_price` 必須全為「大杯 (L)」正整數價格。
- **固定列舉值**：
  - `users.role` 僅允許 `'normal_user'` 或 `'store_owner'`
  - `stores.operating_status` 僅允許 `'OPEN'` 或 `'CLOSED'`
  - `store_monthly_views.year_month` 固定為 `'2026-12'`
  - `categories.category_name` **嚴格鎖定且僅允許以下 5 個固定值**（禁止新增任何其他分類）：
    `'純茶'`, `'奶類'`, `'果茶'`, `'調飲'`, `'其他'`
- **密碼格式**：`users.password_hashed` 必須為合法 bcrypt hash（`$2b$` 開頭）。
- **跨表商業邏輯**：
  - `stores.owner_id` 必須對應 `role = 'store_owner'` 的帳號。
  - `store_products` 的 `(store_id, product_id)` 兩者所屬 `brand_name` 必須完全一致。
  - `user_favorites` 與 `product_ratings` 的 `(store_id, product_id)` 必須真實存在於 `store_products` 中。
- **爬蟲禮儀**：只做靜態 HTML 解析與政府開放資料下載；原始檔必先快取至 `data/raw/`，請求間隔 1.5~2 秒，不抓圖片與真實網友個資。

## 目錄結構
- `src/`：爬蟲、清洗、模擬生成與驗證腳本
- `data/raw/`：原始 HTML 與政府開放資料快取（勿重複狂抓）
- `output/csv/`：依外鍵拓樸順序編號 `01_cities.csv` ~ `13_ip_rate_limits.csv`（UTF-8 無 BOM）
- `output/sql/`：`import_supabase.sql`（建表，貼到 SQL Editor）、`import_csv.psql`（psql `\copy` 匯入 CSV）、`finish_import.sql`（Identity 與 Sequence 重設、匯入檢查）；資料表結構來源為 `docx/supabase_schema.sql`

## 備註
- 雖然資料庫裡的stores table中的operating_status理論上可能會有BREAK的存在，但請當作operating_status只會有OPEN CLOSED，BREAK是未來程式會砍掉的部分，不會出現在資料庫裡，生產資料時也不要出現BREAK

## 完成標準與必跑驗證指令
YOU MUST 在每次修改資料生成邏輯或輸出 CSV 後，執行以下指令並確認 100% PASS，才能宣告完成：
```bash
python src/validate_data.py



