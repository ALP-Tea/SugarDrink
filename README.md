# 小糖水（SugarDrink）

手搖飲店家探索、飲品菜單查詢、個人收藏與顧客評論平台，並結合使用者行為追蹤（點擊、搜尋紀錄）的雙資料庫前後端分離專案。

**展示影片（YouTube）**：<https://youtu.be/6Q3joMzDLx0>

---

## 技術棧與架構

- **後端（BackEnd）**：FastAPI、Pydantic、PyJWT、bcrypt、`psycopg`（PostgreSQL 連線）、`pymongo` + `certifi`（MongoDB Atlas TLS 連線）
- **前端（FrontEnd）**：Vue 3（Composition API）、Vite、Vue Router、Pinia、Element Plus、Axios
- **雙資料庫分工**：
  - **PostgreSQL**：儲存核心關聯式資料（使用者帳號與角色、店家與擁有者 `owner_id`、飲品菜單與分類、顧客評分與評論、收藏清單、每月熱門統計）
  - **MongoDB Atlas**（`user_behaviors` collection）：儲存非結構化的 `click` 與 `search` 使用者行為事件，並自動建立 `created_at` TTL 過期索引與 `(event_type, created_at)` 複合索引
- **雲端部署**：前後端皆內建 Vercel 部署設定（`BackEnd/vercel.json` 轉發至 `api/index.py`；`FrontEnd/vercel.json` 支援 SPA History 路由重寫）

---

## 專案目錄結構

```text
SugarDrink/
├── BackEnd/
│   ├── api/
│   │   └── index.py              # Vercel Serverless 進入點
│   ├── app/
│   │   ├── api/
│   │   │   ├── deps.py           # JWT 解析、選填登入與店主權限相依性
│   │   │   └── v1/
│   │   │       ├── auth.py       # 註冊與登入 API
│   │   │       ├── behaviors.py  # 點擊與搜尋行為紀錄 API
│   │   │       ├── favorites.py  # 飲品收藏 API
│   │   │       ├── products.py   # 飲品管理、評分與熱門 Top 5 API
│   │   │       ├── router.py     # v1 路由總表
│   │   │       └── stores.py     # 店家搜尋與菜單查詢 API
│   │   ├── core/
│   │   │   ├── config.py         # 環境變數與系統參數設定
│   │   │   └── security.py       # 密碼雜湊與 JWT 簽發/驗證
│   │   ├── db/
│   │   │   ├── database.py       # PostgreSQL 連線管理
│   │   │   └── mongodb.py        # MongoDB Atlas 連線與 TTL 索引初始化
│   │   ├── repositories/         # 資料存取層（SQL / PyMongo 查詢）
│   │   ├── schemas/              # Pydantic 請求與回應資料模型
│   │   ├── services/             # 商業邏輯層
│   │   └── main.py               # FastAPI 應用程式主體與 CORS 設定
│   ├── .env.example              # 環境變數範本
│   ├── requirements.txt          # Python 套件清單
│   └── vercel.json               # 後端 Vercel 設定
└── FrontEnd/
    ├── src/
    │   ├── api/
    │   │   └── request.js        # Axios 封裝、JWT 自動夾帶、過期登出與錯誤訊息轉譯
    │   ├── router/
    │   │   └── index.js          # 前端路由與登入/店主角色守衛
    │   ├── stores/
    │   │   └── user.js           # Pinia 使用者登入狀態與 Token 過期檢查
    │   ├── views/
    │   │   ├── FavoritesView.vue     # 我的最愛飲品清單
    │   │   ├── HomeView.vue          # 首頁（本月熱門 Top 5 跑馬燈、多條件搜尋店家）
    │   │   ├── LoginView.vue         # 登入與註冊（支援一般顧客 / 飲料店店主）
    │   │   ├── OwnerDashboard.vue    # 店主後台（僅顯示該店主擁有的店鋪、菜單上架與改價）
    │   │   ├── ReviewHistoryView.vue # 我的評論歷史（篩選、排序、編輯與刪除）
    │   │   └── StoreDetailView.vue   # 店家詳情與菜單、1~10 分評論抽屜與收藏切換
    │   ├── App.vue
    │   └── main.js
    ├── package.json
    └── vercel.json               # 前端 Vercel SPA 路由設定
```

---

## 核心功能

1. **身分驗證與角色權限控管**
   - 支援註冊為「一般顧客（`normal_user`）」或「飲料店店主（`store_owner`）」。
   - 後端透過 `HTTPBearer` 解析 JWT，並以 `require_store_owner` 保護店主專屬端點；前端透過 Vue Router 導航守衛與 Axios 攔截器自動檢查 Token 時效並在 `401` 時安全登出。
