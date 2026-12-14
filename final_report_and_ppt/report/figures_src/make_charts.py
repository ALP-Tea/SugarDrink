"""報告與簡報用的數據圖（matplotlib，靜態 PNG + PDF）。

新資料版（data_collecting 交接包，33 萬筆）。數字全部取自 db_analysis/results/：
  chart_composition ← 00_env_check.txt 的各表筆數（資料性質依 DATA_REPORT.md）
  chart_city        ← 03_analysis.txt 的 A1b（各縣市營業中門市數，真實門市資料）
  chart_index       ← 04_perf_compare.csv（有／沒有自訂索引的執行時間中位數）
  chart_top5        ← 03_analysis.txt 的 A3 摘要與 A3b（tanh 調整與加權分數情境）
  chart_concurrency ← 06_concurrency.txt 的 T1–T3
  chart_price       ← 03_analysis.txt 的 A2b（三個官網標價品牌的各分類中位價）
配色：dataviz 參考調色盤前三個類別色（已用 validate_palette.js 驗證），
文字一律用中性墨色；每張圖都附直接數值標籤，報告內另有對應表格。
"""
import csv
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

OUT = Path(__file__).resolve().parent.parent / "figures"
RES = Path(__file__).resolve().parents[2] / "db_analysis" / "results"
FONT_DIR = Path("/mnt/c/Windows/Fonts")
for f in ("msjh.ttc", "msjhbd.ttc"):
    if (FONT_DIR / f).exists():
        font_manager.fontManager.addfont(str(FONT_DIR / f))
plt.rcParams.update({
    "font.family": ["Microsoft JhengHei", "DejaVu Sans"],
    "font.size": 9,
    "axes.edgecolor": "#c7c7c7",
    "axes.linewidth": 0.8,
    "axes.labelcolor": "#444444",
    "xtick.color": "#666666",
    "ytick.color": "#666666",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#ececec",
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "figure.dpi": 150,
    "savefig.dpi": 300,
    "axes.unicode_minus": False,
})
from matplotlib.ticker import FuncFormatter, LogLocator
PLAIN = FuncFormatter(lambda v, _: f"{v:,.0f}" if v >= 1 else f"{v:g}")
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRAY = "#191919", "#666666", "#b5b5b5"


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


def chart_top5():
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw={"wspace": 0.32})
    # 左：tanh 調整（k = 0.35，中心 5.5，振幅 4）
    xs = [1 + i * 0.05 for i in range(181)]
    a.plot(xs, xs, color=GRAY, lw=1.2, ls=(0, (4, 3)), label="原始分數（y = x）")
    a.plot(xs, [5.5 + 4 * math.tanh(0.35 * (x - 5.5)) for x in xs], color=BLUE, lw=2, label="tanh 調整後（k = 0.35）")
    ints = list(range(1, 11))
    adj = [5.5 + 4 * math.tanh(0.35 * (s - 5.5)) for s in ints]
    a.scatter(ints, adj, s=22, color=BLUE, zorder=3, edgecolor="white", linewidth=1)
    arrow = dict(arrowstyle="-", color=INK2, lw=0.8, shrinkA=2, shrinkB=4)
    a.annotate(f"1 分 → {adj[0]:.2f}", (1, adj[0]), xytext=(2.3, 0.95), ha="left", va="center",
               fontsize=8, color=INK, arrowprops=arrow)
    a.annotate(f"10 分 → {adj[9]:.2f}", (10, adj[9]), xytext=(10.2, 6.9), ha="right", va="center",
               fontsize=8, color=INK, arrowprops=arrow)
    a.legend(loc="upper left", frameon=False, fontsize=7.5, handlelength=2.2)
    a.set_xlim(0.6, 10.4); a.set_ylim(0.6, 10.4)
    a.set_xticks(ints); a.set_yticks(ints)
    a.set_xlabel("使用者給的分數"); a.set_ylabel("計算用的調整分數")
    a.set_title("① 壓縮極端分數", loc="left", fontsize=9.5, color=INK, fontweight="bold")

    # 右：新飲品只拿到 v 個 10 分時的加權分數（A3b）
    v = list(range(1, 11))
    w = [7.975, 8.146, 8.274, 8.374, 8.454, 8.519, 8.573, 8.619, 8.659, 8.693]
    b.axvspan(0.5, 5.5, color="#f3f3f3", zorder=0)
    b.text(3.0, 8.86, "未達門檻（需 > 5 則）\n不列入 Top 5", ha="center", va="top", fontsize=8, color=INK2)
    b.axhline(8.684, color=GRAY, lw=1.2, ls=(0, (4, 3)))
    b.text(3.0, 8.672, "目前第 1 名 8.684", ha="center", va="top", fontsize=8, color=INK2)
    b.plot(v, w, color=BLUE, lw=2)
    b.scatter(v, w, s=24, zorder=3, color=[GRAY if x <= 5 else BLUE for x in v], edgecolor="white", linewidth=1)
    for x, y, dx, ha in ((1, 7.975, 7, "left"), (6, 8.519, 0, "center"), (10, 8.693, 0, "center")):
        b.annotate(f"{y:.3f}", (x, y), xytext=(dx, 7 if dx == 0 else -3), textcoords="offset points",
                   ha=ha, fontsize=8, color=INK)
    b.set_xlim(0.5, 10.5); b.set_ylim(7.8, 8.9)
    b.set_xticks(v)
    b.set_xlabel("新飲品收到的 10 分則數 v"); b.set_ylabel("貝氏加權分數")
    b.set_title("② 少量評分被拉向全體平均 C = 7.736", loc="left", fontsize=9.5, color=INK, fontweight="bold")
    save(fig, "chart_top5")


