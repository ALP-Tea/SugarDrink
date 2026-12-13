# 小糖水（SugarDrink）

手搖飲店家探索、飲品菜單查詢、個人收藏與顧客評論平台，並結合使用者行為追蹤（點擊、搜尋紀錄）的雙資料庫前後端分離專案。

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
   - 支援依城市（台北市／新北市）、行政區、固定飲品分類（純茶、奶類、調飲、果茶、其他）與飲品關鍵字即時篩選店家。
4. **店家菜單、收藏與顧客評論系統（`/stores/:id`、`/favorites`、`/history`）**
   - 店家頁面自動整理「本店最高評分推薦 Top 3」，並支援分類篩選與價格／評分雙向排序。
   - 登入顧客可對飲品進行收藏／取消收藏，或留下 1～10 分評分與最多 500 字評論（支援本人編輯、刪除、依顧客分組摺疊檢視，以及於「我的評論歷史」集中管理）。
5. **非阻塞式使用者行為追蹤（MongoDB Atlas）**
   - 前端於點擊熱門跑馬燈、點擊店家卡片及執行搜尋時，靜默發送事件至 `/api/v1/behaviors/click` 與 `/api/v1/behaviors/search`（回傳 `202 Accepted`）。
   - 若未設定 `MONGODB_URI` 或連線發生異常，後端會安全略過或記錄警告，不影響核心瀏覽與交易流程。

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
- `/api/v1/stores`：店家多條件搜尋、單一店家資訊與菜單查詢
- `/api/v1/products`：熱門飲品 Top 5、店主新增／修改飲品、飲品評分與個人評論查詢
- `/api/v1/favorites`：查詢個人收藏清單、切換飲品收藏狀態
- `/api/v1/behaviors`：記錄 `click` 與 `search` 使用者行為事件