2. **店主專屬菜單管理後台（`/owner`）**
   - 依據目前登入店主的 `user_id` 比對店家 `owner_id`，下拉選單僅列出該帳號實際擁有的分店，支援新增飲品、設定分類標籤、調整售價與上下架狀態。
3. **首頁探索、本月熱門榜與多維度篩選（`/`）**
   - 頂部動態跑馬燈展示本月熱門飲品 Top 5（點擊可直接跳轉對應品牌店鋪）。
   - 支援依城市、行政區（選項由 `/api/v1/stores/regions` 依資料庫內的店家動態產生）、固定飲品分類（純茶、奶類、調飲、果茶、其他）與飲品關鍵字即時篩選店家。
4. **店家菜單、收藏與顧客評論系統（`/stores/:id`、`/favorites`、`/history`）**
   - 店家頁面只列出上架中的飲品，自動整理「本店最高評分推薦 Top 3」，並支援分類篩選與價格／評分雙向排序。
   - 登入顧客可對飲品進行收藏／取消收藏（店主下架的收藏會標示「已下架」），或留下 1～10 分評分與最多 500 字評論（支援本人編輯、刪除、依顧客分組摺疊檢視，以及於「我的評論歷史」集中管理）。
5. **非阻塞式使用者行為追蹤（MongoDB Atlas）**
   - 前端於點擊熱門跑馬燈、點擊店家卡片及執行搜尋時，靜默發送事件至 `/api/v1/behaviors/click` 與 `/api/v1/behaviors/search`（回傳 `202 Accepted`）。
   - 若未設定 `MONGODB_URI` 或連線發生異常，後端會安全略過或記錄警告，不影響核心瀏覽與交易流程。

---

## 資料庫建置（從零開始）

系統使用兩個資料庫：**PostgreSQL（Supabase）** 存放所有核心資料，一定要建；**MongoDB Atlas** 只存點擊與搜尋紀錄，可以省略。兩者的備份檔都在這個 repo 裡：

```text
SugarDrink/
├── data_collecting/抓小糖水資料/output/    # PostgreSQL 備份（系統目前使用的資料，13 張表共 334,370 筆）
│   ├── sql/import_supabase.sql           # 步驟 1：建立 13 張表、索引、外鍵、RLS 與 5 個固定分類
│   ├── csv/01_cities.csv … 13_ip_rate_limits.csv   # 步驟 2：各表資料（UTF-8，第一列是欄位名稱）
│   ├── sql/finish_import.sql             # 步驟 3：收尾與 23 項檢查
│   ├── sql/import_csv.psql               # 步驟 2 的 psql 版（一次匯入 12 個 CSV）
│   ├── README_FOR_TEAMMATE.md            # 匯入說明完整版（含常見錯誤排除）
│   └── DATA_REPORT.md                    # 資料來源、清洗規則與模擬方式
├── mongo_backup.json                     # MongoDB 備份（user_behaviors 集合，7 筆點擊紀錄）
└── supabase_backup.sql                   # 開發初期（3 間分店、159 項飲品）的舊備份，僅供對照；建置請用上面的交接包
```

### PostgreSQL（Supabase）

**開始前**：在 Supabase Dashboard 按 **New project** 建立新專案，記下資料庫密碼，等專案狀態變成可用。

**步驟 1：建立資料表結構（貼上即可）**

1. 左側選 **SQL Editor** → **New query**。
2. 用文字編輯器打開 `data_collecting/抓小糖水資料/output/sql/import_supabase.sql`，全選、複製，貼到編輯區 → 按 **Run**。
3. 結果應該是 `tables = 13`、`indexes = 10`、`categories = 5`。

整份腳本在同一個交易裡執行：任何一句出錯就全部不生效，修正後可以直接重跑。

**步驟 2：匯入 CSV（Table Editor，不用安裝任何東西）**

CSV 都在 `data_collecting/抓小糖水資料/output/csv/`。有外鍵的表必須在它參照的表之後匯入，請依下表順序逐表匯入。**跳過 `04_categories.csv`**：步驟 1 已經建好這 5 個分類，再匯入會主鍵重複。

| 順序 | 資料表 | CSV 檔 | 筆數 |
| --- | --- | --- | ---: |
| 1 | `cities` | `01_cities.csv` | 22 |
| 2 | `districts` | `02_districts.csv` | 368 |
| 3 | `brands` | `03_brands.csv` | 19 |
| 4 | `users` | `05_users.csv` | 10,198 |
| 5 | `stores` | `06_stores.csv` | 3,102 |
| 6 | `products` | `07_products.csv` | 814 |
| 7 | `product_categories` | `08_product_categories.csv` | 1,056 |
| 8 | `store_products` | `09_store_products.csv` | 176,283 |
| 9 | `store_monthly_views` | `10_store_monthly_views.csv` | 3,102 |
| 10 | `user_favorites` | `11_user_favorites.csv` | 40,186 |
| 11 | `product_ratings` | `12_product_ratings.csv` | 98,915 |
| 12 | `ip_rate_limits` | `13_ip_rate_limits.csv` | 300 |

