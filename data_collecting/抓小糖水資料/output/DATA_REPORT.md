# 小糖水系統 — 資料建置報告（DATA_REPORT）

> 由 `src/build_handoff.py` 依 `output/csv/`、`data/processed/` 與 `src/config/` 自動統計產生；報告裡的數字都是從檔案重新計算的，請勿手動修改。資料更新後重跑 `python src/simulate_data.py` 會自動重建本報告。
> 資料指紋（13 個 CSV 的 SHA-256）：`e71f538995212aff`；資料快照時間 2026-12-13 23:59:59（UTC+8）；平台上線日 2025-01-01；亂數種子 20261213（同一種子重跑會得到完全相同的 CSV）。

## 1. 每張表的實際筆數

| 檔案 | 資料表 | 筆數 | 資料性質 | 內容 |
|---|---|---|---|---|
| `01_cities.csv` | cities | 22 | 真實（政府開放資料） | 內政部國土測繪中心 NLSC 開放 API：全台 22 縣市 |
| `02_districts.csv` | districts | 368 | 真實（政府開放資料） | NLSC 開放 API：368 個鄉鎮市區 |
| `03_brands.csv` | brands | 19 | 真實 | 同時抓到門市與飲品的手搖飲品牌 |
| `04_categories.csv` | categories | 5 | 固定值 | 純茶、奶類、果茶、調飲、其他 |
| `05_users.csv` | users | 10,198 | 模擬 | 一般使用者 8,150＋店主 2,048（含 5 組 Demo 帳號） |
| `06_stores.csv` | stores | 3,102 | 真實＋模擬欄位 | 店名、縣市、行政區來自品牌官網；店主、營業狀態、時間為模擬 |
| `07_products.csv` | products | 814 | 真實 | 品名來自品牌官網；價格 142 項為官網標價、672 項為推估 |
| `08_product_categories.csv` | product_categories | 1,056 | 規則分類 | 依品名把每項飲品對應到 1~2 個固定分類 |
| `09_store_products.csv` | store_products | 176,283 | 模擬 | 每店上架所屬品牌 85%~100% 的飲品，含區域價差與供應狀態 |
| `10_store_monthly_views.csv` | store_monthly_views | 3,102 | 模擬 | 每店一筆 2026-12 瀏覽數（長尾分佈） |
| `11_user_favorites.csv` | user_favorites | 40,186 | 模擬 | 一般使用者收藏的門市飲品（Zipf 長尾） |
| `12_product_ratings.csv` | product_ratings | 98,915 | 模擬 | 1~10 分評分與繁中短評（Zipf 長尾、午餐／下午茶時段集中） |
| `13_ip_rate_limits.csv` | ip_rate_limits | 300 | 模擬 | 登入失敗次數與封鎖狀態（只用保留給文件與測試的 IP 位址段） |
| **合計** |  | **334,370** |  |  |

## 2. 匯出範圍

`data/processed/` 保存第一階段抓到的全部真實資料：24 個品牌、3,235 間門市、997 項飲品。交接包只匯出**同時有門市與飲品**的 19 個品牌，以及這些品牌的**全部**門市（3,102 間，不抽樣）與全部飲品（814 項）。product_id 依原始順序重新編為 1~814，store_id 為 1~3,102，與 `data/processed/` 的對照表在 `data/interim/sim/product_map.csv`、`store_map.csv`。

未匯出的品牌（原始資料仍保留在 `data/processed/`）：

| 品牌 | 原因 | 門市 | 飲品 | 爬蟲紀錄 |
|---|---|---|---|---|
| 可不可熟成紅茶 | 有飲品、沒有門市資料 | 0 | 40 | stores not scraped: store finder is loaded via POST admin-ajax (no static list) |
| 大苑子 | 有飲品、沒有門市資料 | 0 | 82 | stores not scraped: retail-html/<region>/ only embeds https://dayungs-vip.eilis-ai.com/shopInfo (Vue single-page app, store data loaded by JavaScript) -- no static store list on the official site |
| 茶湯會 | 有門市、沒有飲品資料 | 133 | 0 | menu: 北區門市 menu is only a JPG image (2026_11月小DM_價目_北區(N)); no text drink list on tw.tp-tea.com (飲品標示 page has no text table either) -> menu left empty |
| 八曜和茶 | 有飲品、沒有門市資料 | 0 | 9 | stores not scraped: address/ shows store cards as images (112 image layers, 47 Google-Maps buttons); no store name/address exists as text |
| 日出茶太 | 有飲品、沒有門市資料 | 0 | 52 | stores not scraped: https://www.chatime.com.tw/zh/locations-zh/ returns HTTP 403 (Cloudflare JavaScript challenge) and /en/locations/ needs JavaScript; the challenge is not bypassed and not retried |