def chart_concurrency():
    tests = ["T1 原子累加\nincrement_store_view", "T2 對照組\n先讀再寫瀏覽數", "T3 登入失敗計數\n（現行寫法）"]
    expected = [50, 50, 20]
    actual = [50, 1, 1]
    fig, ax = plt.subplots(figsize=(7.2, 2.5))
    ys = [2, 1, 0]
    h = 0.34
    ax.barh([y + h / 2 + 0.01 for y in ys], expected, height=h, color=GRAY, label="同時送出的請求數")
    ax.barh([y - h / 2 - 0.01 for y in ys], actual, height=h, color=BLUE, label="資料庫實際記到的次數")
    for y, e, a_ in zip(ys, expected, actual):
        ax.text(e + 0.8, y + h / 2 + 0.01, f"{e}", va="center", fontsize=8.5, color=INK2)
        ax.text(a_ + 0.8, y - h / 2 - 0.01, f"{a_}", va="center", fontsize=8.5, color=INK, fontweight="bold")
    ax.text(27, 1 - h / 2 - 0.01, "遺失 49 次更新", va="center", fontsize=8.5, color=INK)
    ax.text(27, 0 - h / 2 - 0.01, "20 次錯誤密碼只記 1 次，帳號未被鎖定", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(ys, tests)
    ax.set_xlim(0, 58)
    ax.set_xlabel("次數（本機副本，同一時刻啟動的 psql 連線）")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", frameon=False, fontsize=8, bbox_to_anchor=(1.0, 1.0), ncol=2)
    save(fig, "chart_concurrency")


def chart_price():
    cats = ["純茶", "調飲", "果茶", "奶類"]
    data = {  # 大杯中位價（品項數），只用官網有文字標價的品牌
        "一沐日": {"純茶": (50, 14), "調飲": (70, 21), "果茶": (65, 15), "奶類": (72.5, 18)},
        "烏弄": {"純茶": (47.5, 10), "調飲": (65, 9), "果茶": (70, 13), "奶類": (70, 13)},
        "拾汣茶屋": {"純茶": (45, 12), "調飲": (55, 13), "果茶": (60, 16), "奶類": (67, 14)},
    }
    colors = {"一沐日": BLUE, "烏弄": ORANGE, "拾汣茶屋": AQUA}
    fig, ax = plt.subplots(figsize=(7.2, 2.7))
    bw = 0.26
    for i, (brand, d) in enumerate(data.items()):
        xs = [c + (i - 1) * (bw + 0.02) for c in range(len(cats))]
        vals = [d[c][0] for c in cats]
        ax.bar(xs, vals, width=bw, color=colors[brand], label=brand)
        for x, c, val in zip(xs, cats, vals):
            ax.text(x, val + 1.2, f"{val:g}", ha="center", fontsize=7, color=INK)
            ax.text(x, 2, f"{d[c][1]}", ha="center", fontsize=6.5, color="white", fontweight="bold")
    ax.set_xticks(range(len(cats)), cats)
    ax.set_ylim(0, 88)
    ax.set_ylabel("大杯中位價（元）")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left")
    ax.text(3.55, 83, "柱內小字＝品項數", ha="right", fontsize=7.5, color=INK2)
    save(fig, "chart_price")


def chart_composition():
    # (表名, 筆數, 性質)  性質：real 真實（官網／政府開放資料）、rule 規則產生、sim 模擬
    rows = [
        ("store_products 分店菜單", 176283, "sim"), ("product_ratings 評分", 98915, "sim"),
        ("user_favorites 收藏", 40186, "sim"), ("users 帳號", 10198, "sim"),
        ("stores 門市", 3102, "real"), ("store_monthly_views 月瀏覽數", 3102, "sim"),
        ("product_categories 飲品分類", 1056, "rule"), ("products 飲品", 814, "real"),
        ("districts 行政區", 368, "real"), ("ip_rate_limits IP 限流", 300, "sim"),
        ("cities 縣市", 22, "real"), ("brands 品牌", 19, "real"), ("categories 分類", 5, "rule"),
    ]
    color = {"real": BLUE, "rule": AQUA, "sim": ORANGE}
    name = {"real": "真實資料（品牌官網、政府開放資料）", "rule": "依規則產生", "sim": "模擬資料（固定亂數種子，可重現）"}
    fig, ax = plt.subplots(figsize=(7.2, 3.05))
    ys = list(range(len(rows)))[::-1]
    for y, (label, n, kind) in zip(ys, rows):
        ax.barh(y, n, height=0.62, color=color[kind])
        ax.text(n * 1.12, y, f"{n:,}", va="center", fontsize=7.5, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(3, 1.2e6)
    ax.xaxis.set_major_locator(LogLocator(base=10, numticks=10))
    ax.xaxis.set_major_formatter(PLAIN)
    ax.set_yticks(ys, [r[0] for r in rows], fontsize=7.5)
    ax.set_xlabel("筆數（對數刻度）")
    ax.grid(axis="y", visible=False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=color[k], label=name[k]) for k in ("real", "rule", "sim")],
              frameon=False, fontsize=7.5, loc="lower right")
    ax.set_title("13 張表合計 334,370 筆：真實的門市與飲品約 4 千筆，其餘為模擬資料", loc="left", fontsize=9, color=INK, fontweight="bold")
    save(fig, "chart_composition")


