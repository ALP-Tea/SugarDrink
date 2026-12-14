"""產生影片講稿 SugarDrink_講稿.docx（1 人主講，新資料版）。
講稿內容在 slides/talk.py，和簡報備註同一份。
用法：../.venv/bin/python build_script.py
"""
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "slides"))
from talk import TALK  # noqa: E402

OUT = HERE / "SugarDrink_講稿.docx"
EA, LATIN, MONO = "Microsoft JhengHei", "Segoe UI", "Consolas"
AMBER = RGBColor(0xB4, 0x53, 0x09)
GRAY = RGBColor(0x6B, 0x72, 0x80)
DARK = RGBColor(0x1F, 0x29, 0x37)
RED = RGBColor(0xB9, 0x1C, 0x1C)
CHARS_PER_MIN = 230


def fonts(run, size=None, bold=None, color=None, mono=False, italic=None):
    run.font.name = MONO if mono else LATIN
    rPr = run._element.get_or_add_rPr()
    rf = rPr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rPr.insert(0, rf)
    for k in ("w:ascii", "w:hAnsi", "w:cs"):
        rf.set(qn(k), MONO if mono else LATIN)
    rf.set(qn("w:eastAsia"), EA)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    return run


def para(container, text="", size=11, bold=False, color=DARK, align=None, after=4, before=0, line=1.25, style=None):
    p = container.add_paragraph(style=style) if style else container.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(after)
    pf.space_before = Pt(before)
    pf.line_spacing = line
    if align is not None:
        p.alignment = align
    if text:
        add_text(p, text, size, bold, color)
    return p


def add_text(p, text, size=11, bold=False, color=DARK):
    """`程式碼` 用等寬字；**粗體** 用強調色。"""
    for part in re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", text):
        if not part:
            continue
        if part.startswith("`"):
            fonts(p.add_run(part[1:-1]), size - 0.5, False, color, mono=True)
        elif part.startswith("**"):
            fonts(p.add_run(part[2:-2]), size, True, AMBER)
        else:
            fonts(p.add_run(part), size, bold, color)


def shade(cell, hex_fill):
    tcPr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def cell_margins(table, top=60, bottom=60, left=90, right=90):
    tblPr = table._element.tblPr
    mar = OxmlElement("w:tblCellMar")
    for k, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{k}")
        el.set(qn("w:w"), str(v))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def make_table(doc, header, widths_cm, header_fill="D97706"):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    cell_margins(t)
    # LibreOffice 只看 tblGrid 的欄寬，所以 grid 與每格都要設；版面固定，不隨內容伸縮
    for j, w in enumerate(widths_cm):
        t.columns[j].width = Cm(w)
    tblPr = t._element.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(sum(widths_cm) / 2.54 * 1440)))
    tblW.set(qn("w:type"), "dxa")
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]
        c.width = Cm(widths_cm[j])
        shade(c, header_fill)
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        fonts(p.add_run(h), 10.5, True, RGBColor(0xFF, 0xFF, 0xFF))
    repeat_header(t.rows[0])
    return t


def add_row(t, widths_cm, zebra=False):
    r = t.add_row()
    for j, c in enumerate(r.cells):
        c.width = Cm(widths_cm[j])
        if zebra:
            shade(c, "FFFBEB")
    return r


def cell_lines(cell, lines, size=10.5, color=DARK, bullet=None, after=3):
    first = True
    for line in lines:
        p = cell.paragraphs[0] if first and not cell.paragraphs[0].text else cell.add_paragraph()
        first = False
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.line_spacing = 1.05
        add_text(p, (bullet + line) if bullet else line, size, False, color)


def page_number_footer(section, label):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fonts(p.add_run(f"{label}　第 "), 9, False, GRAY)
    run = p.add_run()
    for tag, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = txt
        run._r.append(el)
    fonts(run, 9, False, GRAY)
    fonts(p.add_run(" 頁"), 9, False, GRAY)