匯出的品牌：

| 品牌 | 門市 | 其中 CLOSED | 飲品 | 官網標價飲品 | store_products | 評分 | 收藏 |
|---|---|---|---|---|---|---|---|
| 清心福全 | 873 | 71 | 100 | 0 | 80,726 | 40,086 | 16,241 |
| 麻古茶坊 | 365 | 22 | 45 | 0 | 15,127 | 12,560 | 5,086 |
| 迷客夏 | 336 | 22 | 48 | 0 | 14,927 | 10,987 | 4,658 |
| 茶之魔手 | 188 | 8 | 51 | 0 | 8,858 | 4,850 | 1,883 |
| COMEBUY | 185 | 9 | 75 | 0 | 12,866 | 4,271 | 1,766 |
| TEA TOP第一味 | 184 | 6 | 55 | 0 | 9,145 | 5,340 | 2,180 |
| 龜記茗品 | 131 | 4 | 45 | 0 | 5,489 | 5,009 | 1,969 |
| 一沐日 | 114 | 5 | 53 | 53 | 5,620 | 4,346 | 1,798 |
| 烏弄 | 107 | 5 | 44 | 44 | 4,330 | 1,713 | 660 |
| 青山 | 92 | 10 | 42 | 0 | 3,577 | 1,922 | 778 |
| 五桐號 | 87 | 6 | 48 | 0 | 3,848 | 1,513 | 616 |
| 大茗本位製茶堂 | 81 | 3 | 39 | 0 | 2,910 | 1,453 | 606 |
| 先喝道 | 76 | 6 | 54 | 4 | 3,790 | 964 | 417 |
| 鶴茶樓 | 69 | 7 | 12 | 0 | 780 | 893 | 363 |
| 珍煮丹 | 65 | 3 | 17 | 0 | 1,026 | 1,111 | 434 |
| 拾汣茶屋 | 49 | 6 | 41 | 41 | 1,842 | 620 | 236 |
| 上宇林 | 48 | 3 | 19 | 0 | 857 | 686 | 276 |
| 金茶伍 | 31 | 2 | 5 | 0 | 155 | 381 | 140 |
| 再睡5分鐘 | 21 | 4 | 21 | 0 | 410 | 210 | 79 |
| **合計** | 3,102 | 202 | 814 | 142 | 176,283 | 98,915 | 40,186 |

## 3. 真實資料來源

### 3.1 縣市與行政區

- 內政部國土測繪中心（NLSC）開放 API：`https://api.nlsc.gov.tw/other/ListCounty`（22 縣市）與 `https://api.nlsc.gov.tw/other/ListTown1/{縣市代碼}`（368 個鄉鎮市區，戶政版）。縣市與行政區名稱的「臺」一律轉為「台」。

### 3.2 品牌、飲品與門市（各品牌官網的靜態 HTML）