def chart_city():
    data = [("台中市", 449), ("台南市", 416), ("新北市", 378), ("高雄市", 362), ("台北市", 312), ("桃園市", 273),
            ("彰化縣", 146), ("新竹市", 72), ("屏東縣", 72), ("新竹縣", 69), ("宜蘭縣", 64), ("苗栗縣", 53),
            ("雲林縣", 53), ("南投縣", 44), ("基隆市", 35), ("嘉義市", 28), ("嘉義縣", 24), ("花蓮縣", 20),
            ("台東縣", 12), ("澎湖縣", 9), ("金門縣", 9)]
    fig, ax = plt.subplots(figsize=(7.2, 2.6))
    xs = range(len(data))
    ax.bar(xs, [n for _, n in data], width=0.62, color=BLUE)
    for x, (_, n) in zip(xs, data):
        ax.text(x, n + 6, f"{n}", ha="center", fontsize=6.5, color=INK)
    ax.set_xticks(list(xs), [c for c, _ in data], rotation=60, fontsize=7.5)
    ax.set_ylabel("營業中門市數")
    ax.set_ylim(0, 500)
    ax.grid(axis="x", visible=False)
    ax.text(20.4, 470, "19 個品牌、2,900 間營業中門市（連江縣 0 間）", ha="right", fontsize=8, color=INK2)
    save(fig, "chart_city")


def chart_index():
    rows = list(csv.DictReader(open(RES / "04_perf_compare.csv", encoding="utf-8")))
    short = {"B1": "搜尋：台北市＋珍珠", "B2": "搜尋：純茶＋烏龍", "B3": "店家菜單（修正前寫法）",
             "B4": "熱門飲品 Top 5", "B5": "熱門店家 Top 5", "B6": "評論歷史",
             "B7": "縣市行政區選單", "B8": "店主名下店家"}
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    h = 0.36
    ys = list(range(len(rows)))[::-1]
    for y, r in zip(ys, rows):
        w, o = float(r["with_ms"]), float(r["without_ms"])
        ax.barh(y + h / 2 + 0.01, o, height=h, color=GRAY)
        ax.barh(y - h / 2 - 0.01, w, height=h, color=BLUE)
        ax.text(o * 1.12, y + h / 2 + 0.01, f"{o:g} ms", va="center", fontsize=7, color=INK2)
        ax.text(w * 1.12, y - h / 2 - 0.01, f"{w:g} ms", va="center", fontsize=7, color=INK, fontweight="bold")
    ax.set_xscale("log")
    ax.set_xlim(0.002, 80)
    ax.xaxis.set_major_locator(LogLocator(base=10, numticks=10))
    ax.xaxis.set_major_formatter(PLAIN)
    ax.set_yticks(ys, [short[r["id"]] for r in rows], fontsize=7.5)
    ax.set_xlabel("執行時間中位數（毫秒，對數刻度；5 次量測，本機 PostgreSQL 17）")
    ax.grid(axis="y", visible=False)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=GRAY, label="拿掉 10 個自訂索引（只剩主鍵）"), Patch(color=BLUE, label="目前的索引設計")],
              frameon=False, fontsize=7.5, loc="lower right")
    save(fig, "chart_index")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    chart_composition()
    chart_city()
    chart_index()
    chart_top5()
    chart_concurrency()
    chart_price()