每張表的操作：

1. 左側選 **Table Editor** → 點選要匯入的資料表。
2. 上方 **Insert** → **Import data from CSV**。
3. 在 **Upload CSV** 選擇對應的檔案。
4. **Set empty cells as NULL** 維持預設。
5. 按 **Import data**，等進度到 100% 再換下一張表。

- `12_product_ratings.csv`（8.1 MB）與 `09_store_products.csv`（2.8 MB）會花幾分鐘，匯入中請不要關閉分頁。
- 某張表匯入到一半失敗時，已送出的部分會留在表裡：先在 SQL Editor 執行 `TRUNCATE TABLE public.表名 CASCADE;` 清空這張表，再重新匯入它。
- 有安裝 psql 的話，也可以用一行指令完成步驟 1–3，見 [README_FOR_TEAMMATE.md](data_collecting/抓小糖水資料/output/README_FOR_TEAMMATE.md) 第 6 節。

**步驟 3：收尾與檢查（貼上即可）**

1. SQL Editor → **New query** → 貼上 `data_collecting/抓小糖水資料/output/sql/finish_import.sql` 的全部內容 → **Run**。
2. 這支腳本會把 `stores.store_id`、`products.product_id` 改回原本的 `GENERATED ALWAYS`，並重設編號序列（CSV 直接寫入了編號，重設後系統新增門市或飲品時才不會撞號），最後列出 23 項檢查：各表筆數、Identity、Sequence、RLS、索引與限制數量。**`ok` 欄應該全部是 `true`**。

**步驟 4：讓後端連到這個資料庫**

在 Supabase 專案頁上方按 **Connect**，複製 **Transaction pooler**（port 6543）的連線字串，把 `[YOUR-PASSWORD]` 換成資料庫密碼（密碼含 `@`、`#`、`/` 等符號時要先做 URL 編碼），填入 `BackEnd/.env` 的 `DATABASE_URL`（其他變數見下一節「環境變數說明」）。後端已針對 Transaction pooler 關閉 prepared statements（`prepare_threshold=None`），不需要另外設定。

### MongoDB Atlas（可省略）

沒有設定 `MONGODB_URI` 時，後端會自動停用行為紀錄，其他功能照常運作。要啟用的話：

1. 在 MongoDB Atlas 建立 cluster（免費的 M0 即可）與資料庫使用者，並在 **Network Access** 允許你的 IP。
2. 在 cluster 的 **Connect** → **Drivers** 複製連線字串（`mongodb+srv://...`），填入 `BackEnd/.env` 的 `MONGODB_URI`。
3. 不必手動建立集合或索引：後端第一次使用 MongoDB（例如記錄第一筆點擊）時，會自動在 `drink_app_logs` 資料庫建立 `user_behaviors` 集合，以及 `created_at` 的 TTL 索引與 `(event_type, created_at)` 複合索引。
4. （選用）匯入開發期間的 7 筆點擊紀錄 `mongo_backup.json`（Extended JSON 陣列）。可以用 MongoDB Compass 連線後，在 `drink_app_logs` 資料庫建立 `user_behaviors` 集合 → **ADD DATA** → **Import JSON or CSV file** → 選擇 `mongo_backup.json`；或在 repo 根目錄執行：

   ```bash
   mongoimport --uri "<MONGODB_URI>" --db drink_app_logs --collection user_behaviors --jsonArray --file mongo_backup.json
   ```

   TTL 索引會自動刪除超過 `BEHAVIOR_LOG_TTL_DAYS`（預設 30 天）的紀錄。這 7 筆的時間是 2026-12-12（UTC），過期後才匯入的話會很快被刪除，屬於正常現象。

### 建好之後：測試帳號

模擬產生的帳號密碼無法登入，請用下列 Demo 帳號測試（也可以在登入頁自行註冊新帳號）：

| 帳號 | 密碼 | 角色 | 內容 |
| --- | --- | --- | --- |
| `demo_user_1` | `Boba#2026u1` | 一般顧客 | 已有 30 筆評分、12 筆收藏 |
| `demo_user_2` | `Boba#2026u2` | 一般顧客 | 已有 10 筆評分、5 筆收藏 |
| `demo_user_3` | `Boba#2026u3` | 一般顧客 | 新帳號，沒有評分與收藏 |
| `demo_owner_1` | `Owner#2026o1` | 店主 | 清心福全德行東店（store 1）、文大店（store 2）、承德店（store 3，已歇業） |