def mmss(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def chars(t):
    return len(re.sub(r"\s", "", "".join(t["say"])))


# ------------------------------------------------------------------ 文件
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.orientation = WD_ORIENT.PORTRAIT
sec.left_margin = sec.right_margin = Cm(1.8)
sec.top_margin, sec.bottom_margin = Cm(1.6), Cm(1.6)
normal = doc.styles["Normal"]
normal.font.name = LATIN
normal.font.size = Pt(11)
normal.element.get_or_add_rPr()
rf = normal.element.rPr.find(qn("w:rFonts"))
if rf is None:
    rf = OxmlElement("w:rFonts")
    normal.element.rPr.insert(0, rf)
rf.set(qn("w:eastAsia"), EA)
page_number_footer(sec, "小糖水 SugarDrink｜影片講稿")

total_sec = sum(t["sec"] for t in TALK)
total_chars = sum(chars(t) for t in TALK)

para(doc, "資料庫管理（115-1）期末專案", 11, True, AMBER, after=2)
para(doc, "小糖水 SugarDrink　影片講稿", 22, True, DARK, after=6)
para(doc, f"一人主講｜投影片 {len(TALK)} 頁｜預估 {mmss(total_sec)}（規定 10–15 分鐘）｜"
          f"講稿約 {total_chars} 字，以每分鐘 {CHARS_PER_MIN} 字計約 {total_chars / CHARS_PER_MIN:.1f} 分鐘，其餘時間留給 Demo 操作", 10.5,
     color=GRAY, after=10)

para(doc, "使用前請先看", 13, True, AMBER, before=4, after=4)
for line in [
    "這份是**講稿草稿**：請改成自己的說話方式再錄，不要逐字照念。規範提到聲音太像 AI 會扣分，最好看著投影片用自己的話講。",
    "每頁的秒數只是參考；Demo（第 20 頁）最花時間，若超時可縮短第 9、15、16 頁。",
    "簡報每頁的「備註」也有同一份講稿，用 PowerPoint 的簡報者檢視可以邊看邊講。",
    "講到的數字來自 `final_report_and_ppt/db_analysis/results/`（新資料匯入後的本機副本實際執行結果）與 `data_collecting/抓小糖水資料/output/DATA_REPORT.md`。",
    "分店菜單與售價、評分、收藏、瀏覽數是模擬資料：講到這些分析時要說明「數字反映模擬設定，重點在查詢方法與它能支援的決策」。",
]:
    p = para(doc, "", 10.5, after=3)
    p.paragraph_format.left_indent = Cm(0.5)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    add_text(p, "• " + line, 10.5)

para(doc, "逐頁講稿", 13, True, AMBER, before=10, after=4)
W = [2.6, 1.6, 9.0, 4.2]
t = make_table(doc, ["頁碼／標題", "秒數", "口語講稿", "操作提示"], W)
acc = 0
for i, item in enumerate(TALK, 1):
    acc += item["sec"]
    r = add_row(t, W, zebra=(i % 2 == 0))
    if item["sec"] < 100:
        no_split(r)
    c0, c1, c2, c3 = r.cells
    c0.paragraphs[0].paragraph_format.space_after = Pt(2)
    fonts(c0.paragraphs[0].add_run(f"P{i}"), 12, True, AMBER)
    cell_lines(c0, [item["title"]], 10, DARK)
    cell_lines(c1, [f"{item['sec']} 秒", f"累計 {mmss(acc)}"], 10, GRAY, after=1)
    cell_lines(c2, item["say"], 10.5, DARK, after=5)
    cell_lines(c3, item["ops"] or ["—"], 9.5, GRAY, after=3)

# ------------------------------------------------------------------ 附錄 A
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
para(doc, "附錄 A　錄影前檢查清單", 15, True, DARK, after=6)
groups = [
    ("啟動服務（各開一個終端機）", [
        "後端：`cd BackEnd`，啟用虛擬環境後執行 `python -m uvicorn app.main:app --reload --port 8000 --env-file .env`；打開 `http://127.0.0.1:8000/health` 確認正常。",
        "前端：`cd FrontEnd && npm run dev`，預設網址 `http://localhost:5173`。",
        "程式已包含兩項修正：菜單平均分數（後端 `store_repo.py`）與不顯示已下架的飲料（前端 `StoreDetailView.vue` 等）。後端若是在修正前就開著的，請重新啟動；前端的 `npm run dev` 會自動載入新程式。",
        "後端 `.env` 的 `CORS_ORIGINS` 要同時包含 `http://localhost:5173` 與 `http://127.0.0.1:5173`（預設值就有）。",
    ]),
    ("兩個瀏覽器視窗（同一個瀏覽器的兩個分頁也可以）", [
        "視窗 A：`http://127.0.0.1:5173`，登入店主 `demo_owner_1`（密碼 `Owner#2026o1`）→ 上方「店長菜單管理」，會自動選到「#1 清心福全 - 德行東店」。",
        "視窗 B：`http://localhost:5173`，登入 `demo_user_1`（密碼 `Boba#2026u1`）。",
        "127.0.0.1 與 localhost 的登入狀態互相獨立，所以店主和顧客可以同時登入；編輯器內建的瀏覽器開兩個分頁也行。",
        "**不要用 demo_owner_2**：店主後台只拿得到搜尋結果的前 50 間店，他的店（store 874）不在其中，後台會是空的。",
    ]),
    ("錄影前確認資料狀態", [
        "**Demo 會寫入正式資料庫（Supabase）**：改價、下架、評分、收藏都是真的。",
        "店主後台確認德行東店的珍珠奶茶是 $55、上架中。",
        "顧客頁面上德行東店的珍珠奶茶應顯示 6.5 分（2 則）。如果不是，代表之前測試（包括用 demo_user_2 測試）留下了評分，先用下方「錄完還原」的 SQL 清掉。",
        "依匯入資料，demo_user_1 在德行東店（store 1）沒有任何評分，原有的 12 筆收藏也都不在德行東店，所以錄完在畫面上取消收藏不會刪到原本的資料。",
        "首頁的分類篩選會逐店呼叫菜單 API，讓各店瀏覽數 +1；錄影時盡量不要用分類篩選。",
    ]),
    ("錄完還原（不必入鏡）", [
        "店主後台把珍珠奶茶改回 55 元，確認狀態是「上架中」。",
        "收藏：在「我的最愛」按取消收藏即可（收藏是真的刪除）。之前若用 demo_user_2 測試收藏過，可在 SQL Editor 執行 `DELETE FROM user_favorites WHERE user_id = 'demo_user_2' AND store_id = 1;`（他原有的 5 筆收藏都不在德行東店）。",
        "評分：畫面上的刪除只是軟刪除（is_deleted），紀錄仍留在資料表中（修正後的菜單平均已不會計入）。若要完全還原，請在 Supabase SQL Editor 先執行 `SELECT * FROM product_ratings WHERE user_id IN ('demo_user_1','demo_user_2') AND store_id = 1;` 確認只有錄影或先前測試時新增的列（兩人在匯入資料中都沒有德行東店的評分；demo_user_2 只在測試時用過），再執行 `DELETE FROM product_ratings WHERE user_id IN ('demo_user_1','demo_user_2') AND store_id = 1;`。錄影前也可以先執行一次，讓珍珠奶茶回到 6.5 分（2 則）。",
        "開店家頁造成的瀏覽數增加屬於正常使用，不需要還原。",
    ]),
    ("錄影環境", [
        "關閉通知、聊天軟體；瀏覽器縮放 100%～125%，字要清楚。",
        "先試錄 30 秒，確認麥克風音量與螢幕解析度（建議 1080p）。",
        "影片 10–15 分鐘；上傳 YouTube 後把連結填進報告封面。",
    ]),
]
for title, lines in groups:
    para(doc, title, 12, True, AMBER, before=6, after=3)
    for line in lines:
        p = para(doc, "", 10.5, after=3)
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        add_text(p, "☐ " + line, 10.5)

# ------------------------------------------------------------------ 附錄 B
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
para(doc, "附錄 B　現場問答（C2）準備", 15, True, DARK, after=4)
para(doc, "以下是可能被問到的問題與回答重點。請用自己的話回答，數字可以對照 `db_analysis/results/`。", 10.5, color=GRAY, after=8)
QA = [
    ("資料是怎麼抓的？",
     ["門市與飲品：用 Python requests＋BeautifulSoup 解析 19 個品牌官網的靜態網頁；縣市與行政區：內政部國土測繪中心的開放 API（22 縣市、368 區）。",
      "總共送出 740 次請求、涵蓋 83 個網域；原始網頁都先存成快取，重跑只讀快取。",
      "清洗：「臺」統一成「台」；地址對到行政區（剔除海外 15 筆、無法判定 11 筆）；同名門市加註行政區；只保留同時有門市與菜單的品牌。"]),
    ("爬資料有沒有違反網站規定？",
     ["先讀 robots.txt，不允許就不抓（例如萬波島嶼紅茶）；鮮茶道、Mr. Wish 的 robots.txt 明確禁止 AI 代理，雖然一般規則允許，我們仍不採用。",
      "每次請求間隔 1.5–2 秒，User-Agent 標明課程用途；不抓圖片、會員或登入頁面、網友評論與個資，也不繞過 Cloudflare 驗證。"]),
    ("哪些資料是模擬的？怎麼模擬？",
     ["真實：有哪些門市（3,102 間）、各品牌賣哪些飲料（814 項）、縣市、行政區、品牌。模擬：每家分店上架哪些、賣多少錢（176,283 筆），誰評了幾分（98,915 筆）、誰收藏了什麼（40,186 筆），以及帳號 10,198、月瀏覽數、店主歸屬與營業狀態（202 間歇業中只有 2 間是官網標示整修）、IP 限流 300 筆。",
      "用固定亂數種子產生，可以完全重現；熱門程度呈長尾分佈（前 10% 的門市拿到 57.3% 的評分）；評分時間集中在午餐（44.9%）與下午茶（41.3%）時段。",
      "交接包附驗證腳本，226 項自動檢查（真實資料 47 項＋13 張 CSV 179 項）全部通過，例如外鍵、固定 5 個分類、價格為正整數、密碼為 bcrypt。"]),
    ("為什麼價格要推估？怎麼推估？",
     ["多數品牌的菜單是圖片或 PDF，只有一沐日 53、烏弄 44、拾汣茶屋 41、先喝道 4 項有文字標價，共 142 項。",
      "其餘 672 項（82.6%）用官網標價推出「各分類中位價＋加價項目（鮮奶、奶蓋、配料、季節限定、高價水果）」，再乘品牌係數（平價品牌 0.85 是假設），取 5 元倍數、限制在 25–120 元。",
      "所以比價分析只用官網標價的品牌，不拿推估價下結論。"]),
    ("用模擬資料做的分析有什麼意義？",
     ["SQL 查詢、索引與執行計畫都是真的，換成真實評分就能直接使用；模擬資料的價值是讓我們在大資料量下驗證查詢正確、速度夠快。",
      "結果本身（例如 69.7% 的收藏還沒評分）只反映模擬設定，不代表真實市場；真實門市的品牌布點分析與官網標價比價才是真實結果。"]),
    ("為什麼品牌、分類、縣市、行政區直接用名稱當主鍵？",
     ["名稱本身就唯一且很少改，好讀、查詢少一次 JOIN（例如門市列表直接有 brand_name）。",
      "改名時靠 ON UPDATE CASCADE 自動同步；代價是改名要更新多張表、索引鍵比整數大。",
      "飲品和門市的名稱可能重複或更改，所以用自動編號，再加 UNIQUE 防止重複建立。"]),
    ("評分為什麼連到 store_products，而不是 products？",
     ["同一杯飲料在不同門市，價格與口味都可能不同，評價對象是「某門市的某杯飲料」。",
      "複合外鍵 (store_id, product_id) → store_products，保證只能評這家店真的有賣的飲料（實測：在迷客夏台北松山店評清心福全的珍珠奶茶，被錯誤 23503 擋下）。"]),
    ("每張表都符合 4NF 嗎？有沒有刻意不正規化的地方？",
     ["每個非平凡函數相依的左邊都是超鍵（包含某個候選鍵），所以是 BCNF。",
      "4NF 要求每個非平凡多值相依的左邊也是超鍵（不能說「沒有多值相依」：有主鍵、又有兩個以上其他欄位的表一定有，例如 product_id →→ product_name）。主鍵只有一個欄位的 7 張表，符合 BCNF 就一定符合 4NF（Date & Fagin, 1992）；districts、product_categories 只有兩個欄位，多值相依都是平凡的；其餘 4 張表（store_products、store_monthly_views、user_favorites、product_ratings）每一列都是關於整個複合主鍵的一件事，沒有彼此獨立的多值資料。",
      "沒有刻意違反正規化的表：default_price（品牌定價）與 sell_price（門市售價）是兩個不同的事實，不是重複資料。",
      "store_monthly_views 只存每月計數、不存每次瀏覽：可以一行原子累加，代價是不能查任意時間區間。",
      "「分店只賣同品牌飲料」沒有在資料庫層限制：若在 store_products 加 brand_name 再配複合外鍵，這個欄位只由 store_id 決定，會違反 2NF，所以選擇維持 4NF、交給後端檢查。"]),
    ("Top 5 為什麼要用 tanh 和貝氏平均？",
     ["tanh 把極端分數往中間壓：10 分 → 9.17、1 分 → 1.83，降低單一極端評分的影響。",
      "貝氏平均讓評分少的飲料被拉向全體平均 C（目前 7.736），並要求至少 6 則才列入。",
      "1 個 10 分的新飲料只得 7.975 分且未達門檻；要 10 個 10 分（8.693）才會超過目前第 1 名（8.684）。"]),
    ("為什麼有些索引沒有讓查詢變快？",
     ["搜尋與評論歷史本來就由主鍵索引服務（例如評分表的主鍵以 user_id 開頭），拿掉自訂索引幾乎沒差。",
      "分類＋品名搜尋有索引時 1.07 ms、拿掉後 0.48 ms：表還不大，主鍵就夠用；資料庫依成本估計選了用分類索引的計畫，實際反而較慢，差距不到 1 毫秒。",
      "量測方法：每個查詢暖機 1 次後跑 5 次取中位數；拿掉索引是在交易內 DROP INDEX，量完 ROLLBACK。"]),
    ("資料量再變大，哪些地方會先撐不住？",
     ["要掃大量評分的查詢：熱門飲品 Top 5、菜單平均分數。有索引時 6.2、1.8 ms，拿掉索引變 15.5、4.2 ms（菜單量的是修正前的寫法；修正後有索引只要 0.58 ms），而且會隨評分筆數成長。",
      "前端的寫法：首頁分類篩選逐店呼叫菜單 API、店家頁逐杯查評論（新長春店 91 杯就發 91 次請求），請求數會先爆掉。",
      "搜尋只回傳 50 間、沒有分頁，店主後台與評論歷史也依賴這 50 間，需要改成分頁與專用 API。"]),
    ("店主下架的飲料，顧客還看得到嗎？",
     ["看不到：分店頁、本店推薦與首頁分類篩選只看上架中的飲料；搜尋的 SQL 本來就有 sp.is_available = TRUE。",
      "菜單 API 仍回傳全部品項與 is_available，因為店主後台用同一支 API 管理上下架，所以過濾放在顧客的頁面。",
      "已收藏的人會在「我的最愛」看到「已下架」；評論保留在評論抽屜。下架只是標記、不刪資料，所以可以再上架。",
      "後端目前沒有擋「對已下架飲料評分或收藏」的請求（畫面上已沒有入口），之後可以在 API 再加檢查。"]),
    ("increment_store_view 為什麼 50 個同時呼叫不會少算？",
     ["INSERT … ON CONFLICT DO UPDATE 會鎖住衝突的那一列；其他交易要等前一個 commit。",
      "READ COMMITTED 下，等待者拿到鎖後會讀這一列的最新版本再加 1，所以不會遺失更新。",
      "實測 158 → 208，剛好 +50；對照組先 SELECT 再 UPDATE，只 +1（遺失 49 次）。"]),
    ("登入失敗計數有什麼問題？怎麼修？",
     ["現行是先讀出次數、驗證密碼後再寫回「讀到的值 + 1」，同時送出的請求會互相覆蓋：20 次錯誤只記 1 次，帳號沒被鎖。",
      "修法：驗證密碼前先用一句 UPDATE … SET failed_login_attempts = failed_login_attempts + 1 … WHERE 未鎖定 RETURNING 預扣一次嘗試；實測剛好 5 個請求拿到計數。",
      "登入失敗時後端會先 commit 計數再回 401，否則例外觸發的 rollback 會把計數撤銷。"]),
    ("為什麼行為紀錄用 MongoDB？",
     ["點擊和搜尋事件的欄位不同、只新增不修改、不需要 JOIN，適合文件資料庫。",
      "TTL 索引讓紀錄 90 天後自動刪除；(event_type, created_at) 複合索引支援依類型與時間範圍查詢。",
      "目前備份只有 7 筆測試期間的點擊，新資料包沒有行為紀錄，所以只展示結構與查詢方法。"]),
    ("交易的隔離等級是什麼？為什麼不用 SERIALIZABLE？",
     ["每個 HTTP 請求一條連線、一個交易，使用 PostgreSQL 預設的 READ COMMITTED。",
      "會被同時修改的計數都可以寫成單句原子操作（upsert、UPDATE … + 1），不需要 SERIALIZABLE；SERIALIZABLE 還要處理序列化失敗後的重試。"]),
    ("為什麼連 Supabase 要關掉 prepared statement？",
     ["後端走 Transaction Pooler（port 6543）：連線在交易結束後就還給 pooler，下一個交易可能拿到別的伺服器連線，伺服器端的 prepared statement 不會跟著走。",
      "所以 psycopg 設 prepare_threshold=None。"]),
    ("刪除使用者或門市會發生什麼事？",
     ["users、stores 相關外鍵是 ON DELETE CASCADE：刪使用者會連帶刪掉他的評分、收藏與名下門市（含菜單、月瀏覽）。",
      "還有門市的品牌與行政區、還有飲品的分類是 RESTRICT，不能刪（刪品牌會連帶刪掉它的飲品）。目前系統沒有刪除功能；未來可改成軟刪除，保留歷史評論。"]),
    ("RLS 開了卻沒有 policy，是什麼意思？",
     ["Supabase 會自動提供 REST API；RLS 全開且沒有 policy，代表 anon／authenticated 這類角色讀不到任何資料。",
      "應用的權限檢查在後端：services 層確認店主只能改 owner_id 等於自己的門市。"]),
]
W2 = [5.2, 12.2]
t2 = make_table(doc, ["可能的問題", "回答重點"], W2)
for k, (q, ans) in enumerate(QA, 1):
    r = add_row(t2, W2, zebra=(k % 2 == 0))
    no_split(r)
    fonts(r.cells[0].paragraphs[0].add_run(f"Q{k}. "), 10.5, True, AMBER)
    fonts(r.cells[0].paragraphs[0].add_run(q), 10.5, True, DARK)
    cell_lines(r.cells[1], ans, 10, DARK, bullet="• ", after=3)

doc.core_properties.title = "小糖水 SugarDrink 影片講稿"
doc.core_properties.author = "第 14 組"
doc.save(OUT)
print("wrote", OUT.name, f"total {mmss(total_sec)}, {total_chars} chars")
