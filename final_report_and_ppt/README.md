# 期末報告、簡報與講稿（小糖水 SugarDrink）

這個資料夾放資料庫管理（115-1）期末專案 C1 要繳的文件，以及產生這些文件的腳本。內容以 `data_collecting/抓小糖水資料/` 的資料交接包（19 個品牌、3,102 間門市、814 項飲料，全庫 334,370 筆）為準。`data_collecting/` 與資料庫備份都沒有改動；系統程式碼修正了兩個問題（見下方）：菜單平均分數改為只計算未刪除的評分（`BackEnd/app/repositories/store_repo.py` 的 `get_store_menu`），以及顧客畫面不再列出已下架的飲料（`FrontEnd/src/views/` 的 `StoreDetailView.vue`、`FavoritesView.vue`、`HomeView.vue`）。

| 產出物 | 檔案 |
| --- | --- |
| 書面報告（18 頁，上限 20 頁） | `report/SugarDrink_FinalReport.pdf`、`.tex`、`figures/`、`figures_src/` |
| 報告簡報（23 頁，16:9，每頁備註有講稿） | `slides/SugarDrink_Presentation.pptx`、`.pdf` |
| 影片講稿（1 人主講，約 13 分 45 秒，含錄影清單與問答） | `script/SugarDrink_講稿.docx` |
| 附件 | `submission_extras/專案摘要_100字.txt`、`submission_extras/執行截圖_店家菜單.png` |
| 規範整理 | `00_規範整理與檢核表.md` |

## 繳交前要自己完成的事

組別（第 14 組）、組員、分工與心得都已經填進報告、簡報和講稿，只剩影片：

1. 影片上傳 YouTube 後，把連結填進 `report/SugarDrink_FinalReport.tex` 第 9 行的 `\youtubeurl`（整段 `\fillin{…}` 換成網址），再執行 `cd report && ./build_report.sh`。
2. 程式修正：把 `BackEnd/app/repositories/store_repo.py`（菜單平均分數）與 `FrontEnd/src/views/StoreDetailView.vue`、`FavoritesView.vue`、`HomeView.vue`（不顯示已下架的飲料）連同組員其他尚未提交的修改一起確認後 commit、push；若有部署版網站，前後端都要重新部署。錄影前請重新啟動後端。
3. 資料庫備份：repo 裡的 `supabase_backup.sql`、`mongo_backup.json` 還是舊的 3 家店資料。若要讓 GitHub 上的備份對應現在的資料庫，請另外匯出新的備份，或在 README 指向 `data_collecting/` 的交接包（這部分我們沒有動）。

## 錄影前請先看

講稿 docx 的附錄 A 有完整檢查清單，最重要的幾點：

- Demo 只用兩個帳號：店主 `demo_owner_1`（清心福全德行東店，store 1，開 `http://127.0.0.1:5173`）與顧客 `demo_user_1`（開 `http://localhost:5173`）。兩個網址的登入狀態互相獨立，同一個瀏覽器開兩個分頁即可。**不要用 `demo_owner_2`**：店主後台只從搜尋結果的前 50 間店找自己的店，他的店（store 874）不在其中，後台會是空的。
- Demo 的改價、下架、評分與收藏都會**寫進正式資料庫（Supabase）**。錄影前，德行東店的珍珠奶茶應是 $55、上架中、6.5 分（2 則）；之前測試（含 `demo_user_2`）留下的評分先用附錄 A 的 SQL 刪掉。錄完再改回 55 元、確認上架，並用同一段 SQL 刪除測試評分；收藏在畫面上取消即可。
- 首頁用「飲品分類」篩選時，前端會逐店呼叫菜單 API，每篩選一次各店的月瀏覽數就 +1，錄影時盡量不要用分類篩選。

## 用新資料檢查時發現的問題（已寫進報告 §5 與 §4.3、§4.4；菜單平均分數與下架飲料的顯示已修正，其餘沒有改程式）

- **「前 50 筆」的限制**
  - 搜尋一次最多回傳 50 間而且沒有分頁；13 個縣市的門市超過 50 間（台中市 478 間）。
  - 店主後台用「不加條件的搜尋」找自己的店：2,048 位店主只有 39 位（1.9%）看得到自己的店。
  - 評論歷史用同一份搜尋結果對照店名：`demo_user_1` 的 30 則評論中有 17 則只顯示「分店 #編號」。
  - 每杯飲料的評論最多 50 則：新長春店（store 22）的 1,318 則有效評論，抽屜只看得到 1,075 則。
- **資料正確性**
  - **（已修正）** 菜單平均分數原本沒有排除已刪除的評分，修正前 6.4% 的「分店×飲料」受影響（例如益生菌纖維綠茶顯示 7.4 分／8 人，正確是 7.9 分／7 人）。已改寫 `BackEnd/app/repositories/store_repo.py` 的 `get_store_menu`：先只彙總未刪除的評分，再和菜單合併（報告 §4.1 U2、§4.3 案例一）。修正前後的逐項比對在 `db_analysis/results/02b_menu_fix_check.txt`；店家菜單截圖已用修正後的後端重拍。
  - **（已修正）** 店主下架的飲料仍出現在顧客的分店頁與本店推薦裡（全庫 176,283 筆分店菜單中有 23,612 筆是下架狀態；新長春店 91 項中有 7 項）。現在分店頁與首頁分類篩選只看上架中的飲料，「我的最愛」標示「已下架」，評論抽屜保留舊評論並在飲品選單標示「已下架」（報告 §4.1 U2、O2 與 §5）。菜單 API 仍回傳全部品項，因為店主後台用同一支 API 管理上下架；後端也還沒有擋對已下架飲料的評分與收藏請求。店家菜單、評論抽屜與我的最愛的截圖已重拍。
  - 登入失敗次數與 IP 失敗次數是「讀出來、加 1、寫回去」：20 次錯誤密碼同時送出只記到 1 次，帳號不會被鎖。報告 §4.4 有修正版 SQL（實測恰好 5 次）。
  - 同一人同時切換收藏會因主鍵衝突回 500（資料本身正確）。
  - 系統沒有禁止店主替自家分店評分（目前資料裡沒有這種評分）。