完成下方「本機開發與啟動步驟」後，在首頁選「台北市」、「士林區」並輸入飲料關鍵字「珍珠奶茶」搜尋，應該會出現「清心福全 - 德行東店」，代表資料庫已經建置完成。

---

## 環境變數說明

後端只會讀取 `BackEnd/.env`。請擇一方式建立：

- 若專案根目錄已有 `env`，複製過去即可：`cp env BackEnd/.env`
- 否則請參考 `BackEnd/.env.example` 自行填入連線資訊

行為紀錄 TTL 變數名稱必須為 `BEHAVIOR_LOG_TTL_DAYS`（程式不會讀取 `MONGODB_BEHAVIOR_TTL_DAYS`）。含帳密的環境檔請勿提交到 Git。

| 變數名稱 | 必填 | 說明與預設值 |
| --- | --- | --- |
| `DATABASE_URL` | 是 | PostgreSQL 資料庫連線字串 |
| `JWT_SECRET_KEY` | 是 | JWT Token 簽章密鑰 |
| `MONGODB_URI` | 否 | MongoDB Atlas 連線字串（例如 `mongodb+srv://...`）；未設定時自動停用行為紀錄 |
| `MONGODB_DB_NAME` | 否 | MongoDB 資料庫名稱，預設為 `drink_app_logs` |
| `BEHAVIOR_LOG_TTL_DAYS` | 否 | 使用者行為紀錄自動過期天數（TTL Index），預設為 `30` 天 |
| `CORS_ORIGINS` | 否 | 允許跨域請求的前端網址（以逗號分隔），預設為 `http://localhost:5173,http://127.0.0.1:5173` |
| `TOP_DRINKS_MIN_RATINGS` | 否 | 本月熱門飲品 Top 5 最低評分則數門檻，預設為 `5` |

> **前端環境變數（尚未部署）**：可在 `FrontEnd/.env` 設定 `VITE_API_BASE_URL` 指定後端 API 網址，未設定時預設連線至 `http://127.0.0.1:8000/api/v1`。

---

## 本機開發與啟動步驟

### 1. 啟動後端（FastAPI）

請先依您的作業系統自行建立並啟用 Python 虛擬環境（`venv`），再安裝相依套件與啟動後端服務：

```bash
cd BackEnd

# 1. 請依您的作業系統建立並啟用虛擬環境（venv）
#    - macOS / Linux / WSL 範例：python3 -m venv .venv && source .venv/bin/activate
#    - Windows (PowerShell) 範例：python -m venv .venv; .\.venv\Scripts\Activate.ps1

# 2. 安裝相依套件（含 uvicorn、certifi）
pip install -r requirements.txt

# 3. 確認 BackEnd/.env 已存在並填妥後啟動服務
python -m uvicorn app.main:app --reload --port 8000 --env-file .env
```

- 健康檢查：`http://127.0.0.1:8000/health`
- Swagger API 互動文件：`http://127.0.0.1:8000/docs`

未建立 `BackEnd/.env` 時，啟動會因缺少 `DATABASE_URL` 而失敗。

### 2. 啟動前端（Vue 3 + Vite）

需 Node.js **20.19+** 或 **22+**（Vite 8 要求）。開啟另一個終端機視窗：

```bash
cd FrontEnd
npm install
npm run dev
```

啟動後依終端機提示開啟瀏覽器（預設為 `http://localhost:5173`）。本機開發不必另外建立 `FrontEnd/.env`，前端會預設連到 `http://127.0.0.1:8000/api/v1`。

---

## 前端路由與後端 API 概覽

### 前端頁面路由
- `/`：首頁（熱門飲品跑馬燈、店家地區與分類搜尋）
- `/stores/:id`：店家菜單、推薦飲品與顧客評論區
- `/login`：會員登入與註冊
- `/favorites`：我的最愛飲品清單（需登入）
- `/history`：我的評論歷史管理（需登入）
- `/owner`：店主菜單管理後台（限 `store_owner` 角色）

### 後端 API 模組（前綴 `/api/v1`）
- `/api/v1/auth`：帳號註冊、登入與 JWT 簽發
- `/api/v1/stores`：店家多條件搜尋、城市與行政區選項、單一店家資訊與菜單查詢
- `/api/v1/products`：熱門飲品 Top 5、店主新增／修改飲品、飲品評分與個人評論查詢
- `/api/v1/favorites`：查詢個人收藏清單、切換飲品收藏狀態
- `/api/v1/behaviors`：記錄 `click` 與 `search` 使用者行為事件