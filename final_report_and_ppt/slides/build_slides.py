"""產生 SugarDrink_Presentation.pptx（16:9，新資料版）。講稿寫在每頁備註（內容在 talk.py）。
用法：../.venv/bin/python build_slides.py
數字來源：db_analysis/results/（data_collecting 交接包匯入後的本機副本）、
data_collecting/抓小糖水資料/output/DATA_REPORT.md；圖：report/figures/。
"""
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from talk import TALK

HERE = Path(__file__).resolve().parent
FIG = HERE.parent / "report" / "figures"
SHOT = FIG / "screenshots"
OUT = HERE / "SugarDrink_Presentation.pptx"

AMBER = RGBColor(0xD9, 0x77, 0x06)
ORANGE = RGBColor(0xEA, 0x58, 0x0C)
BROWN = RGBColor(0x92, 0x40, 0x0E)
DARK = RGBColor(0x1F, 0x29, 0x37)
GRAY = RGBColor(0x6B, 0x72, 0x80)
LINE = RGBColor(0xE5, 0xE7, 0xEB)
CREAM = RGBColor(0xFF, 0xFB, 0xEB)
AMBERBG = RGBColor(0xFE, 0xF3, 0xC7)
CODEBG = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xDC, 0x26, 0x26)
GREEN = RGBColor(0x04, 0x78, 0x57)
BLUE = RGBColor(0x25, 0x7D, 0xE0)
EA, LATIN, MONO = "Microsoft JhengHei", "Segoe UI", "Consolas"
SQL_KW = set("""SELECT FROM WHERE AND OR NOT INSERT INTO VALUES ON CONFLICT DO UPDATE SET CASE WHEN THEN ELSE END
RETURNING EXISTS JOIN LEFT AS WITH GROUP BY HAVING ORDER LIMIT OFFSET NULL TRUE FALSE IS COALESCE ROUND AVG COUNT
TANH INTERVAL NOW DESC ASC CROSS LATERAL NOTHING ILIKE IN DISTINCT FILTER DELETE BEGIN COMMIT ROLLBACK""".split())

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
TOTAL = len(TALK)


# ---------------------------------------------------------------- 文字工具
def style_run(run, size=16, bold=False, color=DARK, mono=False, italic=False):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.color.rgb = color
    f.name = MONO if mono else LATIN
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {})
            rPr.append(el)
        el.set("typeface", MONO if (mono and tag == "a:cs") else EA)


CJK = "\u2e80-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef"


def despace(text):
    """移除中文與英數之間的手動空白：LibreOffice 轉 PDF 時會自動加中英間距，保留的話會變成兩倍寬。"""
    t = text.replace("**", "\x00")
    t = re.sub(rf"([{CJK}]\x00?) (\x00?[A-Za-z0-9])", r"\1\2", t)
    t = re.sub(rf"([A-Za-z0-9%)]\x00?) (\x00?[{CJK}])", r"\1\2", t)
    return t.replace("\x00", "**")


def add_runs(p, text, size, color=DARK, bold=False, mono=False, hl=BROWN):
    """**粗體** 會變成強調色粗體。"""
    if not mono:
        text = despace(text)
    parts = re.split(r"(\*\*.+?\*\*)", text)
    for part in parts:
        if not part:
            continue
        r = p.add_run()
        if part.startswith("**") and part.endswith("**"):
            r.text = part[2:-2]
            style_run(r, size, True, hl, mono)
        else:
            r.text = part
            style_run(r, size, bold, color, mono)


