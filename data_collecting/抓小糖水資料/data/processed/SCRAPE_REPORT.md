# 小糖水 — 真實資料採集報告（第一階段：靜態採集）

產生時間：2026-12-13 01:32（UTC+8）

## 1. 總覽

| 資料表（data/processed/） | 筆數 | 來源／說明 |
|---|---|---|
| cities.csv | 22 | 內政部國土測繪中心 NLSC 開放 API `ListCounty`（臺→台） |
| districts.csv | 368 | NLSC 開放 API `ListTown1/{縣市代碼}`（戶政版，新竹市、嘉義市含東/北/香山區、東/西區） |
| brands.csv | 24 | 官網可靜態取得菜單或門市的品牌 |
| categories.csv | 5 | SPEC 固定的 5 類：純茶、奶類、果茶、調飲、其他 |
| products.csv | 997 | estimated_from_M 1；estimated_model 815；official_L 128；official_single_size 53 |
| product_categories.csv | 1287 | 規則式分類，每品項 1~2 類 |
| stores.csv | 3235 | 官網門市列表原始 3262 筆 → 海外 15 筆、無法對齊行政區 11 筆（見 stores_unresolved.csv）、重複合併 1 筆 |

## 2. 各品牌實際取得筆數

| 品牌 | 官網 | 飲品 | 官網文字價格 | 門市 | 備註（爬蟲記錄的限制） |
|---|---|---|---|---|---|
| 清心福全 | www.chingshin.tw | 100 | 0 | 873 |  |
| 迷客夏 | www.milksha.com | 48 | 0 | 336 | skipped non-drink series: 嚼對配料；prices not scraped: only in PDF menus under /upload/price/ (robots.txt: Disallow /upload/) |
| 可不可熟成紅茶 | kebuke.com | 40 | 39 | 0 | stores not scraped: store finder is loaded via POST admin-ajax (no static list) |
| 麻古茶坊 | www.macutea.com.tw | 45 | 0 | 365 |  |
| 一沐日 | www.aniceholiday.com.tw | 53 | 53 | 114 |  |
| 鶴茶樓 | hechaloutea.com.tw | 12 | 0 | 69 | menu: prices only in the JPG menu on /drinks/ -> names from the 2.0 series news posts, no prices |
| 龜記茗品 | www.guiji-group.com | 45 | 0 | 131 | prices not scraped: printed only in the regional menu images (upload_file/productMenu/*.jpg)；skipped non-Taiwan store regions on the official list: 亞洲, 海外 |
| 大苑子 | www.dayungs.com | 82 | 0 | 0 | menu: price lists (item_list-html/, _2, _3, _4) are JPG images -> names only, no prices；stores not scraped: retail-html/<region>/ only embeds https://dayungs-vi |
| 五桐號 | www.wootea.com | 48 | 0 | 87 |  |
| 珍煮丹 | www.truedan.com.tw | 17 | 0 | 65 | prices not scraped: per-store-type price lists on product.php are images only；no stores listed for region 彰化 (https://www.truedan.com.tw/portal_d1_cnt.php?s_con |
| 茶湯會 | tw.tp-tea.com | 0 | 0 | 133 | menu: 北區門市 menu is only a JPG image (2026_11月小DM_價目_北區(N)); no text drink list on tw.tp-tea.com (飲品標示 page has no text table either) -> menu left empty |
| COMEBUY | www.comebuy2002.com.tw | 75 | 0 | 185 |  |
| 烏弄 | unocha.com.tw | 44 | 44 | 107 |  |
| 先喝道 | www.taotaotea.com.tw | 54 | 4 | 76 | menu/drink pages print no prices (series menus are images); 4 drink price(s) taken from official launch pages |
| TEA TOP第一味 | www.teatop.com.tw | 55 | 0 | 184 |  |
| 八曜和茶 | 8yotea.com | 9 | 0 | 0 | menu: full menu only as JPG (menu/ 1204_menu.jpg), no prices in text; series pages 8f01, 8e01 redirect to the homepage; 9 drink names from the pop-up and produc |
| 茶之魔手 | www.teamagichand.com.tw | 51 | 0 | 188 |  |
| 日出茶太 | www.chatime.com.tw | 52 | 0 | 0 | skipped non-drink desserts: 厚雪頂霜淇淋, 太極厚雪頂聖代, 莓好脆脆聖代, 黑糖厚雪頂聖代；stores not scraped: https://www.chatime.com.tw/zh/locations-zh/ returns HTTP 403 (Cloudflare JavaSc |
| 再睡5分鐘 | www.napteazzz.com | 21 | 0 | 21 | only 21 of 39 drinks are in the static HTML (Wix slideshows render 3 slides; the rest load via Wix JS page data) -> remaining drinks not scraped；no prices in te |
| 青山 | peak-tea.com | 42 | 0 | 92 | no prices in text: product cards/detail pages print none; full menu /tea-menu/ is an image |
| 拾汣茶屋 | www.19teahouse.com | 41 | 41 | 49 |  |
| 金茶伍 | www.woocha.com.tw | 5 | 0 | 31 | full menu not in text: /menu/ menus (中北部/南部) and 熱量表 are images; only the homepage TOP5 drink names are printed as text -> no prices |
| 大茗本位製茶堂 | www.damingtea.com.tw | 39 | 0 | 81 |  |
| 上宇林 | www.shangyulin.com.tw | 19 | 0 | 48 | menu: prices not in text (線上菜單 about.php is JPG; product pages show hidden '0' placeholders) -> names only |
| **合計** |  | 997 | 181 | 3235 |  |

## 3. 未採用或無法取得的來源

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

## 4. 價格口徑（products.default_price＝大杯 L）

- `official_L`（128 項）：官網文字標示的大杯 (L) 價（有分區時取北部）
- `official_single_size`（53 項）：官網只標一種容量的價格（單一尺寸品牌／品項）
- `estimated_from_M`（1 項）：官網只標中杯 (M)：M + 該品牌 L−M 價差中位數
- `estimated_model`（815 項）：官網無文字價格：以全部已標價品項擬合的分類價格模型推估

價格模型（擬合自 181 個官網標價）：
- 各價格分組（tea 純茶／milk 奶／fruit 果茶與調味茶／coffee 咖啡可可／herbal 無咖啡因）L 價中位數：{"tea": 40, "milk": 57.5, "fruit": 60, "coffee": 65, "herbal": 50}
- 加價特徵：{"fresh_milk": 15, "foam": 10, "chewy": 5, "seasonal": 10, "premium_fruit": 15}
- 品牌係數（有標價品牌）：{"可不可熟成紅茶": 1.0, "一沐日": 1.0, "烏弄": 1.083, "拾汣茶屋": 0.917}
- 平價品牌係數（假設，見 src/config/price_tiers.json）：{"清心福全": 0.85, "茶之魔手": 0.85, "TEA TOP第一味": 0.85, "鮮茶道": 0.85, "日出茶太": 0.85, "老賴茶棧": 0.85}
- 取 5 的倍數，限制在 25~120；每一筆推估都記錄在 logs/menu_cleaning.log 與 products_detail.csv 的 price_basis。

## 5. 清洗規則

- 縣市與地址一律「臺」→「台」、全形轉半形、去除郵遞區號與空白；舊縣市／鄉鎮名改為現名（台北縣板橋市→新北市板橋區）。
- 門市地址需能對齊 districts.csv 的 (縣市, 行政區)；只有縣市沒有區時，以同城市同路段（含段）至少 2 間其他門市且全在同一區時推斷，否則列入 stores_unresolved.csv。
- 同品牌同地址只保留一筆；同品牌同店名（如多個「站前店」）在店名後加上行政區。
- 品名去除「新品／NEW／限定」等前綴與 (冷)(熱)(L) 等後綴；過濾非飲品（蛋糕、厚片、茶葉禮盒、周邊等）與重複品項（合併分類與價格）。
- 分類：依 SPEC 固定的 5 類（純茶、奶類、果茶、調飲、其他），以品名關鍵字為主、官網原始分類為輔；第一類＝含奶→奶類、否則含水果→果茶、否則茶→純茶；第二類＝奶＋水果→果茶，或具奶蓋／冬瓜／多多／蜂蜜黑糖／冰沙／複合配料等特徵→調飲；四類皆不符才歸「其他」（咖啡、可可、穀物養生茶、純仙草等）。
- 官網標價超出 20~180 視為異常，記錄後改用推估。

## 6. 爬蟲禮儀與請求統計

- 實際對外請求 740 次，涵蓋 83 個網域；HTTP 狀態分佈：{0: 76, 200: 649, 403: 3, 404: 7, 410: 3, 500: 2}（0 = 連線失敗）。
- 每次請求間隔隨機 1.5~2.0 秒；先讀 robots.txt（不允許即跳過）；User-Agent 標明課程用途爬蟲；所有回應（含錯誤）快取於 data/raw/，重跑只讀快取。
- 只解析靜態 HTML 與政府開放資料；不下載圖片、不抓網友評論或個資；會員、登入、AJAX/POST 門市查詢一律不抓。
- 請求明細：logs/crawl_requests.jsonl；清洗明細：logs/menu_cleaning.log、logs/store_cleaning.log。