- **前端呼叫 API 的方式**：分類篩選灌高瀏覽數；店家頁的評論逐杯呼叫（一家清心福全約 100 次請求）。
- **資料庫設計**：`idx_products_brand` 與 UNIQUE（品牌, 品名）的前半段重複；兩個字的關鍵字（例如「珍珠」）用不到 trigram 索引；「分店只能賣同品牌商品」只在後端保證；users 的外鍵是 CASCADE，直接刪帳號會連帶刪除評分、收藏與名下分店。

## 如何重新產生

需要的工具都已裝在 Windows 端：MiKTeX（xelatex）、LibreOffice、PostgreSQL 17，字型為新細明體、微軟正黑體與 Consolas。Python 套件裝在 `.venv/`，含 python-pptx、python-docx、PyMuPDF、matplotlib、pymongo、playwright。

```bash
# 1. 在本機臨時 PostgreSQL 重建新資料（複製 data_collecting 的交接包後匯入，不連 Supabase）
cd db_analysis && ./run_local_pg.sh init          # 建立並啟動臨時 cluster（同時把舊備份還原到 sugardrink）
DB=sugardrink_big ./run_local_pg.sh load_handoff   # 約 10 秒，最後印出交接包的 23 項匯入檢查
# 2. 重跑查詢（結果寫到 db_analysis/results/）
DB=sugardrink_big ./run_local_pg.sh run 02_user_functions.sql   # 其他 00–08 同樣用法
./06_concurrency.sh                                              # 併行測試，會複製出暫時的資料庫，測完刪除
# 3. 圖：TikZ 的 ER、schema、架構圖、資料流程圖 → report/figures/*.pdf、*.png
report/figures_src/build_figures.sh                  # 不給圖名時編 ER、schema、架構圖
report/figures_src/build_figures.sh data_pipeline
.venv/bin/python report/figures_src/make_charts.py   # 統計圖，數字取自 db_analysis/results/
# 4. 報告、簡報、講稿
report/build_report.sh
.venv/bin/python slides/build_slides.py && ./office_to_pdf.sh slides/SugarDrink_Presentation.pptx
.venv/bin/python script/build_script.py              # 講稿文字在 slides/talk.py，和簡報備註同一份
```

`report/figures_src/take_screenshots.py` 是截圖腳本：用本機已啟動的前端（127.0.0.1:5173）與後端（連正式資料庫），截首頁、店家頁、評論抽屜，並用 `demo_user_1`、`demo_owner_1` 登入截我的最愛、評論歷史與店主後台。只用網址進入頁面，不按會寫入資料的按鈕；副作用是瀏覽店家頁會讓月瀏覽數 +1～2，Demo 帳號登入成功會讓失敗次數歸零。加上 `--only=menu,reviews,favorites` 這類參數可以只重拍指定畫面（可用 home、menu、reviews、login、favorites、history、owner）。修正程式後重拍過兩次，新長春店的月瀏覽數共 +2，`demo_user_1` 登入一次。

## 報告數字的出處：`db_analysis/`

報告與簡報裡的筆數、查詢結果、執行時間與併行測試，都能在 `db_analysis/results/` 找到原始輸出。所有 SQL 查詢都在**本機副本**上執行，沒有連到 Supabase：

- `run_local_pg.sh`：在 Windows 的 PostgreSQL 17 另外開一個臨時 cluster（port 55432，資料放在 `C:\Users\user\AppData\Local\Temp\sugardrink_pg`）。子指令：`init`（建立 cluster 並還原舊備份）、`start`、`load_handoff`（匯入交接包，資料庫名稱用環境變數 `DB` 指定）、`run X.sql`、`psql "SQL"`、`stop`、`destroy`（刪除臨時 cluster）。報告用的是 `DB=sugardrink_big`。
- `00`–`08`：依序是環境與筆數、資料字典、常用功能（U1–U7、O1–O2）、分析（A1–A6）、有無索引的執行時間實測（`04_perf_compare.csv`）、MongoDB 分析（N1、N2）、併行測試（T1–T5）、交易細節，以及「已知限制」的統計。`02` 與 `04` 量的是修正前的菜單查詢。
- `02b_menu_fix_check.sql`：菜單查詢修正前後的逐項比對。新長春店 91 杯中 24 杯的分數或人數不同，其他欄位完全相同，新值等於「只算未刪除評分」的對照值；全庫修正前有 2,628／41,036 個「分店×飲料」不正確。
- 寫入類的測試都包在 `BEGIN … ROLLBACK` 裡；「無索引」的量測是在交易中暫時刪除 10 個自訂索引，量完 ROLLBACK；併行測試則在複製出來的資料庫上執行，測完就刪除。
- MongoDB 的資料沒有變（7 筆開發期間的點擊紀錄），`05_mongo_analysis.txt` 沿用先前在本機臨時 mongod 上的結果。
- `results_舊資料_3家店/`：舊資料（3 家店、159 項飲料）時期的結果與舊版腳本，只留作對照。

編譯時用到的 Windows 暫存資料夾是 `sugardrink_build`、`sugardrink_office` 與 `sugardrink_pg`，都在 `C:\Users\user\AppData\Local\Temp\` 底下，不需要時可以直接刪除。