| 品牌 | 官網 | 菜單來源 | 門市來源 | 採集限制（爬蟲紀錄） |
|---|---|---|---|---|
| 清心福全 | https://www.chingshin.tw/ | https://www.chingshin.tw/product.php | https://www.chingshin.tw/store.php | — |
| 麻古茶坊 | https://www.macutea.com.tw/ | https://www.macutea.com.tw/drink.php（共 10 頁） | https://www.macutea.com.tw/shop.php | — |
| 迷客夏 | https://www.milksha.com/ | https://www.milksha.com/products.php（共 7 頁） | https://www.milksha.com/store.php（共 2 頁） | skipped non-drink series: 嚼對配料；prices not scraped: only in PDF menus under /upload/price/ (robots.txt: Disallow /upload/) |
| 茶之魔手 | https://www.teamagichand.com.tw/ | https://www.teamagichand.com.tw/product/（共 14 頁） | https://www.teamagichand.com.tw/store/ | — |
| COMEBUY | https://www.comebuy2002.com.tw/ | https://www.comebuy2002.com.tw/products/drink/（共 9 頁） | https://www.comebuy2002.com.tw/store/Taiwan/ | — |
| TEA TOP第一味 | https://www.teatop.com.tw/ | https://www.teatop.com.tw/tea/68/（共 8 頁） | https://www.teatop.com.tw/ | — |
| 龜記茗品 | https://www.guiji-group.com/ | https://www.guiji-group.com/drinks（共 7 頁） | https://www.guiji-group.com/location（共 20 頁） | prices not scraped: printed only in the regional menu images (upload_file/productMenu/*.jpg)；skipped non-Taiwan store regions on the official list: 亞洲, 海外 |
| 一沐日 | https://www.aniceholiday.com.tw/ | https://www.aniceholiday.com.tw/beverages-menu（共 2 頁） | https://www.aniceholiday.com.tw/store（共 11 頁） | — |
| 烏弄 | https://unocha.com.tw/ | https://unocha.com.tw/drinks.php | https://unocha.com.tw/store.php | — |
| 青山 | https://peak-tea.com/ | https://peak-tea.com/classic-tea/（共 2 頁） | https://peak-tea.com/all-stores/ | no prices in text: product cards/detail pages print none; full menu /tea-menu/ is an image |
| 五桐號 | https://www.wootea.com/ | https://www.wootea.com/products/（共 8 頁） | https://www.wootea.com/store/ | — |
| 大茗本位製茶堂 | https://www.damingtea.com.tw/ | https://www.damingtea.com.tw/products/（共 8 頁） | https://www.damingtea.com.tw/stores/ | — |
| 先喝道 | https://www.taotaotea.com.tw/ | https://www.taotaotea.com.tw/pages/drinks（共 57 頁） | https://www.taotaotea.com.tw/pages/北部門市（共 4 頁） | menu/drink pages print no prices (series menus are images); 4 drink price(s) taken from official launch pages |
| 鶴茶樓 | https://hechaloutea.com.tw/ | https://hechaloutea.com.tw/（共 5 頁） | https://hechaloutea.com.tw/shops/?location=taiwan-area（共 7 頁） | menu: prices only in the JPG menu on /drinks/ -> names from the 2.0 series news posts, no prices |
| 珍煮丹 | https://www.truedan.com.tw/ | https://www.truedan.com.tw/product.php | https://www.truedan.com.tw/store.php（共 19 頁） | prices not scraped: per-store-type price lists on product.php are images only；no stores listed for region 彰化 (https://www.truedan.com.tw/portal_d1_cnt.php?s_contury=1&s_city=11)；no stores listed for region 宜蘭 (https://www.truedan.com.tw/portal_d1_cnt.php?s_contury=1&s_city=42)；skipped non-Taiwan store regions: 英國, 中國大陸 |
| 拾汣茶屋 | https://www.19teahouse.com/ | https://www.19teahouse.com/products | https://www.19teahouse.com/locations（共 2 頁） | — |
| 上宇林 | https://www.shangyulin.com.tw/ | https://www.shangyulin.com.tw/product.php（共 9 頁） | https://www.shangyulin.com.tw/location.php（共 6 頁） | menu: prices not in text (線上菜單 about.php is JPG; product pages show hidden '0' placeholders) -> names only |
| 金茶伍 | https://www.woocha.com.tw/ | https://www.woocha.com.tw/ | https://woocha.com.tw/stores/ | full menu not in text: /menu/ menus (中北部/南部) and 熱量表 are images; only the homepage TOP5 drink names are printed as text -> no prices |
| 再睡5分鐘 | https://www.napteazzz.com/ | https://www.napteazzz.com/recommendations | https://www.napteazzz.com/門市據點 | only 21 of 39 drinks are in the static HTML (Wix slideshows render 3 slides; the rest load via Wix JS page data) -> remaining drinks not scraped；no prices in text: menu pages (/recommendations/菜單menu, /茶飲資訊與產地表) are images；skipped 16 overseas 香港 stores listed on the same page |

### 3.3 未採用或無法取得的來源