def set_bullet(p, level=0, char="•", color="D97706"):
    pPr = p._p.get_or_add_pPr()
    marL = Inches(0.27 + 0.32 * level)
    pPr.set("marL", str(int(marL)))
    pPr.set("indent", str(int(-Inches(0.22))))
    clr = pPr.makeelement(qn("a:buClr"), {})
    clr.append(clr.makeelement(qn("a:srgbClr"), {"val": color}))
    pPr.append(clr)
    pPr.append(pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    pPr.append(pPr.makeelement(qn("a:buChar"), {"char": char}))


def textbox(slide, x, y, w, h, items, size=16, color=DARK, bullets=False, gap=6, align=PP_ALIGN.LEFT,
            anchor=MSO_ANCHOR.TOP, bold=False, line=1.08, mono=False):
    """items：字串或 (字串, level)；level=-1 表示不加項目符號。"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    if isinstance(items, str):
        items = [items]
    for i, it in enumerate(items):
        text, level = (it, 0) if isinstance(it, str) else it
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line
        p.space_after = Pt(gap)
        sz = size if level <= 0 else size - 2
        add_runs(p, text, sz, color if level <= 0 else GRAY if level > 1 else color, bold, mono)
        if bullets and level >= 0:
            set_bullet(p, level, "•" if level == 0 else "–", "D97706" if level == 0 else "9CA3AF")
    return tb


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None, lw=1.0):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    return s


def card(slide, x, y, w, h, title, body, accent=AMBER, size=14, title_size=16, fill=WHITE, bullets=True):
    rect(slide, x, y, w, h, fill, LINE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.06)
    rect(slide, x, y + 0.12, 0.07, h - 0.24, accent)
    textbox(slide, x + 0.2, y + 0.1, w - 0.3, 0.45, title, title_size, accent, bold=True, gap=0)
    textbox(slide, x + 0.2, y + 0.55, w - 0.32, h - 0.62, body, size, DARK, bullets=bullets, gap=4)


def picture(slide, path, x, y, w=None, h=None, border=False):
    iw, ih = Image.open(path).size
    if w and h:
        if iw / ih > w / h:
            h = w * ih / iw
        else:
            w = h * iw / ih
    elif w:
        h = w * ih / iw
    else:
        w = h * iw / ih
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(1)
    return pic, w, h


def code(slide, x, y, w, h, text, size=11.5, title=None):
    rect(slide, x, y, w, h, CODEBG, RGBColor(0xCB, 0xD5, 0xE1), MSO_SHAPE.ROUNDED_RECTANGLE, 0.04)
    top = y + 0.08
    if title:
        textbox(slide, x + 0.15, y + 0.06, w - 0.3, 0.3, title, 11, GRAY, bold=True, gap=0)
        top = y + 0.36
    tb = slide.shapes.add_textbox(Inches(x + 0.15), Inches(top), Inches(w - 0.3), Inches(h - (top - y) - 0.06))
    tf = tb.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, line in enumerate(text.strip("\n").split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 1.0
        p.space_after = Pt(0)
        if "--" in line:
            line, comment = line.split("--", 1)
            comment = "--" + comment
        else:
            comment = ""
        for tok in re.split(r"('[^']*'|\w+|\s+|[^\w\s])", line):
            if not tok:
                continue
            r = p.add_run()
            r.text = tok
            if tok.startswith("'"):
                style_run(r, size, False, GREEN, True)
            elif tok.upper() in SQL_KW and tok.isupper():
                style_run(r, size, True, RGBColor(0x1D, 0x4E, 0xD8), True)
            else:
                style_run(r, size, False, DARK, True)
        if comment:
            r = p.add_run()
            r.text = comment
            style_run(r, size, False, GRAY, True, italic=True)
    return tb


def table(slide, x, y, w, rows, widths, size=12, row_h=0.36, header_fill=AMBER, first_bold=False, zebra=True):
    nr, nc = len(rows), len(rows[0])
    shp = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    tbl = shp.table
    tot = sum(widths)
    for j, cw in enumerate(widths):
        tbl.columns[j].width = Emu(int(Inches(w) * cw / tot))
    for i, row in enumerate(rows):
        tbl.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.07)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            if i == 0:
                add_runs(p, str(val), size, WHITE, True)
                c.fill.solid()
                c.fill.fore_color.rgb = header_fill
            else:
                add_runs(p, str(val), size, DARK, first_bold and j == 0)
                c.fill.solid()
                c.fill.fore_color.rgb = CREAM if (zebra and i % 2 == 0) else WHITE
    return shp


# ---------------------------------------------------------------- 版面
def new_slide(idx, title, kicker=None):
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, 13.333, 0.1, AMBER)
    if kicker:
        textbox(s, 0.6, 0.26, 8, 0.3, kicker, 12, ORANGE, bold=True, gap=0)
    textbox(s, 0.6, 0.5 if kicker else 0.38, 12.1, 0.7, title, 28, DARK, bold=True, gap=0)
    rect(s, 0.6, 7.0, 12.13, 0.01, LINE)
    textbox(s, 0.6, 7.05, 8, 0.3, "小糖水 SugarDrink｜資料庫管理（115-1）期末專案", 10, GRAY, gap=0)
    textbox(s, 11.3, 7.05, 1.43, 0.3, f"{idx} / {TOTAL}", 10, GRAY, align=PP_ALIGN.RIGHT, gap=0)
    notes = TALK[idx - 1]
    tf = s.notes_slide.notes_text_frame
    tf.text = f"【約 {notes['sec']} 秒】\n" + "\n".join(notes["say"])
    if notes["ops"]:
        tf.text += "\n\n【操作】\n" + "\n".join(notes["ops"])
    return s


def notes_only(s, idx):
    t = TALK[idx - 1]
    tf = s.notes_slide.notes_text_frame
    tf.text = f"【約 {t['sec']} 秒】\n" + "\n".join(t["say"])
    if t["ops"]:
        tf.text += "\n\n【操作】\n" + "\n".join(t["ops"])


def stat(slide, x, y, w, h, label, value, desc, color):
    rect(slide, x, y, w, h, WHITE, LINE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.08)
    rect(slide, x, y + 0.1, 0.08, h - 0.2, color)
    textbox(slide, x + 0.22, y + 0.06, w - 0.3, 0.32, label, 13, color, bold=True, gap=0)
    textbox(slide, x + 0.22, y + 0.34, w - 0.3, 0.5, value, 24, DARK, bold=True, gap=0)
    textbox(slide, x + 0.22, y + 0.8, w - 0.3, h - 0.84, desc, 11.5, GRAY, gap=0)


def note(slide, x, y, w, h, text, size=12.5, color=GRAY, fill=AMBERBG):
    rect(slide, x, y, w, h, fill, None, MSO_SHAPE.ROUNDED_RECTANGLE, 0.12)
    textbox(slide, x + 0.15, y, w - 0.3, h, text, size, color, gap=0, anchor=MSO_ANCHOR.MIDDLE)


def slide_title():
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, 13.333, 7.5, CREAM)
    rect(s, 0, 0, 0.28, 7.5, AMBER)
    textbox(s, 0.9, 0.95, 6.2, 0.4, "資料庫管理（115-1）期末專案", 16, ORANGE, bold=True, gap=0)
    textbox(s, 0.9, 1.4, 6.0, 1.05, "小糖水", 60, AMBER, bold=True, gap=0)
    textbox(s, 0.9, 2.4, 6.0, 0.85, "SugarDrink", 44, DARK, bold=True, gap=0)
    textbox(s, 0.9, 3.3, 6.0, 0.5, "手搖飲店探索、菜單比價與評分收藏平台", 20, GRAY, gap=0)
    rect(s, 0.9, 3.95, 1.2, 0.05, ORANGE)
    textbox(s, 0.9, 4.2, 6.0, 1.1, ["第 14 組", "組員：吳承澔、陳言嘉、江少甫"], 18, DARK, gap=8)
    textbox(s, 0.9, 5.5, 6.0, 0.9, ["GitHub：github.com/ALP-Tea/SugarDrink",
                                     "Vue 3 · FastAPI · PostgreSQL（Supabase）· MongoDB Atlas"], 13, GRAY, gap=4)
    picture(s, SHOT / "store22_menu.png", 7.15, 1.25, w=5.75, border=True)
    textbox(s, 7.15, 4.95, 5.75, 0.6, ["店家頁：本店推薦、菜單與平均分數（實際系統畫面）",
                                        "資料：19 個品牌、3,102 間門市、814 項飲品"], 11, GRAY, gap=2, align=PP_ALIGN.CENTER)
    notes_only(s, 1)


def s_problem(i):
    s = new_slide(i, "我們想解決什麼問題？", "動機")
    card(s, 0.6, 1.45, 5.85, 4.1, "買手搖飲時常遇到的問題",
         ["「附近哪家有賣**珍珠奶茶**？」", "「同樣是奶茶，各品牌**差多少錢**？」", "「哪一杯**評價比較好**？」",
          "資訊分散在各品牌官網與社群", "很多菜單**只有一張圖片**"], accent=ORANGE, size=17, title_size=19)
    card(s, 6.85, 1.45, 5.88, 4.1, "小糖水的做法",
         ["品牌、門市、菜單、評分放進**同一個資料庫**", "從 **19 個品牌官網**整理出 **3,102 間門市、814 項飲品**",
          "顧客：依地區、分類、關鍵字**搜尋與比價**，評分、收藏", "店主：自己維護門市菜單（**上架、改價、下架**）"],
         size=17, title_size=19)
    textbox(s, 0.6, 5.85, 12.1, 0.8, "目標使用者：買飲料的顧客、維護菜單的店主、需要做決策的資料分析師", 16, GRAY,
            align=PP_ALIGN.CENTER)


def s_roles(i):
    s = new_slide(i, "誰會用？能做什麼？", "動機")
    rows = [["角色", "要登入嗎", "可以做的事"],
            ["訪客", "不需要", "依縣市、行政區、分類、關鍵字找店；看菜單、評論與本月熱門 Top 5"],
            ["顧客", "帳號＋密碼", "替飲料打 1–10 分並留言；修改或刪除自己的評分；收藏飲料；查看評論歷史"],
            ["店主", "帳號＋密碼", "只能管理**自己名下門市**的菜單：上架新品、改價、上下架"],
            ["資料分析師", "直接連資料庫", "用唯讀 SQL 分析品牌布點、價格、排行與評分行為；用 MongoDB 分析點擊紀錄"]]
    table(s, 0.6, 1.5, 12.13, rows, [2.0, 1.8, 8.3], size=16, row_h=0.8, first_bold=True)
    textbox(s, 0.6, 5.75, 12.1, 0.9,
            ["同一個網站依登入身分顯示不同功能；店主的每個操作，後端都會再確認那間門市真的屬於他。",
             "密碼只存 bcrypt 雜湊（無法還原的亂碼）；同一帳號或同一 IP 連續輸錯 5 次會被鎖 15 分鐘。"],
            14, GRAY, bullets=True, gap=3)


def s_arch(i):
    s = new_slide(i, "系統怎麼組成？", "系統設計")
    picture(s, FIG / "architecture.png", 0.6, 1.3, h=5.55)
    textbox(s, 8.35, 1.45, 4.38, 5.3,
            ["**網頁（Vue 3）**：依登入身分顯示功能", "**後端（FastAPI）**：接收請求 → 檢查權限與商業規則 → 執行 SQL",
             "**PostgreSQL（Supabase）**：店家、菜單、評分這些彼此有關聯的資料",
             "**MongoDB**：點擊、搜尋紀錄", "**一個請求＝一個交易**：成功就全部存檔（COMMIT），出錯就全部取消（ROLLBACK）"],
            15, DARK, bullets=True, gap=12)


def s_source(i):
    s = new_slide(i, "資料從哪裡來？", "資料")
    picture(s, FIG / "data_pipeline.png", 0.6, 1.2, w=12.13)
    textbox(s, 0.6, 4.62, 12.1, 0.35, "抓不到或沒有採用的品牌（守規矩的代價：寧可少，也不硬抓）", 14, AMBER, bold=True, gap=0)
    rows = [["原因", "品牌"],
            ["菜單或門市只有圖片，沒有文字", "茶湯會（菜單）、八曜和茶（門市）"],
            ["資料由 JavaScript／AJAX 載入，或被 Cloudflare 擋下", "大苑子、可不可熟成紅茶、日出茶太"],
            ["官網連不上或網域已失效", "50嵐（連線逾時）、得正（網域不存在）"],
            ["robots.txt 不允許我們的爬蟲", "萬波島嶼紅茶、鮮茶道、Mr. Wish"],
            ["官網沒有台灣中文菜單", "CoCo都可（只有英文全球站）"]]
    table(s, 0.6, 5.0, 12.13, rows, [5.6, 6.5], size=12.5, row_h=0.31)


def s_mix(i):
    s = new_slide(i, "哪些是真實資料、哪些是模擬？", "資料")
    picture(s, FIG / "chart_composition.png", 0.5, 1.3, w=7.6)
    card(s, 0.6, 4.7, 3.72, 2.15, "真的（官網、政府開放資料）",
         ["有哪些門市（3,102 間）", "各品牌賣哪些飲料（814 項）", "縣市、行政區、品牌"],
         accent=BLUE, size=13.5, title_size=15)
    card(s, 4.45, 4.7, 3.72, 2.15, "模擬的（固定亂數種子）",
         ["每家分店上架哪些、賣多少錢", "誰評了幾分、誰收藏了什麼", "帳號、每月瀏覽數"],
         accent=ORANGE, size=13.5, title_size=15)
    stat(s, 8.4, 1.3, 4.33, 1.32, "真實資料（品牌官網、政府開放資料）", "4,325 筆",
         ["門市 3,102、飲品 814", "行政區 368、縣市 22、品牌 19"], BLUE)
    stat(s, 8.4, 2.72, 4.33, 1.32, "依規則產生", "1,061 筆", "依品名關鍵字把飲品分成 5 類",
         RGBColor(0x00, 0x8F, 0x73))
    stat(s, 8.4, 4.14, 4.33, 1.32, "模擬資料（固定亂數種子，可重現）", "328,984 筆",
         ["分店菜單與售價、評分、收藏", "帳號、月瀏覽數、IP 限流"], ORANGE)
    textbox(s, 8.4, 5.58, 4.33, 1.35,
            ["**價格**：142 項官網標價，672 項（82.6%）推估",
             "**營業狀態**：202 間歇業只有 2 間是官網標示，其餘模擬",
             "附 **226 項**自動檢查，全部通過"], 11.5, DARK, bullets=True, gap=2)


def s_er(i):
    s = new_slide(i, "資料之間有什麼關係？", "資料庫設計")
    picture(s, FIG / "er_diagram.png", 0.5, 1.2, h=5.7)
    textbox(s, 8.05, 1.4, 4.7, 5.4,
            ["**品牌**有很多**飲品**與**門市**；每間門市屬於一位**店主**",
             "**門市菜單**：門市 × 飲品的多對多，記錄售價與是否上架",
             "**評分、收藏**連到「某間門市的某杯飲料」：同一杯在不同店，評價可能不同",
             "**行政區**依附**縣市**：不同縣市可能有同名的區（例如好幾個「東區」）",
             "**月瀏覽數**依附門市：一間店每月一筆"], 15, DARK, bullets=True, gap=10)


def s_schema(i):
    s = new_slide(i, "資料表怎麼切，才不會重複又不出錯？", "資料庫設計")
    picture(s, FIG / "relational_schema.png", 0.5, 1.2, h=5.7)
    textbox(s, 8.35, 1.4, 4.4, 5.45,
            ["13 張表、每張表只記一件事 → 符合 **4NF**（白話：同一件事只記在一個地方，改一次就好，不會漏改）",
             "**品牌定價**記在飲品表、**門市售價**記在門市菜單表：是兩件不同的事，不算重複",
             "**資料庫自己把關**：分數 1–10、價格 ≥ 0、分類固定 5 種（CHECK 限制）",
             "**複合外鍵**：只能評分、收藏這間店真的有賣的飲料",
             "刪掉門市，它的菜單與瀏覽數一起刪（CASCADE）；還有門市的品牌、行政區不能刪（RESTRICT）"],
            14, DARK, bullets=True, gap=9)


def s_screens(i):
    s = new_slide(i, "畫面長什麼樣子？", "系統畫面")
    shots = [("home.png", "首頁：地區＋分類＋關鍵字搜尋、本月熱門 Top 5"),
             ("store22_menu.png", "店家頁：本店推薦、菜單與平均分數"),
             ("store22_reviews.png", "評論抽屜：依飲品篩選、排序"),
             ("favorites.png", "我的最愛（顧客登入後）"),
             ("history.png", "評論歷史：可以修改、刪除"),
             ("owner.png", "店主後台：改價、上下架、新增飲品")]
    for k, (f, cap) in enumerate(shots):
        x = 0.6 + (k % 3) * 4.15
        y = 1.3 + (k // 3) * 2.8
        rect(s, x, y, 3.83, 2.35, RGBColor(0xF8, 0xFA, 0xFC), LINE)
        pic, w, h = picture(s, SHOT / f, x, y, w=3.83, h=2.35)
        pic.left = Inches(x + (3.83 - w) / 2)
        pic.top = Inches(y + (2.35 - h) / 2)
        textbox(s, x, y + 2.38, 3.83, 0.32, cap, 12, GRAY, gap=0, align=PP_ALIGN.CENTER)


def s_customer(i):
    s = new_slide(i, "顧客的功能怎麼做到？", "常用功能")
    card(s, 0.6, 1.35, 5.9, 1.65, "搜尋：只看上架中的飲品",
         ["用 EXISTS 子查詢問「這間店有沒有上架中的符合飲品」，下架的就搜不到",
          "縣市、行政區、分類、品名關鍵字可以自由組合"], size=13.5, title_size=16)
    card(s, 0.6, 3.12, 5.9, 1.95, "評分：upsert（沒有就新增，有就更新）",
         ["主鍵是（使用者, 門市, 飲品）→ **一人一杯只有一筆**",
          "再評一次＝修改，標示「已編輯」", "只能評這間店有賣的飲料（複合外鍵擋下，錯誤碼 23503）"],
         accent=ORANGE, size=13.5, title_size=16)
    card(s, 0.6, 5.19, 5.9, 1.66, "刪除：軟刪除（只做標記）",
         ["把 is_deleted 標成 true，紀錄還在；再評一次會沿用同一列",
          "收藏、評論歷史、本月熱門也都是一句 SQL 查出"], size=13.5, title_size=16)
    code(s, 6.75, 1.35, 5.98, 4.25, """INSERT INTO product_ratings (
    user_id, store_id, product_id, score, comment,
    is_edited, is_deleted, updated_at)
VALUES ('demo_user_3', 1, 11, 9, '茶香很足，甜度剛好',
        FALSE, FALSE, NOW())
ON CONFLICT (user_id, store_id, product_id)
DO UPDATE SET
    score = EXCLUDED.score,
    comment = EXCLUDED.comment,
    is_edited = CASE
        WHEN product_ratings.is_deleted THEN FALSE
        ELSE TRUE
    END,
    is_deleted = FALSE,
    updated_at = NOW()
RETURNING *;""", size=11.5, title="評分的 upsert（後端實際使用的 SQL）")
    note(s, 6.75, 5.75, 5.98, 1.1, "實測（本機副本、交易內執行後回滾）：第一次走 INSERT；同一人再送一次走 DO UPDATE，"
                                   "is_edited 變成 true；評一間沒賣這杯的店會被外鍵擋下。", 12.5, DARK)


def s_owner(i):
    s = new_slide(i, "店主怎麼管理菜單？為什麼要用交易？", "常用功能")
    textbox(s, 0.6, 1.3, 5.6, 0.4, "新增一杯飲料＝1 個交易、4 張表", 17, AMBER, bold=True, gap=0)
    steps = ["products：品牌層級建立飲品（同名就沿用）", "categories：確認分類存在", "product_categories：飲品 ↔ 分類",
             "store_products：在這間門市上架、設定售價"]
    y = 1.85
    for k, t in enumerate(steps):
        rect(s, 0.6, y, 5.6, 0.6, CREAM, AMBER, MSO_SHAPE.ROUNDED_RECTANGLE, 0.15)
        textbox(s, 0.75, y + 0.1, 5.3, 0.42, f"{k + 1}．{t}", 13.5, DARK, gap=0)
        if k < 3:
            rect(s, 3.3, y + 0.63, 0.2, 0.22, AMBER, None, MSO_SHAPE.DOWN_ARROW)
        y += 0.88
    rect(s, 0.6, y + 0.02, 2.7, 0.7, RGBColor(0xEC, 0xFD, 0xF5), GREEN, MSO_SHAPE.ROUNDED_RECTANGLE, 0.15)
    textbox(s, 0.65, y + 0.12, 2.6, 0.5, "全部成功 → COMMIT", 14, GREEN, bold=True, align=PP_ALIGN.CENTER, gap=0)
    rect(s, 3.5, y + 0.02, 2.7, 0.7, RGBColor(0xFE, 0xF2, 0xF2), RED, MSO_SHAPE.ROUNDED_RECTANGLE, 0.15)
    textbox(s, 3.55, y + 0.12, 2.6, 0.5, "任一步出錯 → ROLLBACK", 14, RED, bold=True, align=PP_ALIGN.CENTER, gap=0)
    card(s, 6.6, 1.35, 6.13, 1.75, "交易：要嘛全部成功，要嘛全部取消",
         ["實測：分類填「咖啡」被 CHECK 擋下 → 整筆取消，前面新增的飲品**殘留 0 筆**"], size=14, title_size=16,
         bullets=False)
    card(s, 6.6, 3.25, 6.13, 1.95, "改價、下架＝更新門市菜單的一列",
         ["德行東店的珍珠奶茶 55 → 60 元，再下架",
          "下架後搜尋「台北市士林區＋珍珠奶茶」：**13 間 → 12 間**（德行東店消失）",
          "價格填負數 → CHECK（價格 ≥ 0）擋下"], accent=ORANGE, size=13.5, title_size=16)
    card(s, 6.6, 5.35, 6.13, 1.5, "先確認是自己的店",
         ["門市的 owner_id 必須等於登入的帳號，否則回 403「無權限操作非您名下的店家」"], size=13.5, title_size=16,
         bullets=False)


def s_brand(i):
    s = new_slide(i, "分析一：各品牌把店開在哪裡？", "分析功能｜真實門市資料")
    picture(s, FIG / "chart_city.png", 0.5, 1.3, w=7.6)
    rows = [["品牌", "門市", "縣市", "最集中的縣市"],
            ["清心福全", "873", "20", "新北市 16%"],
            ["麻古茶坊", "365", "21", "高雄市 33%"],
            ["迷客夏", "336", "20", "台中市 16%"],
            ["茶之魔手", "188", "1", "台南市 100%"],
            ["COMEBUY", "185", "13", "新北市 38%"],
            ["TEA TOP第一味", "184", "16", "台中市 45%"]]
    table(s, 8.4, 1.35, 4.33, rows, [1.75, 0.8, 0.7, 1.45], size=12.5, row_h=0.42, first_bold=True)
    textbox(s, 8.4, 4.4, 4.33, 0.6, "全部 19 個品牌、3,102 間門市（營業中 2,900 間）", 12, GRAY, gap=0)
    stat(s, 0.6, 4.55, 2.45, 1.25, "沒有營業中門市", "103 區", "全台 368 個行政區中", ORANGE)
    stat(s, 3.2, 4.55, 2.45, 1.25, "只有 1 個品牌", "65 區", "競爭少、選擇也少", AMBER)
    stat(s, 5.8, 4.55, 2.45, 1.25, "5 個品牌以上", "125 區", "競爭激烈的商圈", BLUE)
    note(s, 0.6, 6.0, 12.13, 0.82, "能支援的決策：品牌找競爭少的行政區展店、判斷自己是全國型還是地方型品牌；"
                                   "顧客也能知道哪些地區選擇比較少。", 13, DARK)


def s_price(i):
    s = new_slide(i, "分析二：同一類飲料，各家差多少錢？", "分析功能｜真實價格")
    picture(s, FIG / "chart_price.png", 0.5, 1.3, w=7.6)
    textbox(s, 0.6, 4.35, 7.4, 0.35, "只用官網有文字標價的品牌（其餘品牌多為推估價，不拿來比價）", 12.5, GRAY, gap=0)
    rows = [["品牌", "品項", "大杯中位價", "範圍"],
            ["一沐日", "53", "65 元", "40–90"],
            ["烏弄", "44", "60 元", "35–120"],
            ["拾汣茶屋", "41", "55 元", "25–75"]]
    table(s, 8.4, 1.35, 4.33, rows, [1.4, 0.8, 1.2, 1.0], size=13, row_h=0.45, first_bold=True)
    card(s, 8.4, 3.35, 4.33, 3.5, "菜單組成（19 個品牌）",
         ["青山：**純茶**占 47.6%", "迷客夏：**奶類**占 47.9%", "上宇林：**奶類**占 57.9%", "TEA TOP第一味：**調飲**占 56.4%",
          "龜記、麻古茶坊：**果茶**占 42.2%"], size=13.5, title_size=15)
    note(s, 0.6, 4.85, 7.55, 1.95, "四大類中，三家都是純茶最便宜（中位價 45–50 元），奶類最貴（67–72.5 元，烏弄的果茶也是 70 元）。\n"
                                   "能支援的決策：顧客比價；店家參考同類飲品的市場價位定價，或找出菜單中比例偏少的類別。",
         13, DARK)


def s_top5(i):
    s = new_slide(i, "分析三：熱門 Top 5 怎麼排才公平？", "分析功能｜模擬評分")
    picture(s, FIG / "chart_top5.png", 0.5, 1.25, w=6.9)
    textbox(s, 0.6, 4.75, 7.2, 2.1,
            ["只看**近 30 天**、未刪除的評分（12,964 則）",
             "把極端分數往中間壓：10 分 → 9.17、1 分 → 1.83",
             "評分少的飲料被拉向全體平均 C＝7.736（貝氏平均，m＝5）",
             "至少 **6 則**才上榜：749 杯有評分，399 杯達標"], 13.5, DARK, bullets=True, gap=4)
    rows = [["名次", "飲品", "則數", "分數"],
            ["1", "龜記 紫葡三韻紅", "30", "8.684"],
            ["2", "清心福全 粉圓奶茶", "91", "8.603"],
            ["3", "鶴茶樓 黑鶴烏龍奶茶", "33", "8.573"],
            ["4", "茶之魔手 珍珠奶普", "43", "8.520"],
            ["5", "茶之魔手 珍珠奶烏", "60", "8.469"]]
    table(s, 8.1, 1.35, 4.63, rows, [0.7, 2.6, 0.65, 0.9], size=12.5, row_h=0.43)
    card(s, 8.1, 4.15, 4.63, 2.7, "如果只看平均分數",
         ["第 1 名會是 4 杯**只有 1–2 則、平均 10 分**的飲料", "加權後它們排第 61–124 名",
          "紫葡三韻紅：單純平均第 6 名 → 加權後第 1 名"], accent=ORANGE, size=13, title_size=15)


def s_more(i):
    s = new_slide(i, "分析四到六：評分、收藏與瀏覽", "分析功能｜模擬資料")
    note(s, 0.6, 1.3, 12.13, 0.55, "這三個分析用模擬的評分、收藏與瀏覽資料：數字反映模擬設定，重點是查詢方法與它能支援的決策。",
         13, BROWN)
    cards = [("評分者偏誤", ["評過 10 次以上的 2,917 人，算每人平均分數離全體平均 7.68 多遠（z 分數）",
                             "117 人偏離超過 1 個標準差；最寬鬆平均 9.80、最嚴格 5.36", "店主替自己的店評分：0 筆",
                             "**決策**：排行時降低他們的影響"]),
             ("收藏了但還沒評分", ["40,186 筆收藏中，**28,009 筆（69.7%）**還沒評分", "涉及 **6,282** 位使用者",
                                   "各品牌比例相近（66.8%–70.9%）", "**決策**：發通知邀請評分，增加評分數量"]),
             ("瀏覽變成評分的比例", ["2026 年 12 月，每 1,000 次瀏覽換來幾則評分", "台北市瀏覽最多，比例最低 **1.70**",
                                     "台南市 3.38、桃園市 3.24 最高", "**決策**：在瀏覽多、評分少的地區加強評分引導"])]
    for k, (t, b) in enumerate(cards):
        card(s, 0.6 + k * 4.12, 2.05, 3.89, 4.8, t, b, accent=AMBER if k != 1 else ORANGE, size=15, title_size=18)


def s_nosql(i):
    s = new_slide(i, "點擊和搜尋紀錄存在哪？（MongoDB）", "NoSQL")
    code(s, 0.6, 1.35, 4.75, 4.1, """{
  "event_type": "click",
  "user_id": "demo_user_1",
  "session_id": "sess_…",
  "target_type": "store",
  "target_id": "22",
  "store_id": 22,
  "product_id": null,
  "source_page": "home_card",
  "metadata": {},
  "created_at": ISODate("2026-12-…")
}""", size=11.5, title="user_behaviors 的一筆點擊事件（欄位示意）")
    textbox(s, 0.6, 5.55, 4.75, 1.3, ["搜尋事件改存 keyword、篩選條件、結果筆數；", "未登入時 user_id 為 null。"], 12, GRAY, gap=2)
    textbox(s, 5.6, 1.4, 3.6, 5.4,
            ["**為什麼用 MongoDB**：不同事件的欄位不一樣、只新增不修改、不需要和其他表 JOIN",
             "**TTL 索引**：紀錄 90 天後自動刪除", "**複合索引** (event_type, created_at)：依事件類型＋時間查詢",
             "寫入失敗只記警告，不影響主要功能"], 14, DARK, bullets=True, gap=10)
    card(s, 9.45, 1.4, 3.28, 5.45, "分析：哪些店從哪個頁面被點",
         ["目前備份只有 **7 筆**測試期間的點擊；新資料沒有行為紀錄",
          "依「店家 × 來源頁」彙總點擊數、登入與匿名人數",
          "執行計畫用到複合索引：掃 7 個索引鍵、讀 7 份文件",
          "「搜尋沒有結果的關鍵字」分析已寫好，有搜尋紀錄就能用"], size=12.5, title_size=14)


def s_index(i):
    s = new_slide(i, "索引真的讓查詢變快嗎？", "效能")
    picture(s, FIG / "chart_index.png", 0.5, 1.3, w=7.5)
    note(s, 0.6, 4.75, 7.4, 2.1, "索引就像書後面的索引頁，讓資料庫不必從頭翻到尾。\n"
                                 "量測方法：本機 PostgreSQL 17、同一份 33 萬筆資料；每個查詢暖機 1 次後跑 5 次取中位數；"
                                 "「拿掉索引」是在交易裡暫時刪掉 10 個自訂索引，量完 ROLLBACK 還原。", 12.5, DARK)
    card(s, 8.3, 1.35, 4.43, 2.15, "幫助最大",
         ["熱門店家 0.66 → 0.011 ms（60 倍）", "縣市選單 1.98 → 0.56 ms", "熱門飲品 15.5 → 6.2 ms",
          "店家菜單（修正前）4.2 → 1.8 ms"], size=13, title_size=15)
    card(s, 8.3, 3.62, 4.43, 1.45, "沒有差別",
         ["搜尋、評論歷史：主鍵本身就是索引，已經夠用"], accent=GRAY, size=13, title_size=15, bullets=False)
    card(s, 8.3, 5.19, 4.43, 1.66, "反而慢一點",
         ["分類＋品名搜尋 0.48 → 1.07 ms：資料庫依估計選了用分類索引的計畫，實際較慢（差不到 1 毫秒）"],
         accent=ORANGE, size=12.5, title_size=15, bullets=False)


def s_rewrite(i):
    s = new_slide(i, "從執行計畫找到可以改寫的查詢", "效能")
    card(s, 0.6, 1.35, 6.0, 1.75, "原本的菜單查詢",
         ["菜單、分類、評分三張表直接 JOIN 再分組", "沒有排除「已刪除」的評分 → 平均分數與則數不正確"],
         accent=ORANGE, size=13.5, title_size=16)
    code(s, 0.6, 3.25, 6.0, 2.45, """LEFT JOIN (
  SELECT product_id, ROUND(AVG(score), 1) AS avg_rating,
         COUNT(*) AS rating_count
  FROM product_ratings
  WHERE store_id = 22 AND is_deleted = FALSE
  GROUP BY product_id
) r ON r.product_id = sp.product_id""", size=12, title="改寫：先只算有效評分，再和菜單合併")
    note(s, 0.6, 5.85, 6.0, 1.0, "這個改寫已套用到後端程式（store_repo.py 的 get_store_menu）。", 13, DARK)
    textbox(s, 6.9, 1.35, 5.8, 0.4, "新長春店（評分最多的門市）：91 杯中有 24 杯不同", 15, AMBER, bold=True, gap=0)
    rows = [["飲品", "修正前", "修正後"],
            ["益生菌纖維綠茶", "7.4 分／8 則", "7.9 分／7 則"],
            ["特級奶綠", "6.9 分／7 則", "7.2 分／5 則"],
            ["蜂蜜烏龍", "7.6 分／5 則", "7.3 分／4 則"],
            ["甘蔗金桔", "7.3 分／6 則", "7.6 分／5 則"]]
    table(s, 6.9, 1.85, 5.83, rows, [2.3, 1.75, 1.75], size=13, row_h=0.45)
    stat(s, 6.9, 4.3, 2.8, 1.3, "執行時間（中位數）", "1.81 → 0.58 ms", "約快 3 倍", GREEN)
    stat(s, 9.93, 4.3, 2.8, 1.3, "修正前全台受影響", "6.4%", "41,036 個有評分的門市飲品中 2,628 個", RED)
    textbox(s, 6.9, 5.8, 5.83, 1.0, ["兩種寫法在沒有刪除評分時結果完全相同；差別只出在含已刪除評分的品項。"], 12.5, GRAY, gap=0)


def s_cc(i):
    s = new_slide(i, "很多人同時操作時，資料會不會算錯？", "交易與併行")
    picture(s, FIG / "chart_concurrency.png", 0.5, 1.25, w=6.8)
    textbox(s, 0.6, 4.02, 7.0, 0.35, "對照組為什麼少算？時間順序是這樣：", 14, AMBER, bold=True, gap=0)
    rows = [["時間", "連線 A", "連線 B"],
            ["1", "讀到瀏覽數 23,727", "也讀到 23,727"],
            ["2", "在程式裡 +1，寫回 23,728", "在程式裡 +1"],
            ["3", "完成", "寫回 23,728，蓋掉 A 的結果"]]
    table(s, 0.6, 4.42, 7.0, rows, [0.8, 3.0, 3.2], size=12.5, row_h=0.4)
    textbox(s, 0.6, 6.15, 7.0, 0.7, "這叫「遺失更新」：50 條連線同時這樣做，只加了 1（遺失 49 次）。", 13, DARK, gap=0)
    code(s, 7.9, 1.35, 4.83, 2.35, """-- 我們的寫法：一句 SQL 原子累加
INSERT INTO store_monthly_views
       (store_id, year_month, view_count)
VALUES (p_store_id, v_ym, 1)
ON CONFLICT (store_id, year_month)
DO UPDATE SET view_count =
    store_monthly_views.view_count + 1;""", size=11, title="increment_store_view()")
    textbox(s, 7.9, 3.78, 4.83, 0.75, "衝突的那一列會被鎖住，後到的連線等前一個完成，再用最新值加 1 → 50 次剛好 +50。",
            12, GRAY, gap=0)
    card(s, 7.9, 4.6, 4.83, 2.25, "其他實測（50／20／10 條連線同時送出）",
         ["登入失敗計數（先讀再寫）：20 次錯誤只記 1 次、沒鎖帳號 → 改一句 UPDATE … + 1 後，剛好 5 次就鎖",
          "同一人同時評 20 次：仍只有 1 筆", "同時按 10 次收藏：9 次主鍵衝突 → 應改 ON CONFLICT DO NOTHING"],
         accent=RED, size=11.5, title_size=13.5)


def s_demo(i):
    s = new_slide(i, "實際操作：兩個視窗同時連到同一個系統", "Demo")
    textbox(s, 0.6, 1.35, 4.6, 0.4, "視窗配置", 18, AMBER, bold=True, gap=0)
    wins = [("視窗 A｜店主", "http://127.0.0.1:5173", "demo_owner_1（清心福全 德行東店）", ORANGE),
            ("視窗 B｜顧客", "http://localhost:5173", "demo_user_1", BLUE)]
    for k, (t, url, who, col) in enumerate(wins):
        y = 1.85 + k * 1.25
        rect(s, 0.6, y, 4.6, 1.08, WHITE, LINE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.08)
        rect(s, 0.6, y, 4.6, 0.3, col, None, MSO_SHAPE.ROUNDED_RECTANGLE, 0.3)
        textbox(s, 0.75, y + 0.01, 4.3, 0.3, t, 12, WHITE, bold=True, gap=0)
        textbox(s, 0.75, y + 0.36, 4.3, 0.7, [url, who], 13, DARK, gap=1)
    textbox(s, 0.6, 4.4, 4.6, 0.9, "127.0.0.1 與 localhost 是不同網站，登入狀態互相獨立，所以店主和顧客能同時登入（同一個瀏覽器開兩個分頁即可），連的卻是同一個後端與資料庫。",
            12, GRAY)
    note(s, 0.6, 5.45, 4.6, 1.4, "為什麼改分數時則數不變？評分表的主鍵是（使用者, 分店, 飲料），再評一次會更新同一筆，不會多一筆。",
         12.5, DARK)
    textbox(s, 5.6, 1.35, 7.1, 0.4, "操作步驟與預期結果", 18, AMBER, bold=True, gap=0)
    steps = [("① 顧客搜尋「台北市＋士林區＋珍珠奶茶」", "找到清心福全 德行東店：珍珠奶茶 $55、6.5 分（2 則）"),
             ("② 店主把珍珠奶茶改成 60 元", "顧客重新整理立刻看到 $60（同一份資料）"),
             ("③ 店主下架，再重新上架", "下架時搜尋不到德行東店、分店頁也沒有這杯；上架後又出現"),
             ("④ 顧客評 8 分，再改成 9 分", "6.5 分（2 則）→ 7.0 分（3 則）→ 7.3 分（3 則），標示「已編輯」"),
             ("⑤ 顧客收藏這杯", "我的最愛、評論歷史、首頁的本月熱門 Top 5")]
    for k, (a, b) in enumerate(steps):
        y = 1.85 + k * 0.92
        rect(s, 5.6, y, 7.13, 0.82, CREAM if k % 2 == 0 else WHITE, LINE, MSO_SHAPE.ROUNDED_RECTANGLE, 0.08)
        textbox(s, 5.75, y + 0.06, 6.9, 0.36, a, 15, DARK, bold=True, gap=0)
        textbox(s, 5.75, y + 0.43, 6.9, 0.36, b, 13, GRAY, gap=0)


def s_limits(i):
    s = new_slide(i, "目前還有哪些限制？", "反思")
    rows = [["現象", "影響", "改進方向"],
            ["搜尋一次最多 50 間、沒有分頁", "13 個縣市超過 50 間（台中市 478 間只看得到 50 間）", "搜尋 API 加分頁"],
            ["店主後台拿搜尋結果的前 50 間再找自己的店", "2,048 位店主只有 39 位看得到自己的店", "新增「我的門市」API（可用 idx_stores_owner）"],
            ["評論歷史用同一份 50 間清單對照店名", "demo_user_1 的 30 則中 17 則只顯示「分店 #編號」", "評論歷史 API 直接回傳店名"],
            ["評論抽屜每杯最多 50 則", "73 個門市飲品超過；新長春店 1,318 則只顯示 1,075 則", "評論 API 加分頁"],
            ["首頁分類篩選逐店呼叫菜單 API", "每篩選一次，各店瀏覽數 +1，熱門店家排行失真", "改用搜尋 API 的分類參數（後端已支援）"],
            ["價格多為推估；分店菜單、評分、收藏為模擬", "82.6% 價格是推估，分析結果不代表真實市場", "與店家合作、用 OCR 讀菜單圖片"]]
    table(s, 0.6, 1.3, 12.13, rows, [3.9, 4.6, 3.6], size=13, row_h=0.62, first_bold=True)
    note(s, 0.6, 5.62, 12.13, 1.3, "已解決：① 首頁縣市／行政區選單改由新的 /stores/regions API 提供，列出全部 21 個有門市的縣市。\n② 菜單平均分數改為只計算未刪除的評分（上一節的改寫已套用到後端）。\n③ 店主下架的飲料不再出現在顧客的分店頁；收藏與評論仍保留，並標示「已下架」。",
         12.5, DARK, fill=RGBColor(0xEC, 0xFD, 0xF5))


def s_team(i):
    s = new_slide(i, "分工與心得", "反思")
    rows = [["組員", "負責項目"], ["吳承澔", "專案結案報告及影片、資料收集"], ["陳言嘉", "後端、資料庫"],
            ["江少甫", "前端、專案計劃書"]]
    table(s, 0.6, 1.45, 5.6, rows, [1.4, 4.2], size=14, row_h=0.55)
    card(s, 6.5, 1.45, 6.23, 5.4, "心得",
         ["**吳承澔**：最困難的是資料收集，資料零碎地四散各處；透過與 AI 協作逐步篩選、歸納並交叉驗證，最終順利完成",
          "**陳言嘉**：學到設計的重要；AI 給的方案與想像有落差，需要思考並在某些地方堅持自己的設計",
          "**江少甫**：最大的挑戰是把繁雜資訊轉成直覺流暢的介面；好的介面是提升整體使用體驗的關鍵"], size=14, title_size=18)
    card(s, 0.6, 3.95, 5.6, 2.9, "未來展望",
         ["**資料**：與店家合作或用 OCR 讀菜單圖片，取得真實價格、補上抓不到的品牌",
          "**功能**：修正上一頁的限制；地圖找附近的店、依評分推薦飲品",
          "**效能**：資料再放大做壓力測試，檢查索引與查詢"], size=13, title_size=18)


def s_qa(i):
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, 13.333, 7.5, CREAM)
    rect(s, 0, 0, 0.28, 7.5, AMBER)
    textbox(s, 0.9, 2.2, 11.5, 1.4, "Q & A", 66, AMBER, bold=True, gap=0, align=PP_ALIGN.CENTER)
    textbox(s, 0.9, 3.6, 11.5, 0.7, "謝謝聆聽", 28, DARK, gap=0, align=PP_ALIGN.CENTER)
    textbox(s, 0.9, 4.6, 11.5, 0.5, "github.com/ALP-Tea/SugarDrink", 16, GRAY, gap=0, align=PP_ALIGN.CENTER)
    notes_only(s, i)


BUILDERS = [None, s_problem, s_roles, s_arch, s_source, s_mix, s_er, s_schema, s_screens, s_customer, s_owner,
            s_brand, s_price, s_top5, s_more, s_nosql, s_index, s_rewrite, s_cc, s_demo, s_limits, s_team, s_qa]
assert len(BUILDERS) == TOTAL, (len(BUILDERS), TOTAL)

slide_title()
for idx, fn in enumerate(BUILDERS[1:], start=2):
    fn(idx)
prs.save(OUT)
print("wrote", OUT.name, "slides:", len(prs.slides))