- **findrink.tw**：Terms of service (https://findrink.tw/terms, 2026-01) forbid automated bulk extraction (爬蟲、機器人). Not crawled; the 3 pages fetched by the first probe are not used.
- **wanpotea.com**：robots.txt disallows our crawler (萬波島嶼紅茶 official site). Not crawled.
- **50嵐**：官網無法取得（www.50lan.com.tw 連線逾時）
- **CoCo都可**：爬蟲已執行但沒有可用資料（menu left empty: no Traditional-Chinese Taiwan menu on the official site -- coco-tea.com is the English global site (html lang=en, no language switch / hreflang, English-only sitemap, /tw/ and /zh-tw/ return HTTP 410); 70 English product names on /Products were not recorded；stores not scraped: the official store finder (/Stores) offers 24 countries and Taiwan is not one of them (no Taiwan store list on the official site)）
- **得正**：官網無法取得（oolongteaproject.com.tw 網域不存在；www.dejeng.com.tw 網域不存在；www.oolongteaproject.com TLS/SSL 連線失敗）
- **約翰紅茶公司**：官網無法取得（johnteacompany.com 網域不存在；www.johntea.com HTTP 403；www.johnteacompany.com 網域不存在）
- **萬波島嶼紅茶**：官網無法取得（wanpotea.com robots.txt 不允許；www.wanpotea.com robots.txt 不允許）
- **鮮茶道**：已抓取（快取保留）但未採用 — www.presotea.com 的 robots.txt 明確禁止 Anthropic AI 代理（anthropic-ai, claude-web, claudebot）；本專案爬蟲雖符合 User-agent: * 規則，但由 AI 助理操作，預設不採用（可在 src/config/source_policy.json 開啟）
- **老賴茶棧**：官網無法取得（liketea.com.tw 網域不存在；www.liketea.com 網域不存在；www.liketea.com.tw 網域不存在）
- **UG**：官網無法取得（ugtea.com.tw 網域不存在；www.ug-tea.com 網域不存在；www.ugtea.com.tw 網域不存在）
- **春陽茶事**：官網可連線（http://www.chunyangtea.com/），但菜單／門市沒有可用的靜態 HTML（JS 動態載入、圖片菜單或 AJAX 查詢），未抓取
- **天仁喫茶趣**：官網可連線（https://www.tenren.com.tw/），但菜單／門市沒有可用的靜態 HTML（JS 動態載入、圖片菜單或 AJAX 查詢），未抓取
- **樺達奶茶**：官網可連線（https://huadamilktea.com/），但菜單／門市沒有可用的靜態 HTML（JS 動態載入、圖片菜單或 AJAX 查詢），未抓取
- **茶聚**：官網無法取得（www.chaju.com.tw 網域不存在）
- **Mr. Wish**：已抓取（快取保留）但未採用 — www.mr-wish.com 的 robots.txt 明確禁止 Anthropic AI 代理（anthropic-ai, claude-web, claudebot）；本專案爬蟲雖符合 User-agent: * 規則，但由 AI 助理操作，預設不採用（可在 src/config/source_policy.json 開啟）
- **吃茶三千**：官網無法取得（www.chicha3000.com 網域不存在；www.chicha3000.com.tw 網域不存在）
- **丸作食茶**：官網無法取得（www.wanzuo.com.tw 網域不存在）
- 另外，第 2 節的 5 個品牌已抓到部分資料，但因為缺門市或缺飲品而不匯出。

### 3.4 爬蟲禮儀與請求統計

- 實際對外請求 740 次、涵蓋 83 個網域（2026-12-13T00:39 ~ 2026-12-13T01:23，UTC+8）；HTTP 狀態碼 200：649 次、403：3 次、404：7 次、410：3 次、500：2 次，另有 76 次連線失敗（網域不存在、逾時或 TLS 錯誤）。
- 每次請求間隔隨機 1.5~2.0 秒；先讀 robots.txt，不允許就跳過；User-Agent 標明為課程用途爬蟲；所有回應（含錯誤）都快取在 `data/raw/`，重跑只讀快取。
- 只解析靜態 HTML 與政府開放資料；不下載圖片、不抓網友評論或個資；會員、登入、AJAX／POST 查詢一律不抓。
- 明細：`logs/crawl_requests.jsonl`（每次請求）、`logs/menu_cleaning.log`、`logs/store_cleaning.log`（清洗紀錄）、`data/processed/SCRAPE_REPORT.md`（第一階段報告）。

## 4. 清洗規則

### 4.1 地址與門市

- 縣市與地址一律「臺」→「台」、全形轉半形、去除郵遞區號與空白；舊縣市／鄉鎮名改為現名（例如台北縣板橋市→新北市板橋區）。
- 每間門市都要對齊 `districts` 的（縣市, 行政區）。地址沒寫行政區時，依同縣市同一路段的其他門市推斷（至少 2 間且全在同一區），或依店名、網頁標題判斷；仍無法判斷就不收錄。
- 同品牌同地址只保留一筆；同品牌同店名（例如多個「站前店」）在店名後加上行政區。
- 官網門市頁標示「整修中」「裝修」的門市設為 `CLOSED`（`CLOSED` 一律表示已歇業）。

匯出的 19 個品牌在官網門市列表上共有 3,129 筆，處理結果：

| 處理 | 門市數 | 說明 |
|---|---|---|
| 海外門市，不收錄 | 15 | TEA TOP第一味 15 |
| 無法判定行政區，不收錄 | 11 | 上宇林 4、拾汣茶屋 2、迷客夏 1、麻古茶坊 1、珍煮丹 1、COMEBUY 1、烏弄 1 |
| 重複門市合併 | 1 | 同品牌同地址 |
| **收錄** | **3,102** | 分佈在 21 縣市、271 個行政區 |
| 其中：店名加上行政區 | 312 | 同品牌重複店名，例如「站前店」→「站前店(大同區)」 |
| 其中：行政區為推斷 | 9 | 依同路段 7、依店名 1、依網頁標題 1 |
| 其中：整修中／裝修 → CLOSED | 2 | 官網門市頁的標示 |

### 4.2 飲品名稱與分類

- 品名去除「新品／NEW／限定」等前綴與 (冷)(熱)(L) 等後綴；過濾非飲品（蛋糕、厚片、霜淇淋、茶葉禮盒、周邊、純加料等）；同品牌重複品項合併。
- 分類只用 SPEC 固定的 5 類，以品名關鍵字為主、官網原始分類為輔，每項飲品 1~2 類：第一類＝含奶→奶類、否則含水果→果茶、否則為茶→純茶；第二類＝奶＋水果→果茶，或有奶蓋／冬瓜／多多／蜂蜜黑糖／冰沙／複合配料→調飲；四類都不符才歸「其他」（咖啡、可可、穀物養生、純仙草等）。
- 結果：純茶 207、奶類 288、果茶 260、調飲 263、其他 38（筆數）；1 類的飲品 572 項、2 類的飲品 242 項。

### 4.3 價格（一律為大杯 L）

| 價格來源 | 飲品數 | 說明 |
|---|---|---|
| official_L | 89 | 官網文字標示的大杯 (L) 價（有分區時取北部） |
| official_single_size | 53 | 官網只標一種容量的價格（單一尺寸） |
| estimated_model | 672 | 官網沒有文字價格（菜單是圖片或 PDF）：以分類價格模型推估 |

- 官網標價的品牌：一沐日 53、烏弄 44、拾汣茶屋 41、先喝道 4（一沐日 全品項只有單一容量）；其餘品牌的菜單是圖片或 PDF，沒有文字價格。
- 價格模型以第一階段全部 181 個官網標價擬合（含未匯出的可不可熟成紅茶）：各類 L 價中位數 {"tea": 40, "milk": 57.5, "fruit": 60, "coffee": 65, "herbal": 50}；加價特徵 {"fresh_milk": 15, "foam": 10, "chewy": 5, "seasonal": 10, "premium_fruit": 15}；有標價品牌的係數 {"可不可熟成紅茶": 1.0, "一沐日": 1.0, "烏弄": 1.083, "拾汣茶屋": 0.917}；平價品牌係數（假設，見 `src/config/price_tiers.json`） {"清心福全": 0.85, "茶之魔手": 0.85, "TEA TOP第一味": 0.85, "鮮茶道": 0.85, "日出茶太": 0.85, "老賴茶棧": 0.85}。推估價取 5 元整數倍、限制在 25~120 元（這只是推估的取整方式，不是資料限制：官網標價保留原值，例如拾汣茶屋的 64、69、74 元）；每筆推估的計算過程記錄在 `data/processed/products_detail.csv` 的 `price_basis` 欄。
- 官網標價超出 20~180 元視為異常，改用推估價。
- 匯出飲品的價格範圍：最低 25、中位數 60、最高 120 元。

### 4.4 區域限定與季節限定飲品

官網備註標示限定的飲品共 17 項：區域限定的只上架在該區域的門市；限定 3~11 月供應的在 12 月資料中 `is_available` 一律為 false。

| 品牌 | 飲品 | 區域限定 | 季節限定 |
|---|---|---|---|
| TEA TOP第一味 | 8冰綠 | 中部、南部限定 |  |
| TEA TOP第一味 | 奶蓋日月紅 | 北部限定 |  |
| TEA TOP第一味 | 奶蓋茉綠 | 北部限定 |  |
| TEA TOP第一味 | 奶蓋鐵觀音 | 北部限定 |  |
| TEA TOP第一味 | 奶蓋青茶 | 北部限定 |  |
| TEA TOP第一味 | 翡翠檸檬 | 中部、南部限定 |  |
| TEA TOP第一味 | 芒果冰沙 | 中部、南部限定 |  |
| TEA TOP第一味 | 芒果綠茶 | 中部、南部限定 |  |
| TEA TOP第一味 | 鮮萃百香綠 | 中部限定 |  |
| 烏弄 | 桑莓紅玉 | 北部、中部限定 |  |
| 烏弄 | 桑莓鮮奶 | 北部、中部限定 |  |
| 烏弄 | 菊花冬露 |  | 12 月不供應（限定 3~11 月） |
| 烏弄 | 蔗是冬片 | 北部、南部限定 |  |
| 烏弄 | 蔗是檸檬綠 | 北部、南部限定 |  |
| 烏弄 | 蜜桃果粒紅玉 | 北部、南部限定 |  |
| 烏弄 | 蜜魯 | 北部、南部限定 |  |
| 烏弄 | 黃金菊花茶 |  | 12 月不供應（限定 3~11 月） |

## 5. 模擬資料的方法、參數與實際結果

所有參數在 `src/config/simulation.json`，程式為 `src/simulate_data.py`。每個元件使用獨立的亂數串流（`numpy` SeedSequence，種子 20261213）。

### 5.1 共同設定

- 時間範圍：平台上線 2025-01-01 至快照 2026-12-13 23:59:59（UTC+8）；門市、評分、收藏與一般使用者都在上線日之後，只有 94 個店主帳號在上線前預先建立（見 5.3）；所有時間欄位都寫成 ISO-8601 並帶 `+08:00`。
- 日期權重＝月份季節性（1~12 月 0.75, 0.75, 0.85, 0.95, 1.1, 1.25, 1.35, 1.35, 1.15, 1.0, 0.9, 0.85，夏季手搖飲旺季）× 週末 1.25；註冊時間再乘上 exp(天數 / 400)（使用者逐月成長）。
- 區域：北部＝台北市、新北市、基隆市、桃園市、新竹市、新竹縣、宜蘭縣；中部＝苗栗縣、台中市、彰化縣、南投縣、雲林縣；南部＝嘉義市、嘉義縣、台南市、高雄市、屏東縣；東部＝花蓮縣、台東縣；離島＝澎湖縣、金門縣、連江縣。

### 5.2 熱門度模型（評分、收藏、瀏覽數共用）

- 門市熱度＝（品牌門市數 / 各品牌中位數）^0.15 × 縣市熱度 × 對數常態雜訊（σ = 0.5），CLOSED 門市再 × 0.2；依熱度排名給 Zipf–Mandelbrot 權重 1 / (名次 + 8)^1.0。縣市熱度：台北市 1.8、新北市 1.3、台中市 1.25、高雄市 1.15、新竹市 1.15、桃園市 1.1、台南市 1.05、新竹縣 1.0、基隆市 0.9、彰化縣 0.85，其他縣市依區域 北部 0.9、中部 0.8、南部 0.8、東部 0.65、離島 0.6。
- 飲品熱度在品牌內排名：品名或備註有「招牌／人氣／推薦／經典」等字 ×3、珍珠／波霸 ×1.6、奶類 ×1.3、果茶 ×1.15、其他 ×0.6、限定品 ×0.7，官網排序越前面越高，再乘對數常態雜訊；權重 1 / 名次^0.9。
- 飲品品質（平均分數）＝ 6.6 + 1.8 ×（1 − 品牌內熱門百分位）² + N(0, 0.35)；每個品牌約 6% 的非熱門飲品設為「雷品」（品質 4.2 ± 0.5）。

### 5.3 users

- 一般使用者 8,150 人（設定值 `normal_users`，含 3 組 Demo），店主 2,048 人（含 2 組 Demo；店主人數由門市分組決定），合計 10,198 人。
- user_id：一般使用者為英文暱稱（例如 `otter8108`、`bubbly_yuzu22`、`greentiger`），店主為 `owner_0001`、`owner_0002` 這種格式；全部至少 2 個字元。
- password_hashed：5 組 Demo 帳號各有獨立的 bcrypt hash；其餘帳號從 50 組預先產生的 bcrypt （`$2b$`、rounds = 10）hash 隨機指派，原始密碼隨機產生後丟棄。
- bind_email：目標 85% 有值 → 實際 84.3%；格式為 user_id@網域，網域只用保留給文件範例的 example.com、example.net、example.org（RFC 2606）。
- 登入鎖定：目標 2% → 實際 204 人（2.0%）有 failed_login_attempts 5~9 與 locked_until（最後一次失敗在快照前 14 天內，鎖 15／30／60 分鐘）。
- created_at：一般使用者在上線日到快照前一天之間（依 5.1 的日期權重，時段 55% 落在 18:00–24:00、35% 落在 09:00–18:00、10% 落在 00:00–09:00）；店主帳號建立在自己第一間門市上架前 1 小時到 21 天，但不早於上線前 14 天（模擬上線前先招募店家）→ 94 個店主帳號早於上線日，最早 2024-12-18。

一般使用者（不含 Demo）每季註冊人數：

| 2025Q1 | 2025Q2 | 2025Q3 | 2025Q4 | 2026Q1 | 2026Q2 | 2026Q3 | 2026Q4 |
|---|---|---|---|---|---|---|---|
| 315 | 571 | 804 | 786 | 725 | 1,463 | 2,039 | 1,444 |

### 5.4 stores（模擬欄位）

- owner_id：同品牌、同縣市的門市分組給同一位店主，每組 1 間 55%、2 間 30%、3 間 15%（每位店主 1~3 間）→ 實際 1 間 1,229 人、2 間 584 人、3 間 235 人。
- operating_status：目標 CLOSED 6.5% → 實際 202 間（6.5%），包含官網標示整修／裝修的 2 間、Demo 店主刻意設定的 1 間，其餘隨機；沒有 BREAK。
- created_at：70% 在上線初期（至 2025-06-30）集中進駐，其餘在之後到快照前 30 天之間；updated_at ≥ created_at，45% 的營業中門市從未更新；CLOSED 門市的 updated_at 就是歇業時間（快照前 120 天內），之後不會再有評分或收藏。

### 5.5 store_products

- 每間門市上架所屬品牌 85%~100% 的飲品（熱門飲品較常上架；區域限定飲品只在該區域上架）→ 實際每店 5~100 項（中位數 47），占品牌菜單 85.0%~100.0%（平均 92.5%）。
- sell_price：多數等於 default_price；台北市、新北市 30% 的門市 +5 元，中部、南部 30% 的門市 −5 元 → 實際門市數 -5 元 536 間、原價 2,358 間、+5 元 208 間；76.8% 的上架紀錄等於 default_price。
- is_available：營業中門市目標 93% → 實際 92.9% 為 true；CLOSED 門市與 12 月不供應的季節限定飲品一律 false（CLOSED 門市為 true 的筆數：0）。

### 5.6 store_monthly_views

- view_count ＝ 800 × 門市數 × 門市權重占比 × 對數常態雜訊（σ = 0.25），CLOSED 再 × 0.15；year_month 固定 `2026-12`。
- 實際：中位數 277、P90 1,380、最高 47,766、總計 2,490,430；台北市門市中位數 590、CLOSED 門市中位數 21。

### 5.7 product_ratings

- 筆數：每位一般使用者的評分數 ~ Poisson(λ)，λ ∝ 活躍度（對數常態 σ = 1.0）× 2026 年內的註冊時長占比，總和調到目標 100,000，每人上限 400 筆；Demo 帳號固定筆數 → 實際 98,915 筆，略少於目標（每人上限與 Poisson 抽樣的隨機誤差）；來自 7,342 位使用者（每人中位數 7、P90 32、最多 400）。
- 挑門市與飲品：75% 挑使用者所在縣市的門市、其餘不限縣市，依 5.2 的門市權重；再依飲品權重挑該店菜單上的飲品；同一使用者不重複評同一門市的同一飲品。
- 時間：2026-01-01 之後、晚於使用者註冊與門市建立、早於 CLOSED 門市歇業；日期依 5.1 權重，時段 42% 落在 11:30–13:30、38% 落在 14:30–17:00、20% 落在 08:00–22:30 → 實際午餐 11:30–13:30 占 44.9%、下午茶 14:30–17:00 占 41.3%。
- score ＝ round（飲品品質 ＋ 門市效果 N(0, 0.45) ＋ 使用者偏好 N(0, 0.75) ＋ 雜訊 N(0, 1.1)），限制在 1~10 → 實際平均 7.67，8~10 分 56.6%、1~4 分 3.0%。
- comment：目標 45%（極端分數 ≤4 或 ≥9 較常留言）→ 實際 45.0%，25,969 種不同句子。評論由模板組合，依分數決定語氣，並提到該飲品的特色（茶、奶、水果、珍珠等）與甜度冰塊；不含任何真實網友評論。
- is_edited：目標 12%（有留言的較常編輯）→ 實際 12.0%；is_deleted：目標 3%（低分較常刪除）→ 實際 3.0%。
- 長尾：前 10% 的門市拿到 57.3% 的評分；每店平均 31.9 筆、中位數 13、最多 1,360；沒有評分的門市 0 間、沒有評分的飲品 0 項。

分數分佈：

| 分數 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| 筆數 | 73 | 231 | 675 | 1,951 | 5,638 | 12,849 | 21,529 | 24,187 | 18,560 | 13,222 |
| 占比 | 0.1% | 0.2% | 0.7% | 2.0% | 5.7% | 13.0% | 21.8% | 24.5% | 18.8% | 13.4% |

每月評分數（2026 年；12 月只到 13 日）：

| 月份 | 01 | 02 | 03 | 04 | 05 | 06 | 07 | 08 | 09 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 評分數 | 2,978 | 2,811 | 3,916 | 4,703 | 6,566 | 8,336 | 10,832 | 13,120 | 12,621 | 13,499 | 13,536 | 5,997 |

評論範例（模板產生）：

| 語氣 | 分數 | 品牌 | 飲品 | 評論 |
|---|---|---|---|---|
| 讚美（9~10 分） | 9 | 麻古茶坊 | 香橙果粒茶 | 超好喝！ |
| 正面（7~8 分） | 7 | 清心福全 | 蘆薈蘋果醋 | 好喝，喝得出是新鮮水果。 |
| 褒貶（5~6 分） | 6 | 清心福全 | 優多綠茶 | 這杯優多綠茶見仁見智，茶味被糖蓋過去。 |
| 負評（1~4 分） | 4 | 鶴茶樓 | 黑鶴烏龍 | 等超久還做錯，有點苦澀，茶味被糖蓋過去 |

### 5.8 user_favorites

- 筆數：每位一般使用者的收藏數 ~ Poisson(λ)，λ ∝ 活躍度^0.8 × 對數常態雜訊 × 註冊時長占比，總和調到目標 40,000，每人上限 150 → 實際 40,186 筆，略多於目標（Poisson 抽樣的隨機誤差）；6,291 位使用者（每人中位數 3、最多 150）。
- 來源：每人約 30% 的收藏取自自己 8 分以上且未刪除的評分（收藏時間＝評分後 0~20 天），其餘用與評分相同的門市／飲品抽樣 → 實際有 11,884 筆收藏對應到同一使用者 8 分以上的評分。
- 時間：上線日之後、晚於使用者註冊與門市建立、早於 CLOSED 門市歇業；時段 25% 落在 11:30–13:30、25% 落在 14:30–17:00、50% 落在 08:00–23:30。
- 長尾：前 10% 的飲品拿到 61.3% 的收藏。

### 5.9 ip_rate_limits

- 300 個 IPv4 位址，只取自保留給文件與測試的位址段（RFC 5737、RFC 2544），不會出現真實使用者 IP：198.18.0.0/15 120 個、192.0.2.0/24 60 個、203.0.113.0/24 60 個、198.51.100.0/24 60 個。
- last_attempt_at 在快照前 30 天內；目標 30% 已封鎖 → 實際 90 個封鎖（failed_attempts 5~74，中位數 6；banned_until＝最後一次嘗試後 15 分鐘、1 小時、24 小時）；未封鎖的 failed_attempts 1~4（1 次 83 個、2 次 57 個、3 次 49 個、4 次 21 個），banned_until 為 NULL。

## 6. 資料驗證（`python src/validate_data.py`）

產生本報告前已自動執行下列檢查，全部通過：

- 第一階段（`data/processed/` 的真實資料，`src/check_processed.py`）：47/47 項通過。
- 第二階段（13 張 CSV）：179/179 項通過：

| 類別 | 項數 | 檢查內容 |
|---|---|---|
| [format] | 13 | 13 個檔案都存在、UTF-8 無 BOM、沒有「臺」、欄位名稱與順序符合 SPEC、每列欄位數正確 |
| [db] | 119 | 逐條套用資料庫匯出的 NOT NULL／CHECK（`docx/message.txt`）與全部外鍵（`docx/FK.txt`，含複合外鍵）、主鍵、欄位型別；並依資料庫的 pg_dump（`docx/supabase_schema.sql`）檢查欄位順序、varchar 長度、NOT NULL 與全部 UNIQUE，以及上述 CHECK／外鍵清單與資料庫完全一致 |
| [rule] | 9 | CLAUDE.md 鐵律：只有 OPEN／CLOSED、year_month = 2026-12、固定 5 分類、bcrypt `$2b$`、店主角色、門市與飲品品牌一致、價格為正整數 |
| [spec] | 38 | SPEC 規格：匯出範圍（與 `data/processed/` 比對）、筆數下限、各項比例與分佈、時間先後、Demo 帳號可登入 |

`validate_data.py` 另外會檢查本報告、README 與三個 SQL 檔是否和目前的 CSV 與資料庫結構一致（[handoff]）。

## 7. 已知限制

- **價格多為推估**：814 項飲品中有 672 項（82.6%）的官網沒有文字價格，default_price 是價格模型的推估值；sell_price 的區域價差（±5 元）也是模擬的。
- **部分品牌菜單不完整**：鶴茶樓 12 項、珍煮丹 17 項、上宇林 19 項、金茶伍 5 項、再睡5分鐘 21 項（官網只有部分飲品是文字，其餘是圖片或由 JavaScript 載入），這些品牌門市的菜單較短。
- **未涵蓋的品牌**：茶湯會（菜單只有圖片）以及可不可熟成紅茶、大苑子、日出茶太、八曜和茶（抓不到門市）不在交接包中；50嵐、CoCo都可、得正等官網無法靜態取得；鮮茶道、Mr. Wish 因 robots.txt 不採用（見第 3.3 節）。
- **行為資料皆為模擬**：users、評分、收藏、瀏覽數、IP 紀錄，以及門市的店主、營業狀態與時間都是依第 5 節的分佈產生，不代表真實消費者行為；評論是模板組合，少數評論提到的甜度（例如「微糖」）可能不是該飲品實際提供的選項。
- **門市資料的時效**：門市清單是 2026-12-13 從官網抓取的快照；9 間門市的行政區為推斷，11 間無法判定行政區的國內門市未收錄。
- **品牌集中**：清心福全有 873 間門市，占 store_products 的 45.8%、評分的 40.5%；做跨品牌比較時請留意。

## 8. 重現方式

```
python src/run_stage1.py --no-crawl   # 第一階段：只讀 data/raw/ 的快取，重建 data/processed/
python src/simulate_data.py           # 第二階段：產生 output/csv/，並自動重建三個 SQL 檔、README 與本報告
python src/validate_data.py           # 驗證：必須 100% PASS
```
