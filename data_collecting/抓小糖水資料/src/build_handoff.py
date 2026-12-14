r"""Build the hand-off documents from what is actually in output/csv/ (docx/SPEC.md section 三).

    python src/build_handoff.py          (src/simulate_data.py runs it at the end)

  output/sql/import_supabase.sql   step 1, pasted into the Supabase SQL Editor of a NEW project: every schema object
                                   of docx/supabase_schema.sql (pg_dump of the live DB, data removed) rewritten by
                                   common/pgdump.py, plus the 5 categories via INSERT ... ON CONFLICT DO NOTHING
  output/sql/import_csv.psql       step 2 with psql: \copy of the other 12 CSVs in foreign-key order
                                   (the alternative is the Table Editor's "Import data from CSV")
  output/sql/finish_import.sql     step 3, pasted into the SQL Editor: identity back to GENERATED ALWAYS, the SPEC
                                   sequence resets, ANALYZE, a result check against the CSV row counts
  output/README_FOR_TEAMMATE.md    the three steps (SQL Editor / Table Editor or psql) and the fixed demo logins
  output/DATA_REPORT.md            row counts, real sources, cleaning rules, simulation parameters and results,
                                   validation summary; every number is computed here from the files

The stage-1 and CSV checks of validate_data.py run first; the documents are written only if all of them pass.
Each document carries the CSV fingerprint, so validate_data.py notices CSVs that changed after the build.
"""
from __future__ import annotations

import ipaddress
import json
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_data as vd  # noqa: E402
from common.io_utils import read_csv  # noqa: E402
from common.paths import INTERIM_DIR, LOG_DIR, OUTPUT_DIR, PROCESSED_DIR, SRC_DIR  # noqa: E402
from simulate_data import product_limits  # noqa: E402
from common import pgdump  # noqa: E402

CSV_DIR = OUTPUT_DIR / "csv"
SCHEMA_SQL_PATH = OUTPUT_DIR / "sql" / "import_supabase.sql"   # step 1: pasted into the SQL Editor
CSV_SQL_PATH = OUTPUT_DIR / "sql" / "import_csv.psql"           # step 2 with psql (or the Table Editor import)
FINISH_SQL_PATH = OUTPUT_DIR / "sql" / "finish_import.sql"      # step 3: pasted into the SQL Editor
README_PATH = OUTPUT_DIR / "README_FOR_TEAMMATE.md"
REPORT_PATH = OUTPUT_DIR / "DATA_REPORT.md"
SIM_DIR = INTERIM_DIR / "sim"
CFG_PATH = SRC_DIR / "config" / "simulation.json"
DEMO_PATH = SRC_DIR / "config" / "demo_accounts.json"
TABLES = list(vd.SCHEMA)                    # 01_cities .. 13_ip_rate_limits = foreign-key order
COPY_OPTS = "FORMAT csv, HEADER true, NULL '', ENCODING 'UTF8'"
PRICE_SOURCE_ZH = {
    "official_L": "官網文字標示的大杯 (L) 價（有分區時取北部）",
    "official_single_size": "官網只標一種容量的價格（單一尺寸）",
    "estimated_from_M": "官網只標中杯 (M)：M + 品牌 L−M 價差中位數",
    "estimated_model": "官網沒有文字價格（菜單是圖片或 PDF）：以分類價格模型推估",
}


# ------------------------------------------------------------------------------------------------ helpers
def fmt(x) -> str:
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return f"{x:,}" if isinstance(x, int) else f"{x:,.1f}" if isinstance(x, float) else str(x)


def pct(a, b=1) -> str:
    return f"{a / b:.1%}" if b else "—"


def md_table(header: list, rows: list) -> list[str]:
    out = ["| " + " | ".join(map(str, header)) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return out + ["| " + " | ".join(str(c).replace("|", "／").replace("\n", " ") for c in r) + " |" for r in rows]


def quarter(ts: str) -> str:
    return f"{ts[:4]}Q{(int(ts[5:7]) - 1) // 3 + 1}"


def pctl(xs, q: float):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else 0


def hm(h: float) -> str:
    return f"{int(h):02d}:{int(round((h % 1) * 60)):02d}"


def hour_mix(mix: list) -> str:
    return "、".join(f"{w:.0%} 落在 {hm(a)}–{hm(b)}" for w, a, b in mix)


def vs_target(actual: int, target: int, capped: bool = False) -> str:
    """Why a simulated total differs from its target (the totals are Poisson draws scaled to the target)."""
    if actual == target:
        return ""
    if actual < target:
        return "，略少於目標（" + ("每人上限與 " if capped else "") + "Poisson 抽樣的隨機誤差）"
    return "，略多於目標（Poisson 抽樣的隨機誤差）"


def shares(d: dict, unit: str = "") -> str:
    return "、".join(f"{k}{unit} {v:.0%}" for k, v in d.items())


# ----------------------------------------------------------------------------------------------- checks
def run_checks() -> dict | None:
    """Stage 1 (check_processed.py) and every CSV check of validate_data.py; None if anything fails."""
    r = subprocess.run([sys.executable, str(SRC_DIR / "check_processed.py")], cwd=SRC_DIR, capture_output=True,
                       text=True, encoding="utf-8")
    lines = r.stdout.strip().splitlines()
    rep = vd.Report()
    vd.stage2(rep)
    fails = [f"FAIL [{sec}] {msg}" for ok, sec, msg in rep.rows if not ok]
    if r.returncode != 0 or fails:
        print("build_handoff.py: checks failed -- documents NOT written")
        print("\n".join([x for x in lines if x.startswith("FAIL")] + fails))
        return None
    m = re.search(r"(\d+)/(\d+) checks passed", lines[-1] if lines else "")
    return {"stage1": (int(m.group(1)), int(m.group(2))) if m else None, "stage2": len(rep.rows),
            "sections": Counter(sec for _, sec, _ in rep.rows)}


# ------------------------------------------------------------------------------------------------ facts
def facts(t: dict, cfg: dict) -> dict:
    """Every statistic the documents quote, computed from the 13 CSVs."""
    U, S, P, PC = t["05_users"], t["06_stores"], t["07_products"], t["08_product_categories"]
    SP, V, FV, R, IP = (t[n] for n in ("09_store_products", "10_store_monthly_views", "11_user_favorites",
                                        "12_product_ratings", "13_ip_rate_limits"))
    store = {r["store_id"]: r for r in S}
    prod = {r["product_id"]: r for r in P}
    f = {"rows": {n: len(t[n]) for n in TABLES}, "store": store, "prod": prod}
    # users
    f["role"] = Counter(r["role"] for r in U)
    f["email"] = sum(bool(r["bind_email"]) for r in U)
    f["locked"] = sum(bool(r["locked_until"]) for r in U)
    pre = sorted(r["created_at"] for r in U if r["created_at"] < cfg["platform_launch"])
    f["owner_prelaunch"] = (len(pre), pre[0][:10] if pre else "—")
    assert all(r["role"] == "store_owner" for r in U if r["created_at"] < cfg["platform_launch"])
    sim_normal = [r for r in U if r["role"] == "normal_user" and not r["user_id"].startswith("demo_")]
    f["signup_q"] = dict(sorted(Counter(quarter(r["created_at"]) for r in sim_normal).items()))
    f["user_examples"] = [r["user_id"] for r in sim_normal[:3]]
    f["owner_examples"] = sorted(r["user_id"] for r in U if r["user_id"].startswith("owner_"))[:2]
    # stores
    f["brand_stores"] = Counter(r["brand_name"] for r in S)
    f["brand_closed"] = Counter(r["brand_name"] for r in S if r["operating_status"] == "CLOSED")
    f["city_stores"] = Counter(r["city_name"] for r in S)
    f["closed"] = sum(f["brand_closed"].values())
    f["per_owner"] = dict(sorted(Counter(Counter(r["owner_id"] for r in S).values()).items()))
    f["districts_used"] = len({(r["city_name"], r["district_name"]) for r in S})
    # products
    f["brand_drinks"] = Counter(r["brand_name"] for r in P)
    prices = sorted(int(r["default_price"]) for r in P)
    f["price"] = (prices[0], statistics.median(prices), prices[-1])
    f["cat_use"] = Counter(r["category_name"] for r in PC)
    f["cats_per"] = dict(sorted(Counter(Counter(r["product_id"] for r in PC).values()).items()))
    # store_products
    f["sp_brand"] = Counter(store[r["store_id"]]["brand_name"] for r in SP)
    listed = Counter(r["store_id"] for r in SP)
    share = [listed[s] / f["brand_drinks"][r["brand_name"]] for s, r in store.items()]
    f["listing"] = (min(share), statistics.mean(share), max(share))
    f["menu_len"] = (min(listed.values()), statistics.median(listed.values()), max(listed.values()))
    diff = defaultdict(Counter)
    for r in SP:
        diff[r["store_id"]][int(r["sell_price"]) - int(prod[r["product_id"]]["default_price"])] += 1
    f["offsets"] = dict(sorted(Counter(c.most_common(1)[0][0] for c in diff.values()).items()))
    f["price_eq"] = sum(c[0] for c in diff.values()) / len(SP)
    is_open = {s: r["operating_status"] == "OPEN" for s, r in store.items()}
    open_rows = [r for r in SP if is_open[r["store_id"]]]
    f["avail_open"] = sum(r["is_available"] == "true" for r in open_rows) / len(open_rows)
    f["avail_closed"] = sum(r["is_available"] == "true" for r in SP if not is_open[r["store_id"]])
    # views
    vc = {r["store_id"]: int(r["view_count"]) for r in V}
    f["views"] = {"median": statistics.median(vc.values()), "p90": pctl(vc.values(), 0.9), "max": max(vc.values()),
                  "total": sum(vc.values()),
                  "closed": statistics.median([vc[s] for s in store if not is_open[s]]),
                  "taipei": statistics.median([vc[s] for s, r in store.items() if r["city_name"] == "台北市"])}
    # ratings
    n = len(R)
    sc = Counter(int(r["score"]) for r in R)
    f["score_hist"] = dict(sorted(sc.items()))
    f["score_mean"] = sum(k * v for k, v in sc.items()) / n
    f["hi8"] = sum(v for k, v in sc.items() if k >= 8) / n
    f["lo4"] = sum(v for k, v in sc.items() if k <= 4) / n
    com = [r["comment"] for r in R if r["comment"]]
    f["comment"], f["comment_distinct"] = len(com), len(set(com))
    f["edited"] = sum(r["is_edited"] == "true" for r in R)
    f["deleted"] = sum(r["is_deleted"] == "true" for r in R)
    f["r_month"] = dict(sorted(Counter(r["updated_at"][:7] for r in R).items()))
    mins = [int(r["updated_at"][11:13]) * 60 + int(r["updated_at"][14:16]) for r in R]
    f["lunch"] = sum(690 <= m < 810 for m in mins) / n
    f["tea"] = sum(870 <= m < 1020 for m in mins) / n
    per_store = Counter(r["store_id"] for r in R)
    ps = [per_store.get(s, 0) for s in store]
    f["r_store"] = (statistics.mean(ps), statistics.median(ps), max(ps), sum(x == 0 for x in ps))
    f["r_top10"] = sum(sorted(ps, reverse=True)[: max(1, len(ps) // 10)]) / n
    pu = Counter(r["user_id"] for r in R)
    f["r_users"] = (len(pu), statistics.median(pu.values()), pctl(pu.values(), 0.9), max(pu.values()))
    f["r_brand"] = Counter(store[r["store_id"]]["brand_name"] for r in R)
    f["unrated_drinks"] = len(set(prod) - {r["product_id"] for r in R})
    tones = ["讚美（9~10 分）", "正面（7~8 分）", "褒貶（5~6 分）", "負評（1~4 分）"]
    ex = {}
    for r in R:
        if r["comment"]:
            s = int(r["score"])
            tone = tones[0] if s >= 9 else tones[1] if s >= 7 else tones[2] if s >= 5 else tones[3]
            ex.setdefault(tone, (s, store[r["store_id"]]["brand_name"], prod[r["product_id"]]["product_name"],
                                 r["comment"]))
    f["comment_examples"] = [(k, *ex[k]) for k in tones if k in ex]
    # favourites
    fu = Counter(r["user_id"] for r in FV)
    f["f_users"] = (len(fu), statistics.median(fu.values()), max(fu.values()))
    fp = sorted(Counter(r["product_id"] for r in FV).values(), reverse=True)
    f["f_top10"] = sum(fp[: max(1, len(P) // 10)]) / len(FV)
    high = {(r["user_id"], r["store_id"], r["product_id"]) for r in R
            if int(r["score"]) >= 8 and r["is_deleted"] == "false"}
    f["f_high"] = sum((r["user_id"], r["store_id"], r["product_id"]) in high for r in FV)
    f["f_brand"] = Counter(store[r["store_id"]]["brand_name"] for r in FV)
    f["f_q"] = dict(sorted(Counter(quarter(r["created_at"]) for r in FV).items()))
    # ip_rate_limits
    nets = [ipaddress.ip_network(k) for k in cfg["ip_rate_limits"]["ranges"]]
    banned = [int(r["failed_attempts"]) for r in IP if r["banned_until"]]
    f["ip"] = {"banned": len(banned), "fail_ban": (min(banned), statistics.median(banned), max(banned)),
               "by_net": Counter(next((str(x) for x in nets if ipaddress.ip_address(r["ip_address"]) in x), "other")
                                 for r in IP),
               "fail_ok": dict(sorted(Counter(int(r["failed_attempts"]) for r in IP if not r["banned_until"]).items()))}
    return f


def real_facts(t: dict) -> dict:
    """Stage-1 sources, cleaning counts and price provenance of the exported brands / drinks."""
    keep = {r["brand_name"] for r in t["03_brands"]}
    src = {n: read_csv(PROCESSED_DIR / f"{n}.csv") for n in ("brands", "stores", "products")}
    bs = {r["brand_name"]: r for r in read_csv(PROCESSED_DIR / "brand_sources.csv")}
    detail = {r["product_id"]: r for r in read_csv(PROCESSED_DIR / "products_detail.csv")}
    pmap = {r["product_id"]: r["source_product_id"] for r in read_csv(SIM_DIR / "product_map.csv")}
    d_exp = {r["product_id"]: detail[pmap[r["product_id"]]] for r in t["07_products"]}
    rf = {"bs": bs, "keep": keep,
          "src_n": {n: len(v) for n, v in src.items()},
          "src_st": Counter(r["brand_name"] for r in src["stores"]),
          "src_dr": Counter(r["brand_name"] for r in src["products"])}
    rf["excluded"] = [r["brand_name"] for r in src["brands"] if r["brand_name"] not in keep]
    rf["price_src"] = Counter(d["price_source"] for d in d_exp.values())
    rf["price_src_brand"] = defaultdict(Counter)
    for d in d_exp.values():
        rf["price_src_brand"][d["brand_name"]][d["price_source"]] += 1
    rf["official_brand"] = Counter(d["brand_name"] for d in d_exp.values() if d["price_source"].startswith("official"))
    limited = []
    for d in d_exp.values():
        regions, off = product_limits(d["note"])
        if regions or off:
            order = [r for r in ("北部", "中部", "南部", "東部") if regions and r in regions]
            limited.append((d["brand_name"], d["product_name"], "、".join(order) + "限定" if regions else "",
                            "12 月不供應（限定 3~11 月）" if off else ""))
    rf["limited"] = limited
    # store cleaning (stage-1 log), restricted to the exported brands
    ev = Counter()
    for line in (LOG_DIR / "store_cleaning.log").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\w+)\] (.+?) \| ", line)
        if m and m.group(2) in keep:
            ev[m.group(1)] += 1
    rf["events"] = ev
    unres = [r for r in read_csv(PROCESSED_DIR / "stores_unresolved.csv") if r["brand_name"] in keep]
    rf["overseas"] = Counter(r["brand_name"] for r in unres if r["reason"].startswith("overseas"))
    rf["no_district"] = Counter(r["brand_name"] for r in unres if not r["reason"].startswith("overseas"))
    store_stats = json.loads((PROCESSED_DIR / "store_stats.json").read_text(encoding="utf-8"))
    rf["raw_rows"] = sum(v for b, v in store_stats["raw_by_brand"].items() if b in keep)
    rf["price_model"] = json.loads((PROCESSED_DIR / "menu_stats.json").read_text(encoding="utf-8"))["price_model"]
    reqs = [json.loads(x) for x in (LOG_DIR / "crawl_requests.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()]
    rf["crawl"] = {"n": len(reqs), "domains": len({re.sub(r"^https?://([^/]+).*$", r"\1", q["url"]) for q in reqs}),
                   "status": dict(sorted(Counter(q["status"] for q in reqs).items())),
                   "first": min(q["fetched_at"] for q in reqs)[:16], "last": max(q["fetched_at"] for q in reqs)[:16],
                   }
    rep = (PROCESSED_DIR / "SCRAPE_REPORT.md").read_text(encoding="utf-8")
    sec = re.search(r"^## 3\.[^\n]*\n(.*?)^## 4\.", rep, re.S | re.M)
    rf["unused"] = [x for x in sec.group(1).splitlines() if x.startswith("- ")] if sec else []
    return rf


# -------------------------------------------------------------------------------------------- documents
def describe(f: dict, rf: dict) -> dict:
    rows, role = f["rows"], f["role"]
    n_off = sum(v for k, v in rf["price_src"].items() if k.startswith("official"))
    return {
        "01_cities": ("真實（政府開放資料）", f"內政部國土測繪中心 NLSC 開放 API：全台 {rows['01_cities']} 縣市"),
        "02_districts": ("真實（政府開放資料）", f"NLSC 開放 API：{rows['02_districts']} 個鄉鎮市區"),
        "03_brands": ("真實", "同時抓到門市與飲品的手搖飲品牌"),
        "04_categories": ("固定值", "純茶、奶類、果茶、調飲、其他"),
        "05_users": ("模擬", f"一般使用者 {fmt(role['normal_user'])}＋店主 {fmt(role['store_owner'])}（含 5 組 Demo 帳號）"),
        "06_stores": ("真實＋模擬欄位", "店名、縣市、行政區來自品牌官網；店主、營業狀態、時間為模擬"),
        "07_products": ("真實", f"品名來自品牌官網；價格 {n_off} 項為官網標價、{rows['07_products'] - n_off} 項為推估"),
        "08_product_categories": ("規則分類", "依品名把每項飲品對應到 1~2 個固定分類"),
        "09_store_products": ("模擬", "每店上架所屬品牌 85%~100% 的飲品，含區域價差與供應狀態"),
        "10_store_monthly_views": ("模擬", "每店一筆 2026-12 瀏覽數（長尾分佈）"),
        "11_user_favorites": ("模擬", "一般使用者收藏的門市飲品（Zipf 長尾）"),
        "12_product_ratings": ("模擬", "1~10 分評分與繁中短評（Zipf 長尾、午餐／下午茶時段集中）"),
        "13_ip_rate_limits": ("模擬", "登入失敗次數與封鎖狀態（只用保留給文件與測試的 IP 位址段）"),
    }


def schema_facts() -> dict:
    """The live database's schema (docx/supabase_schema.sql, its pg_dump without the data)."""
    text = vd.SCHEMA_DUMP.read_text(encoding="utf-8")
    E = pgdump.parse(text)
    return {"entries": E, "tables": pgdump.tables(E), "checks": pgdump.check_constraints(E),
            "pk": pgdump.key_constraints(E, "PRIMARY KEY"), "unique": pgdump.key_constraints(E, "UNIQUE"),
            "fk": pgdump.foreign_keys(E), "identity": pgdump.identity_columns(E), "indexes": pgdump.index_names(E),
            "rls": pgdump.rls_tables(E), "functions": [e["name"] for e in E if e["type"] == "FUNCTION"],
            "default_acl": sum(e["type"] == "DEFAULT ACL" for e in E),
            "version": re.search(r"Dumped from database version ([\d.]+)", text).group(1)}


def sql_list(names) -> str:
    return ", ".join(f"'{n}'" for n in names)


RULE = "-- " + "=" * 100
ENCODING_NOTE = ["-- (this line comes first on purpose: psql must read the rest of the file as UTF-8 -- on a zh-TW",
                 "--  Windows console it starts in BIG5. In the Supabase SQL Editor it changes nothing.)"]


def build_schema_sql(sf: dict, fp: str) -> str:
    E = sf["entries"]
    ident = "、".join(f"{tb}.{col}" for tb, col, gen, _ in sf["identity"] if gen == "ALWAYS")
    L = ["SET client_encoding = 'UTF8';", *ENCODING_NOTE, RULE,
         "-- 小糖水系統：在新的 Supabase 專案建立資料庫 — 步驟 1／3：建立資料表結構",
         "-- 由 src/build_handoff.py 依 docx/supabase_schema.sql 自動產生，請勿手動修改。",
         f"--   docx/supabase_schema.sql = 目前 Supabase 資料庫的 pg_dump（PostgreSQL {sf['version']}），已移除所有資料。",
         f"-- 資料指紋（13 個 CSV 的 SHA-256）：`{fp}`",
         "--",
         "-- 用法：Supabase Dashboard → SQL Editor → New query → 貼上本檔全部內容 → Run。",
         "--   接著做步驟 2（匯入 CSV）與步驟 3（貼上 sql/finish_import.sql），詳見 README_FOR_TEAMMATE.md。",
         "--   有 psql 的話也可以一行指令完成三個步驟（README 第 6 節）。",
         "-- 內容（與原資料庫相同）：",
         f"--   pg_trgm 擴充、{len(sf['functions'])} 個函式、{len(sf['tables'])} 張資料表（欄位順序、DEFAULT、NOT NULL、"
         f"{len(sf['checks'])} 個 CHECK）、Identity、",
         f"--   {len(sf['pk'])} 個主鍵與 {len(sf['unique'])} 個 UNIQUE、{len(sf['indexes'])} 個索引、{len(sf['fk'])} 個外鍵"
         f"（含 ON UPDATE／ON DELETE）、{len(sf['rls'])} 張表的 RLS、權限，",
         "--   以及 5 個固定分類（categories 的資料）。其餘資料一律來自 output/csv/。",
         f"-- 唯一的暫時差異：{ident} 先建成 GENERATED BY DEFAULT，讓 CSV 能寫入原本的編號；",
         "--   步驟 3 會改回 GENERATED ALWAYS。",
         f"-- 沒有搬過來的：原資料庫的資料列，以及 {sf['default_acl']} 筆 ALTER DEFAULT PRIVILEGES（專案層級設定，",
         "--   其中 FOR ROLE supabase_admin 只有 Supabase 平台能改）。",
         "-- 在 SQL Editor 執行時整份腳本是同一個交易：任何一句失敗，全部都不會生效，修正後可直接重跑。",
         RULE, ""]
    if pgdump.needs_pg_trgm(E):
        L += ["-- ===== 擴充套件：idx_products_name_trgm 使用 public.gin_trgm_ops（原資料庫把 pg_trgm 裝在 public）",
              "CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;", ""]
    groups = {"FUNCTION": f"函式（{len(sf['functions'])} 個）",
              "TABLE": f"資料表（{len(sf['tables'])} 張；欄位順序與 CSV 相同）與 Identity",
              "CONSTRAINT": f"主鍵與 UNIQUE（{len(sf['pk']) + len(sf['unique'])} 個）",
              "INDEX": f"索引（{len(sf['indexes'])} 個）",
              "FK CONSTRAINT": f"外鍵（{len(sf['fk'])} 個）",
              "ROW SECURITY": f"啟用 RLS（{len(sf['rls'])} 張表；原資料庫沒有任何 policy）",
              "ACL": "權限：先收回 API 角色（anon、authenticated、service_role）的權限，再依原資料庫授權"}
    last = None
    for e in E:
        sql = pgdump.rewrite(e)
        if not sql:
            continue
        group = "TABLE" if e["type"] == "SEQUENCE" else e["type"]
        if group != last:
            L += [f"-- ===== {groups.get(group, group)}", ""]
            last = group
        L += [f"-- {e['type']}: {e['name']}", sql, ""]
    L += ["-- ===== 固定分類：已存在就略過（避免主鍵重複；內容同 csv/04_categories.csv，所以步驟 2 不用匯入它）",
          vd.SPEC_CATEGORY_INSERT, "",
          f"-- ===== 完成：結果應顯示 tables = {len(sf['tables'])}、indexes = {len(sf['indexes'])}、categories = 5",
          "SELECT '步驟 1 完成；下一步：匯入 CSV（README 步驟 2）' AS status,",
          f"       (SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename IN ({sql_list(sf['tables'])})) AS tables,",
          f"       (SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' AND indexname IN ({sql_list(sf['indexes'])})) AS indexes,",
          "       (SELECT count(*) FROM public.categories) AS categories;", ""]
    return "\n".join(L)


def build_csv_psql(f: dict, fp: str) -> str:
    rows = f["rows"]
    L = ["\\encoding UTF8", "\\set ON_ERROR_STOP on",
         "-- (the two lines above come first on purpose: psql must read this file as UTF-8 before any non-ASCII byte)",
         RULE,
         "-- 小糖水系統 — 步驟 2／3（psql 版）：把 12 個 CSV 匯入步驟 1 建好的資料表",
         "-- 由 src/build_handoff.py 依 output/csv/ 的實際內容自動產生，請勿手動修改。",
         f"-- 資料指紋（13 個 CSV 的 SHA-256）：`{fp}`",
         "--",
         "-- 用法：在 output/ 資料夾（本檔的上一層）開終端機執行；-1 讓 12 個 \\copy 在同一個交易，失敗就全部回復：",
         '--   psql "<Supabase 連線字串>" -1 -f sql/import_csv.psql',
         "-- * \\copy 是 psql 指令，不能貼到 SQL Editor；不想安裝 psql 請改用 Table Editor 匯入（README 步驟 2 方法 A）。",
         "-- * 04_categories 不用匯入：步驟 1 已用 INSERT ... ON CONFLICT DO NOTHING 建立 5 個固定分類。",
         "-- * store_id、product_id 直接寫入 CSV 裡的編號（步驟 1 暫時把 Identity 設為 GENERATED BY DEFAULT）。",
         "-- * CSV：UTF-8、第一列為欄位名稱、空白欄位 = NULL、布林值 true/false、時間含 +08:00。",
         RULE]
    for name in TABLES:
        if name == "04_categories":
            continue
        L += ["", f"\\echo '[{name[:2]}/13] {name[3:]}: {rows[name]:,} rows'",
              f"\\copy {name[3:]} ({', '.join(vd.SCHEMA[name][0])}) FROM 'csv/{name}.csv' WITH ({COPY_OPTS})"]
    L += ["", "\\echo 'step 2 done -- next: sql/finish_import.sql (step 3)'", ""]
    return "\n".join(L)


def build_finish_sql(sf: dict, t: dict, f: dict, fp: str) -> str:
    rows = f["rows"]
    always = [(tb, col, seq) for tb, col, gen, seq in sf["identity"] if gen == "ALWAYS"]
    nullable_text = [(tb, c["name"]) for tb, cols in sf["tables"].items() for c in cols
                     if not c["not_null"] and c["type"].startswith(("character varying", "text"))]
    tables_in = sql_list(n[3:] for n in TABLES)
    L = ["SET client_encoding = 'UTF8';", *ENCODING_NOTE, RULE,
         "-- 小糖水系統：在新的 Supabase 專案建立資料庫 — 步驟 3／3：收尾與檢查",
         "-- 由 src/build_handoff.py 依 output/csv/ 與 docx/supabase_schema.sql 自動產生，請勿手動修改。",
         f"-- 資料指紋（13 個 CSV 的 SHA-256）：`{fp}`",
         "--",
         "-- 用法：12 個 CSV 都匯入後（步驟 2），SQL Editor → New query → 貼上本檔全部內容 → Run。",
         "--   最後的結果表 ok 欄應全部是 true。可以重複執行。",
         RULE, "",
         "-- 1. 空白欄位存成 NULL（保險：Table Editor 預設已把空白儲存格存成 NULL，psql 的 \\copy 也是）",
         *[f"UPDATE public.{tb} SET {col} = NULL WHERE {col} = '';" for tb, col in nullable_text], "",
         "-- 2. Identity 改回 GENERATED ALWAYS，與原資料庫相同（匯入時暫時是 BY DEFAULT）",
         *[f"ALTER TABLE public.{tb} ALTER COLUMN {col} SET GENERATED ALWAYS;" for tb, col, _ in always], "",
         "-- 3. 重設 Identity Sequence：CSV 直接寫入了編號，要把序列推到目前最大值，",
         "--    App 之後新增門市或飲品時才不會撞到既有編號（SPEC 指定語法）",
         *vd.SPEC_SETVAL, "",
         "-- 4. 更新統計資訊，讓查詢規劃器立即依正確的筆數規劃",
         "ANALYZE " + ", ".join(f"public.{n[3:]}" for n in TABLES) + ";", "",
         "-- 5. 匯入結果檢查：每一列的 ok 都應該是 true",
         "WITH checks(item, expected, actual) AS ("]
    items = [f"'{n[:2]} {n[3:]} 筆數', '{rows[n]}', (SELECT count(*) FROM public.{n[3:]})::text" for n in TABLES]
    for tb, col, seq in always:
        top = max(int(r[col]) for r in t[vd.TABLE_FILE[tb]])
        items += [f"'{tb}.{col} 為 GENERATED ALWAYS', 'ALWAYS', (SELECT CASE attidentity WHEN 'a' THEN 'ALWAYS' "
                  f"WHEN 'd' THEN 'BY DEFAULT' ELSE 'none' END FROM pg_attribute WHERE attrelid = 'public.{tb}'::regclass "
                  f"AND attname = '{col}')",
                  f"'{seq} 目前值 = 最大 {col}', '{top}', (SELECT last_value::text FROM public.{seq})"]
    con = ("(SELECT count(*) FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid JOIN pg_namespace n "
           f"ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relname IN ({tables_in}) AND k.contype IN ({{}}))::text")
    items += [f"'已啟用 RLS 的資料表', '{len(sf['rls'])}', (SELECT count(*) FROM pg_class c JOIN pg_namespace n "
              f"ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relrowsecurity AND c.relname IN ({tables_in}))::text",
              f"'索引', '{len(sf['indexes'])}', (SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' "
              f"AND indexname IN ({sql_list(sf['indexes'])}))::text",
              f"'主鍵與 UNIQUE', '{len(sf['pk']) + len(sf['unique'])}', " + con.format("'p', 'u'"),
              f"'外鍵', '{len(sf['fk'])}', " + con.format("'f'"),
              f"'CHECK 限制', '{len(sf['checks'])}', " + con.format("'c'"),
              "'空字串（應為 NULL）', '0', (" + " + ".join(f"(SELECT count(*) FROM public.{tb} WHERE {col} = '')"
                                                     for tb, col in nullable_text) + ")::text"]
    L += [f"  {'SELECT' if i == 0 else 'UNION ALL SELECT'} {x}" for i, x in enumerate(items)]
    L += [")", "SELECT item, expected, actual, actual = expected AS ok FROM checks;", ""]
    return "\n".join(L)


def build_readme(t: dict, f: dict, rf: dict, sf: dict, demo: list, fp: str) -> str:
    rows, desc = f["rows"], describe(f, rf)
    r_cnt = Counter(r["user_id"] for r in t["12_product_ratings"])
    f_cnt = Counter(r["user_id"] for r in t["11_user_favorites"])
    owned = defaultdict(list)
    for r in t["06_stores"]:
        owned[r["owner_id"]].append(r)
    demo_rows = []
    for a in demo:
        uid = a["user_id"]
        if a["role"] == "normal_user":
            what = f"所在縣市 {a['home_city']}，{a['created_at'][:10]} 註冊；" + (
                f"已有 {r_cnt[uid]} 筆評分、{f_cnt[uid]} 筆收藏" if r_cnt[uid] or f_cnt[uid]
                else "沒有任何評分與收藏（測試新使用者畫面）")
        else:
            st = owned[uid]
            what = f"{st[0]['brand_name']} {len(st)} 間門市：" + "、".join(
                f"{s['store_name']}（store_id {s['store_id']}，{s['operating_status']}）" for s in st)
        demo_rows.append([f"`{uid}`", f"`{a['password']}`", a["role"], what])
    n_other = rows["05_users"] - len(demo)
    csv_order = [n for n in TABLES if n != "04_categories"]
    order = " → ".join(f"{n[:2]} {n[3:]}" for n in csv_order)
    always = [(tb, col) for tb, col, gen, _ in sf["identity"] if gen == "ALWAYS"]
    by_default = [f"ALTER TABLE public.{tb} ALTER COLUMN {col} SET GENERATED BY DEFAULT;" for tb, col in always]
    big = [n for n in TABLES if (CSV_DIR / f"{n}.csv").stat().st_size > 1_000_000]
    size = {n: (CSV_DIR / f"{n}.csv").stat().st_size / 1e6 for n in TABLES}
    drop_order = ", ".join(f"public.{n[3:]}" for n in reversed(TABLES))
    trunc_order = ", ".join(f"public.{n[3:]}" for n in reversed(TABLES) if n != "04_categories")
    conn = 'psql "postgresql://postgres.<project-ref>:<密碼>@<區域>.pooler.supabase.com:5432/postgres"'
    L = ["# 小糖水系統 — 在新的 Supabase 專案建立資料庫（給隊友）", "",
         "> 由 `src/build_handoff.py` 依 `output/csv/` 與 `docx/supabase_schema.sql` 自動產生，請勿手動修改。",
         f"> 資料指紋（13 個 CSV 的 SHA-256）：`{fp}`", "",
         "## 1. 交接包內容", "",
         "這個 `output/` 資料夾就是完整的交接包：", ""]
    L += md_table(["檔案", "資料表", "筆數", "內容"],
                  [[f"`csv/{n}.csv`", n[3:], fmt(rows[n]), desc[n][1]] for n in TABLES]
                  + [["`sql/import_supabase.sql`", "—", "—", "步驟 1：建立資料表結構（貼到 SQL Editor）"],
                     ["`sql/import_csv.psql`", "—", "—", "步驟 2 的 psql 版：一次匯入 12 個 CSV"],
                     ["`sql/finish_import.sql`", "—", "—", "步驟 3：收尾與檢查（貼到 SQL Editor）"],
                     ["`DATA_REPORT.md`", "—", "—", "資料來源、清洗規則、模擬參數與統計"]])
    L += ["",
          "CSV 規格：UTF-8（無 BOM）、逗號分隔、第一列為欄位名稱且順序與資料表相同；**空白欄位代表 NULL**；"
          "布林值為 `true`／`false`；時間為 ISO-8601 並帶 `+08:00` 時區。", "",
          "## 2. 總覽：三個步驟", ""]
    L += md_table(["步驟", "做什麼", "在哪裡做", "用到的檔案"], [
        ["1", "建立 13 張資料表、索引、外鍵、RLS、權限與 5 個固定分類", "SQL Editor（貼上執行）", "`sql/import_supabase.sql`"],
        ["2", "匯入 12 個 CSV（`04_categories.csv` 不用）", "Table Editor 逐表匯入，或 psql 一次匯入",
         "`csv/*.csv` 或 `sql/import_csv.psql`"],
        ["3", "Identity 改回 GENERATED ALWAYS、重設 Sequence、檢查結果", "SQL Editor（貼上執行）", "`sql/finish_import.sql`"]])
    L += ["",
          "開始前：在 Supabase Dashboard 建立新專案（**New project**），記下資料庫密碼（psql 連線會用到），"
          "等專案狀態變成可用。建立專案時的選項（Data API、自動啟用 RLS 等）不影響這些腳本：腳本會自己設定 RLS 與權限。", "",
          "## 3. 步驟 1：建立資料表結構（SQL Editor）", "",
          "1. Dashboard 左側選 **SQL Editor** → **New query**。",
          "2. 用文字編輯器打開 `sql/import_supabase.sql`，全選、複製，貼到編輯區。",
          "3. 按 **Run**（或 Ctrl + Enter）。",
          f"4. 下方結果應顯示一列：`tables = {len(sf['tables'])}`、`indexes = {len(sf['indexes'])}`、`categories = 5`。", "",
          "- 整份腳本在同一個交易裡：任何一句出錯就全部不生效，修正後可直接重跑。",
          f"- 結構來自目前 Supabase 資料庫的 pg_dump（`docx/supabase_schema.sql`，PostgreSQL {sf['version']}，已移除資料），"
          "內容見第 7 節。",
          f"- `{'`、`'.join(f'{tb}.{col}' for tb, col in always)}` 會先建成 `GENERATED BY DEFAULT`，"
          "讓匯入時能寫入 CSV 裡原本的編號；步驟 3 會改回與原資料庫相同的 `GENERATED ALWAYS`。", "",
          "## 4. 步驟 2：匯入 CSV", "",
          "兩種方法擇一。", "",
          "### 方法 A：Table Editor（不用安裝任何東西）", "",
          f"依外鍵順序逐表匯入：{order}。",
          "**跳過 `04_categories.csv`**：步驟 1 已經建立這 5 個分類，再匯入會主鍵重複。", "",
          "每張表的操作：", "",
          "1. 左側選 **Table Editor** → 點選要匯入的資料表（例如 `cities`）。",
          "2. 上方 **Insert** → **Import data from CSV**。",
          "3. 在 **Upload CSV** 分頁選擇對應的檔案（例如 `csv/01_cities.csv`）。",
          "4. 預覽中的欄位名稱應與資料表相同；**Configure import data** 裡的 **Set empty cells as NULL** 維持預設（全選）。",
          "5. 按 **Import data**，等進度到 100% 再換下一張表。", "",
          "- 比較大的檔案：" + "、".join(f"`{n}.csv`（{fmt(rows[n])} 筆，{size[n]:.1f} MB）" for n in big)
          + "。網頁每 0.1 MB 送一批，需要幾分鐘，匯入中請不要關閉分頁。",
          "- 某張表匯入到一半失敗時，已送出的批次會留在表裡：先在 SQL Editor 執行 `TRUNCATE TABLE public.表名 CASCADE;`"
          "（只會清空這張表，以及依賴它、但還沒匯入的表），修正後再匯入這張表。", "",
          "### 方法 B：psql（較快；12 個檔案同一個交易，失敗就全部回復）", "",
          "1. 安裝 psql（PostgreSQL 用戶端；用 PostgreSQL 官方安裝程式時只勾 Command Line Tools 即可）。",
          "2. 取得連線字串：Dashboard 專案頁上方 **Connect** → 複製 **Session pooler** 的 URI（支援 IPv4），"
          "把 `[YOUR-PASSWORD]` 換成資料庫密碼；密碼含 `@`、`#`、`/` 等符號時要先做 URL 編碼。",
          "3. 在這個 `output/` 資料夾開終端機，執行：", "",
          "```", f"{conn} -1 -f sql/import_csv.psql", "```", "",
          "## 5. 步驟 3：收尾與檢查（SQL Editor）", "",
          "1. SQL Editor → **New query** → 貼上 `sql/finish_import.sql` 的全部內容 → **Run**。",
          "2. 結果表每一列的 `ok` 都應該是 `true`（各表筆數、Identity、Sequence、RLS、索引、限制數量、空字串）。", "",
          "這支腳本會：把空字串存成 NULL（保險用）、把 Identity 改回 `GENERATED ALWAYS`、重設 Identity Sequence、"
          "執行 `ANALYZE`，最後列出檢查結果。其中 SPEC 規定的 Sequence 重設 SQL 是：", "",
          "```sql", *vd.SPEC_SETVAL, "```", "",
          f"原因：CSV 直接寫入了 `store_id`（1~{fmt(rows['06_stores'])}）與 `product_id`（1~{fmt(rows['07_products'])}），"
          "要把序列推到目前最大值，App 之後新增門市或飲品時才不會撞到既有編號。", "",
          "## 6. 有 psql 的話：一行指令完成三個步驟", "",
          "在 `output/` 資料夾執行（`-1` 讓三個檔案在同一個交易：成功就全部完成，失敗就什麼都不留下）：", "",
          "```",
          f"{conn} -v ON_ERROR_STOP=1 -1 -f sql/import_supabase.sql -f sql/import_csv.psql -f sql/finish_import.sql",
          "```", "",
          "最後印出的檢查表 `ok` 欄全部是 `t` 就代表成功。", "",
          "## 7. 資料庫結構的來源與內容", "",
          f"- 來源：`docx/supabase_schema.sql` 是目前 Supabase 資料庫的 pg_dump（PostgreSQL {sf['version']}），"
          "已移除所有資料列；`sql/import_supabase.sql` 由它自動產生。資料庫結構有變動時，重新 dump 並替換這個檔案，"
          "再執行 `python src/build_handoff.py` 即可。",
          f"- 包含：{len(sf['tables'])} 張資料表（欄位順序、型別、DEFAULT、NOT NULL）、{len(sf['checks'])} 個 CHECK、"
          f"{len(sf['pk'])} 個主鍵、{len(sf['unique'])} 個 UNIQUE、{len(sf['fk'])} 個外鍵（含 ON UPDATE／ON DELETE）、"
          f"{len(sf['indexes'])} 個索引（含 pg_trgm 的品名模糊搜尋索引）、2 個 Identity、{len(sf['rls'])} 張表的 RLS"
          "（原資料庫沒有 policy）、資料表權限（API 角色只有 REFERENCES、TRIGGER、TRUNCATE、MAINTAIN），以及函式 "
          + "、".join(f"`{n}`" for n in sf["functions"]) + "。",
          "- `rls_auto_enable()` 是 Supabase「自動啟用 RLS」功能的函式：新專案已經有的話保留原樣，沒有才建立。",
          f"- 沒有搬過來：原資料庫的資料列（資料一律來自 CSV），以及 {sf['default_acl']} 筆 `ALTER DEFAULT PRIVILEGES`"
          "（專案層級設定；`FOR ROLE supabase_admin` 只有 Supabase 平台能改）。",
          "- 步驟 3 完成後，資料表結構與原資料庫相同（本機 PostgreSQL 17 實測：pg_dump 結果與原資料庫逐項一致）。",
          "- Supabase 的 **Advisors** 可能提示 pg_trgm 裝在 public、13 張表啟用 RLS 但沒有 policy、"
          "`increment_store_view` 沒有固定 search_path：原資料庫也是如此，這裡照原樣保留。", "",
          "## 8. Demo 測試帳號", ""]
    L += md_table(["帳號（user_id）", "密碼", "角色", "可以測試的內容"], demo_rows)
    L += ["",
          "- 密碼以 bcrypt（`$2b$10$`）雜湊存在 `users.password_hashed`，登入時用 bcrypt 比對即可。",
          f"- 其餘 {fmt(n_other)} 個模擬帳號的密碼是隨機產生後就丟棄的（共用 50 組 bcrypt hash），無法登入；"
          "測試請用上面 5 個帳號。", "",
          "## 9. 重新匯入或從頭再來", "",
          "⚠️ 以下指令會刪除資料，請確認是這個新專案再執行（SQL Editor 會先跳出確認視窗）。", "",
          "只重新匯入資料（保留結構）：清空 12 張表（`categories` 保留），讓 Identity 回到可寫入編號的狀態，再重做步驟 2、3：", "",
          "```sql", f"TRUNCATE TABLE {trunc_order} RESTART IDENTITY;", *by_default, "```", "",
          "整個重建（刪除結構與資料）後，從步驟 1 開始：", "",
          "```sql", f"DROP TABLE {drop_order};", "DROP FUNCTION public.increment_store_view(integer);", "```", "",
          "若還有其他資料表或 view 依賴這些表，指令會報錯而不會刪除任何東西，請先處理那些物件。", "",
          "## 10. 寫程式時要知道的資料特性", "",
          "- `stores.operating_status` 只有 `OPEN`（營業中）與 `CLOSED`（已歇業），沒有 `BREAK`（資料庫的 CHECK 仍允許 BREAK）；"
          f"CLOSED 門市（{fmt(f['closed'])} 間）的商品 `is_available` 全為 false。",
          f"- `product_ratings.is_deleted = true` 是使用者刪除後保留的評分（{pct(f['deleted'], rows['12_product_ratings'])}）："
          "列表與平均分數請加上 `WHERE is_deleted = false`。",
          f"- `product_ratings.comment` 約 {pct(rows['12_product_ratings'] - f['comment'], rows['12_product_ratings'])} 為 NULL（只評分、不留言）。",
          "- `default_price`、`sell_price` 都是大杯 (L) 價格；台北市／新北市部分門市 +5 元、中南部部分門市 −5 元。",
          "- 權限與原資料庫相同：`anon`、`authenticated`、`service_role` 沒有 SELECT／INSERT／UPDATE／DELETE 權限，"
          "所以 Supabase 的 REST API（supabase-js）讀不到這些表；後端請用資料庫連線字串（`postgres` 帳號）存取。",
          "- 時間欄位都是 `timestamptz`；資料時間截至 2026-12-13 23:59:59（台灣時間）。",
          "- 資料來源、清洗規則與統計見 `DATA_REPORT.md`。", "",
          "## 11. 常見錯誤排除", "",
          "| 訊息 | 原因與處理 |",
          "|---|---|",
          "| `relation \"...\" already exists` | 步驟 1 已經執行過，或這不是新的資料庫；整份腳本已自動回復。要重建請看第 9 節 |",
          "| `duplicate key value violates unique constraint \"categories_pkey\"` | 匯入了 `04_categories.csv`；步驟 1 已建立分類，跳過這個檔案即可 |",
          "| 其他 `duplicate key value violates unique constraint` | 該表已有資料（重複匯入，或匯入中途失敗後重試）；依第 4 節的 TRUNCATE 清空該表再匯入 |",
          "| `violates foreign key constraint` | 匯入順序錯誤；請依步驟 2 的順序 |",
          "| `cannot insert a non-DEFAULT value into column \"store_id\"`（或 `product_id`） | 步驟 3 已執行（Identity 已改回 ALWAYS）"
          "才匯入；先執行第 9 節的兩句 `ALTER TABLE ... SET GENERATED BY DEFAULT;` 再匯入，最後重跑步驟 3 |",
          "| `operator class \"public.gin_trgm_ops\" does not exist` | pg_trgm 先前被裝在其他 schema；到 Database → Extensions 停用 pg_trgm，再重跑步驟 1 |",
          "| 步驟 3 的結果有 `ok = false` | 看 `item` 欄：筆數不符代表該表沒有匯入完整，清空後重新匯入；其他項目不符代表步驟 1 沒有完整執行 |",
          "| `could not open file \"csv/01_cities.csv\"` | psql 不是在 `output/` 資料夾執行；先 `cd` 到 `output/` |",
          "| 連線逾時、`could not translate host name` | 直接連線（db.<project-ref>.supabase.co）只支援 IPv6，請改用 **Session pooler** 連線字串 |",
          "| `password authentication failed` | 資料庫密碼錯誤，或密碼含特殊符號但沒有做 URL 編碼 |",
          "| `COPY FROM not supported with row-level security` | 連線帳號受 RLS 限制；請用 Connect 頁提供的 `postgres` 帳號連線字串 |",
          "| 終端機中文顯示亂碼 | 只是主控台顯示編碼問題，不影響匯入結果；以最後的 `ok` 欄判斷即可 |", ""]
    return "\n".join(L)


def build_report(t: dict, f: dict, rf: dict, cfg: dict, checks: dict, fp: str) -> str:
    rows, role, desc = f["rows"], f["role"], describe(f, rf)
    n_users, n_stores, n_prods = rows["05_users"], rows["06_stores"], rows["07_products"]
    n_sp, n_r, n_f = rows["09_store_products"], rows["12_product_ratings"], rows["11_user_favorites"]
    sc, uc, spc, pop, rc, fc, ic = (cfg[k] for k in ("stores", "users", "store_products", "popularity", "ratings",
                                                     "favorites", "ip_rate_limits"))
    ac, tw = cfg["activity"], cfg["time_weights"]
    kept = sorted(rf["keep"], key=lambda b: -f["brand_stores"][b])
    snap = f"{cfg['snapshot'][:10]} {cfg['snapshot'][11:19]}"
    L = ["# 小糖水系統 — 資料建置報告（DATA_REPORT）", "",
         "> 由 `src/build_handoff.py` 依 `output/csv/`、`data/processed/` 與 `src/config/` 自動統計產生；"
         "報告裡的數字都是從檔案重新計算的，請勿手動修改。資料更新後重跑 `python src/simulate_data.py` 會自動重建本報告。",
         f"> 資料指紋（13 個 CSV 的 SHA-256）：`{fp}`；資料快照時間 {snap}（UTC+8）；平台上線日 "
         f"{cfg['platform_launch'][:10]}；亂數種子 {cfg['seed']}（同一種子重跑會得到完全相同的 CSV）。", "",
         "## 1. 每張表的實際筆數", ""]
    L += md_table(["檔案", "資料表", "筆數", "資料性質", "內容"],
                  [[f"`{n}.csv`", n[3:], fmt(rows[n]), *desc[n]] for n in TABLES]
                  + [["**合計**", "", f"**{fmt(sum(rows.values()))}**", "", ""]])

    # 2. export scope
    src_n = rf["src_n"]
    L += ["", "## 2. 匯出範圍", "",
          f"`data/processed/` 保存第一階段抓到的全部真實資料：{src_n['brands']} 個品牌、{fmt(src_n['stores'])} 間門市、"
          f"{fmt(src_n['products'])} 項飲品。交接包只匯出**同時有門市與飲品**的 {len(kept)} 個品牌，"
          f"以及這些品牌的**全部**門市（{fmt(n_stores)} 間，不抽樣）與全部飲品（{fmt(n_prods)} 項）。"
          f"product_id 依原始順序重新編為 1~{n_prods}，store_id 為 1~{fmt(n_stores)}，"
          "與 `data/processed/` 的對照表在 `data/interim/sim/product_map.csv`、`store_map.csv`。", "",
          "未匯出的品牌（原始資料仍保留在 `data/processed/`）：", ""]
    ex_rows = []
    for b in rf["excluded"]:
        no_drinks = not rf["src_dr"][b]
        frags = [x.strip() for x in rf["bs"].get(b, {}).get("issues", "").split("||") if x.strip()]
        key = "menu" if no_drinks else "store"
        note = "；".join(x for x in frags if key in x.lower()) or "；".join(frags)
        ex_rows.append([b, "有門市、沒有飲品資料" if no_drinks else "有飲品、沒有門市資料",
                        fmt(rf["src_st"][b]), fmt(rf["src_dr"][b]), note])
    L += md_table(["品牌", "原因", "門市", "飲品", "爬蟲紀錄"], ex_rows)
    L += ["", "匯出的品牌：", ""]
    L += md_table(["品牌", "門市", "其中 CLOSED", "飲品", "官網標價飲品", "store_products", "評分", "收藏"],
                  [[b, fmt(f["brand_stores"][b]), fmt(f["brand_closed"][b]), fmt(f["brand_drinks"][b]),
                    fmt(rf["official_brand"][b]), fmt(f["sp_brand"][b]), fmt(f["r_brand"][b]), fmt(f["f_brand"][b])]
                   for b in kept]
                  + [["**合計**", fmt(n_stores), fmt(f["closed"]), fmt(n_prods),
                      fmt(sum(rf["official_brand"].values())), fmt(n_sp), fmt(n_r), fmt(n_f)]])

    # 3. sources
    cr = rf["crawl"]
    L += ["", "## 3. 真實資料來源", "",
          "### 3.1 縣市與行政區", "",
          f"- 內政部國土測繪中心（NLSC）開放 API：`https://api.nlsc.gov.tw/other/ListCounty`（{rows['01_cities']} 縣市）與 "
          f"`https://api.nlsc.gov.tw/other/ListTown1/{{縣市代碼}}`（{rows['02_districts']} 個鄉鎮市區，戶政版）。"
          "縣市與行政區名稱的「臺」一律轉為「台」。", "",
          "### 3.2 品牌、飲品與門市（各品牌官網的靜態 HTML）", ""]
    src_rows = []
    for b in kept:
        r = rf["bs"][b]

        def first(urls: str) -> str:
            u = urls.split()
            return f"{u[0]}（共 {len(u)} 頁）" if len(u) > 1 else (u[0] if u else "—")
        src_rows.append([b, r["homepage"], first(r["menu_sources"]), first(r["store_sources"]),
                         "；".join(x.strip() for x in r["issues"].split("||") if x.strip()) or "—"])
    L += md_table(["品牌", "官網", "菜單來源", "門市來源", "採集限制（爬蟲紀錄）"], src_rows)
    L += ["", "### 3.3 未採用或無法取得的來源", "",
          *rf["unused"],
          "- 另外，第 2 節的 5 個品牌已抓到部分資料，但因為缺門市或缺飲品而不匯出。", "",
          "### 3.4 爬蟲禮儀與請求統計", "",
          f"- 實際對外請求 {fmt(cr['n'])} 次、涵蓋 {cr['domains']} 個網域（{cr['first']} ~ {cr['last']}，UTC+8）；"
          "HTTP 狀態碼 " + "、".join(f"{k}：{v} 次" for k, v in cr["status"].items() if k)
          + f"，另有 {cr['status'].get(0, 0)} 次連線失敗（網域不存在、逾時或 TLS 錯誤）。",
          "- 每次請求間隔隨機 1.5~2.0 秒；先讀 robots.txt，不允許就跳過；User-Agent 標明為課程用途爬蟲；"
          "所有回應（含錯誤）都快取在 `data/raw/`，重跑只讀快取。",
          "- 只解析靜態 HTML 與政府開放資料；不下載圖片、不抓網友評論或個資；會員、登入、AJAX／POST 查詢一律不抓。",
          "- 明細：`logs/crawl_requests.jsonl`（每次請求）、`logs/menu_cleaning.log`、`logs/store_cleaning.log`（清洗紀錄）、"
          "`data/processed/SCRAPE_REPORT.md`（第一階段報告）。"]

    # 4. cleaning
    ev = rf["events"]
    inferred = ev["district_inferred_from_road"] + ev["district_from_store_name"] + ev["resolved_via_note"]
    pm = rf["price_model"]
    ps = rf["price_src"]
    L += ["", "## 4. 清洗規則", "",
          "### 4.1 地址與門市", "",
          "- 縣市與地址一律「臺」→「台」、全形轉半形、去除郵遞區號與空白；舊縣市／鄉鎮名改為現名（例如台北縣板橋市→新北市板橋區）。",
          "- 每間門市都要對齊 `districts` 的（縣市, 行政區）。地址沒寫行政區時，依同縣市同一路段的其他門市推斷"
          "（至少 2 間且全在同一區），或依店名、網頁標題判斷；仍無法判斷就不收錄。",
          "- 同品牌同地址只保留一筆；同品牌同店名（例如多個「站前店」）在店名後加上行政區。",
          "- 官網門市頁標示「整修中」「裝修」的門市設為 `CLOSED`（`CLOSED` 一律表示已歇業）。", "",
          f"匯出的 {len(kept)} 個品牌在官網門市列表上共有 {fmt(rf['raw_rows'])} 筆，處理結果：", ""]
    L += md_table(["處理", "門市數", "說明"], [
        ["海外門市，不收錄", fmt(sum(rf["overseas"].values())), "、".join(f"{b} {n}" for b, n in rf["overseas"].items())],
        ["無法判定行政區，不收錄", fmt(sum(rf["no_district"].values())),
         "、".join(f"{b} {n}" for b, n in rf["no_district"].most_common())],
        ["重複門市合併", fmt(ev["merge_duplicate"]), "同品牌同地址"],
        ["**收錄**", f"**{fmt(n_stores)}**", f"分佈在 {len(f['city_stores'])} 縣市、{f['districts_used']} 個行政區"],
        ["其中：店名加上行政區", fmt(ev["rename_duplicate_name"]), "同品牌重複店名，例如「站前店」→「站前店(大同區)」"],
        ["其中：行政區為推斷", fmt(inferred), f"依同路段 {ev['district_inferred_from_road']}、依店名 "
         f"{ev['district_from_store_name']}、依網頁標題 {ev['resolved_via_note']}"],
        ["其中：整修中／裝修 → CLOSED", fmt(ev["page_status"]), "官網門市頁的標示"]])
    L += ["", "### 4.2 飲品名稱與分類", "",
          "- 品名去除「新品／NEW／限定」等前綴與 (冷)(熱)(L) 等後綴；過濾非飲品（蛋糕、厚片、霜淇淋、茶葉禮盒、周邊、純加料等）；"
          "同品牌重複品項合併。",
          "- 分類只用 SPEC 固定的 5 類，以品名關鍵字為主、官網原始分類為輔，每項飲品 1~2 類：第一類＝含奶→奶類、"
          "否則含水果→果茶、否則為茶→純茶；第二類＝奶＋水果→果茶，或有奶蓋／冬瓜／多多／蜂蜜黑糖／冰沙／複合配料→調飲；"
          "四類都不符才歸「其他」（咖啡、可可、穀物養生、純仙草等）。",
          f"- 結果：{'、'.join(f'{c} {f['cat_use'][c]}' for c in ['純茶', '奶類', '果茶', '調飲', '其他'])}"
          f"（筆數）；{'、'.join(f'{k} 類的飲品 {v} 項' for k, v in f['cats_per'].items())}。", "",
          "### 4.3 價格（一律為大杯 L）", ""]
    L += md_table(["價格來源", "飲品數", "說明"],
                  [[k, fmt(ps.get(k, 0)), PRICE_SOURCE_ZH[k]] for k in PRICE_SOURCE_ZH if ps.get(k)])
    single = [b for b, c in rf["price_src_brand"].items() if c.get("official_single_size")]
    L += ["",
          f"- 官網標價的品牌：{'、'.join(f'{b} {n}' for b, n in rf['official_brand'].most_common())}"
          + (f"（{'、'.join(single)} 全品項只有單一容量）" if single else "") + "；其餘品牌的菜單是圖片或 PDF，沒有文字價格。",
          f"- 價格模型以第一階段全部 {pm['n_printed_L_prices']} 個官網標價擬合（含未匯出的可不可熟成紅茶）："
          f"各類 L 價中位數 {json.dumps(pm['base_L'], ensure_ascii=False)}；加價特徵 "
          f"{json.dumps(pm['addons'], ensure_ascii=False)}；有標價品牌的係數 "
          f"{json.dumps(pm['brand_factor'], ensure_ascii=False)}；平價品牌係數（假設，見 `src/config/price_tiers.json`） "
          f"{json.dumps(pm['tier_factor'], ensure_ascii=False)}。推估價取 5 元整數倍、限制在 25~120 元"
          "（這只是推估的取整方式，不是資料限制：官網標價保留原值，例如拾汣茶屋的 64、69、74 元）；"
          "每筆推估的計算過程記錄在 `data/processed/products_detail.csv` 的 `price_basis` 欄。",
          "- 官網標價超出 20~180 元視為異常，改用推估價。",
          f"- 匯出飲品的價格範圍：最低 {f['price'][0]}、中位數 {fmt(f['price'][1])}、最高 {f['price'][2]} 元。", "",
          "### 4.4 區域限定與季節限定飲品", "",
          f"官網備註標示限定的飲品共 {len(rf['limited'])} 項：區域限定的只上架在該區域的門市；"
          "限定 3~11 月供應的在 12 月資料中 `is_available` 一律為 false。", ""]
    L += md_table(["品牌", "飲品", "區域限定", "季節限定"], [list(x) for x in sorted(rf["limited"])])

    # 5. simulation
    rh = f["score_hist"]
    groups = shares({k: v for k, v in sc["owner_group_sizes"].items()}, " 間")
    L += ["", "## 5. 模擬資料的方法、參數與實際結果", "",
          f"所有參數在 `src/config/simulation.json`，程式為 `src/simulate_data.py`。每個元件使用獨立的亂數串流"
          f"（`numpy` SeedSequence，種子 {cfg['seed']}）。", "",
          "### 5.1 共同設定", "",
          f"- 時間範圍：平台上線 {cfg['platform_launch'][:10]} 至快照 {snap}（UTC+8）；門市、評分、收藏與一般使用者都在上線日之後，"
          f"只有 {fmt(f['owner_prelaunch'][0])} 個店主帳號在上線前預先建立（見 5.3）；所有時間欄位都寫成 ISO-8601 並帶 `+08:00`。",
          f"- 日期權重＝月份季節性（1~12 月 {', '.join(map(str, tw['month']))}，夏季手搖飲旺季）× 週末 {tw['weekend']}；"
          f"註冊時間再乘上 exp(天數 / {tw['signup_growth_days']})（使用者逐月成長）。",
          f"- 區域：{'；'.join(f'{r}＝{'、'.join(cs)}' for r, cs in cfg['regions'].items())}。", "",
          "### 5.2 熱門度模型（評分、收藏、瀏覽數共用）", "",
          f"- 門市熱度＝（品牌門市數 / 各品牌中位數）^{pop['brand_heat_exponent']} × 縣市熱度 × 對數常態雜訊"
          f"（σ = {pop['store_noise_sigma']}），CLOSED 門市再 × {pop['closed_heat_factor']}；依熱度排名給 Zipf–Mandelbrot 權重 "
          f"1 / (名次 + {pop['store_zipf_offset']})^{pop['store_zipf_s']}。縣市熱度："
          f"{'、'.join(f'{c} {v}' for c, v in pop['city_heat'].items())}，其他縣市依區域 "
          f"{'、'.join(f'{r} {v}' for r, v in pop['region_heat'].items())}。",
          f"- 飲品熱度在品牌內排名：品名或備註有「招牌／人氣／推薦／經典」等字 ×3、珍珠／波霸 ×1.6、奶類 ×1.3、果茶 ×1.15、"
          f"其他 ×0.6、限定品 ×0.7，官網排序越前面越高，再乘對數常態雜訊；權重 1 / 名次^{pop['product_zipf_s']}。",
          f"- 飲品品質（平均分數）＝ {rc['quality_base']} + {rc['quality_span']} ×（1 − 品牌內熱門百分位）² + N(0, 0.35)；"
          f"每個品牌約 {rc['dud_share']:.0%} 的非熱門飲品設為「雷品」（品質 {rc['dud_mean']} ± 0.5）。", "",
          "### 5.3 users", "",
          f"- 一般使用者 {fmt(role['normal_user'])} 人（設定值 `normal_users`，含 3 組 Demo），店主 {fmt(role['store_owner'])} 人"
          f"（含 2 組 Demo；店主人數由門市分組決定），合計 {fmt(n_users)} 人。",
          f"- user_id：一般使用者為英文暱稱（例如 {'、'.join(f'`{u}`' for u in f['user_examples'])}），店主為 "
          f"{'、'.join(f'`{u}`' for u in f['owner_examples'])} 這種格式；全部至少 2 個字元。",
          f"- password_hashed：5 組 Demo 帳號各有獨立的 bcrypt hash；其餘帳號從 {uc['hash_pool_size']} 組預先產生的 bcrypt "
          f"（`$2b$`、rounds = {uc['bcrypt_rounds']}）hash 隨機指派，原始密碼隨機產生後丟棄。",
          f"- bind_email：目標 {uc['email_ratio']:.0%} 有值 → 實際 {pct(f['email'], n_users)}；格式為 user_id@網域，網域只用保留給文件範例的 "
          f"{'、'.join(uc['email_domains'])}（RFC 2606）。",
          f"- 登入鎖定：目標 {uc['locked_ratio']:.0%} → 實際 {fmt(f['locked'])} 人（{pct(f['locked'], n_users)}）有 "
          "failed_login_attempts 5~9 與 locked_until（最後一次失敗在快照前 14 天內，鎖 15／30／60 分鐘）。",
          f"- created_at：一般使用者在上線日到快照前一天之間（依 5.1 的日期權重，時段 {hour_mix(uc['signup_hour_mix'])}）；"
          "店主帳號建立在自己第一間門市上架前 1 小時到 21 天，但不早於上線前 14 天（模擬上線前先招募店家）→ "
          f"{fmt(f['owner_prelaunch'][0])} 個店主帳號早於上線日，最早 {f['owner_prelaunch'][1]}。", "",
          "一般使用者（不含 Demo）每季註冊人數：", ""]
    L += md_table(list(f["signup_q"]), [[fmt(v) for v in f["signup_q"].values()]])
    L += ["", "### 5.4 stores（模擬欄位）", "",
          f"- owner_id：同品牌、同縣市的門市分組給同一位店主，每組 {groups}（每位店主 1~3 間）→ 實際 "
          f"{'、'.join(f'{k} 間 {fmt(v)} 人' for k, v in f['per_owner'].items())}。",
          f"- operating_status：目標 CLOSED {sc['closed_ratio']:.1%} → 實際 {fmt(f['closed'])} 間（{pct(f['closed'], n_stores)}），"
          f"包含官網標示整修／裝修的 {ev['page_status']} 間、Demo 店主刻意設定的 1 間，其餘隨機；沒有 BREAK。",
          f"- created_at：{sc['onboarding_share']:.0%} 在上線初期（至 {sc['onboarding_end'][:10]}）集中進駐，其餘在之後到快照前 "
          f"30 天之間；updated_at ≥ created_at，{sc['never_updated_share']:.0%} 的營業中門市從未更新；CLOSED 門市的 updated_at "
          f"就是歇業時間（快照前 {sc['closed_within_days']} 天內），之後不會再有評分或收藏。", "",
          "### 5.5 store_products", "",
          f"- 每間門市上架所屬品牌 {spc['listing_range'][0]:.0%}~{spc['listing_range'][1]:.0%} 的飲品（熱門飲品較常上架；"
          f"區域限定飲品只在該區域上架）→ 實際每店 {f['menu_len'][0]}~{f['menu_len'][2]} 項（中位數 {fmt(f['menu_len'][1])}），"
          f"占品牌菜單 {pct(f['listing'][0])}~{pct(f['listing'][2])}（平均 {pct(f['listing'][1])}）。",
          f"- sell_price：多數等於 default_price；{'、'.join(spc['plus5_cities'])} {spc['plus5_share']:.0%} 的門市 +5 元，"
          f"{'、'.join(spc['minus5_regions'])} {spc['minus5_share']:.0%} 的門市 −5 元 → 實際門市數 "
          f"{'、'.join(f'{k:+d} 元 {fmt(v)} 間' if k else f'原價 {fmt(v)} 間' for k, v in f['offsets'].items())}；"
          f"{pct(f['price_eq'])} 的上架紀錄等於 default_price。",
          f"- is_available：營業中門市目標 {spc['open_available_ratio']:.0%} → 實際 {pct(f['avail_open'])} 為 true；"
          f"CLOSED 門市與 12 月不供應的季節限定飲品一律 false（CLOSED 門市為 true 的筆數：{f['avail_closed']}）。", "",
          "### 5.6 store_monthly_views", "",
          f"- view_count ＝ {cfg['views']['mean_per_store']} × 門市數 × 門市權重占比 × 對數常態雜訊（σ = "
          f"{cfg['views']['noise_sigma']}），CLOSED 再 × {cfg['views']['closed_factor']}；year_month 固定 `{cfg['year_month']}`。",
          f"- 實際：中位數 {fmt(f['views']['median'])}、P90 {fmt(f['views']['p90'])}、最高 {fmt(f['views']['max'])}、"
          f"總計 {fmt(f['views']['total'])}；台北市門市中位數 {fmt(f['views']['taipei'])}、CLOSED 門市中位數 "
          f"{fmt(f['views']['closed'])}。", "",
          "### 5.7 product_ratings", "",
          f"- 筆數：每位一般使用者的評分數 ~ Poisson(λ)，λ ∝ 活躍度（對數常態 σ = {ac['sigma']}）× 2026 年內的註冊時長占比，"
          f"總和調到目標 {fmt(rc['target'])}，每人上限 {ac['max_ratings_per_user']} 筆；Demo 帳號固定筆數 → 實際 {fmt(n_r)} 筆"
          f"{vs_target(n_r, rc['target'], f['r_users'][3] >= ac['max_ratings_per_user'])}；"
          f"來自 {fmt(f['r_users'][0])} 位使用者（每人中位數 {fmt(f['r_users'][1])}、P90 {fmt(f['r_users'][2])}、最多 "
          f"{fmt(f['r_users'][3])}）。",
          f"- 挑門市與飲品：{ac['home_city_share']:.0%} 挑使用者所在縣市的門市、其餘不限縣市，依 5.2 的門市權重；"
          "再依飲品權重挑該店菜單上的飲品；同一使用者不重複評同一門市的同一飲品。",
          f"- 時間：{rc['window_start'][:10]} 之後、晚於使用者註冊與門市建立、早於 CLOSED 門市歇業；日期依 5.1 權重，時段 "
          f"{hour_mix(rc['hour_mix'])} → 實際午餐 11:30–13:30 占 {pct(f['lunch'])}、下午茶 14:30–17:00 占 {pct(f['tea'])}。",
          f"- score ＝ round（飲品品質 ＋ 門市效果 N(0, {rc['store_sd']}) ＋ 使用者偏好 N(0, {rc['user_sd']}) ＋ 雜訊 "
          f"N(0, {rc['noise_sd']})），限制在 1~10 → 實際平均 {f['score_mean']:.2f}，8~10 分 {pct(f['hi8'])}、1~4 分 {pct(f['lo4'])}。",
          f"- comment：目標 {rc['comment_ratio']:.0%}（極端分數 ≤4 或 ≥9 較常留言）→ 實際 {pct(f['comment'], n_r)}，"
          f"{fmt(f['comment_distinct'])} 種不同句子。評論由模板組合，依分數決定語氣，並提到該飲品的特色（茶、奶、水果、珍珠等）"
          "與甜度冰塊；不含任何真實網友評論。",
          f"- is_edited：目標 {rc['edited_ratio']:.0%}（有留言的較常編輯）→ 實際 {pct(f['edited'], n_r)}；is_deleted：目標 "
          f"{rc['deleted_ratio']:.0%}（低分較常刪除）→ 實際 {pct(f['deleted'], n_r)}。",
          f"- 長尾：前 10% 的門市拿到 {pct(f['r_top10'])} 的評分；每店平均 {f['r_store'][0]:.1f} 筆、中位數 "
          f"{fmt(f['r_store'][1])}、最多 {fmt(f['r_store'][2])}；沒有評分的門市 {f['r_store'][3]} 間、沒有評分的飲品 "
          f"{f['unrated_drinks']} 項。", "",
          "分數分佈：", ""]
    L += md_table(["分數", *rh], [["筆數", *(fmt(v) for v in rh.values())],
                                  ["占比", *(pct(v, n_r) for v in rh.values())]])
    L += ["", "每月評分數（2026 年；12 月只到 13 日）：", ""]
    L += md_table(["月份", *(m[5:] for m in f["r_month"])], [["評分數", *(fmt(v) for v in f["r_month"].values())]])
    L += ["", "評論範例（模板產生）：", ""]
    L += md_table(["語氣", "分數", "品牌", "飲品", "評論"], [list(x) for x in f["comment_examples"]])
    L += ["", "### 5.8 user_favorites", "",
          f"- 筆數：每位一般使用者的收藏數 ~ Poisson(λ)，λ ∝ 活躍度^0.8 × 對數常態雜訊 × 註冊時長占比，總和調到目標 "
          f"{fmt(fc['target'])}，每人上限 {ac['max_favorites_per_user']} → 實際 {fmt(n_f)} 筆"
          f"{vs_target(n_f, fc['target'], f['f_users'][2] >= ac['max_favorites_per_user'])}；{fmt(f['f_users'][0])} 位使用者"
          f"（每人中位數 {fmt(f['f_users'][1])}、最多 {fmt(f['f_users'][2])}）。",
          f"- 來源：每人約 {fc['from_high_ratings_share']:.0%} 的收藏取自自己 8 分以上且未刪除的評分（收藏時間＝評分後 0~20 天），"
          f"其餘用與評分相同的門市／飲品抽樣 → 實際有 {fmt(f['f_high'])} 筆收藏對應到同一使用者 8 分以上的評分。",
          f"- 時間：上線日之後、晚於使用者註冊與門市建立、早於 CLOSED 門市歇業；時段 {hour_mix(fc['hour_mix'])}。",
          f"- 長尾：前 10% 的飲品拿到 {pct(f['f_top10'])} 的收藏。", "",
          "### 5.9 ip_rate_limits", "",
          f"- {fmt(rows['13_ip_rate_limits'])} 個 IPv4 位址，只取自保留給文件與測試的位址段（RFC 5737、RFC 2544），不會出現真實使用者 IP："
          f"{'、'.join(f'{k} {v} 個' for k, v in f['ip']['by_net'].items())}。",
          f"- last_attempt_at 在快照前 {ic['window_days']} 天內；目標 {ic['banned_share']:.0%} 已封鎖 → 實際 "
          f"{f['ip']['banned']} 個封鎖（failed_attempts {f['ip']['fail_ban'][0]}~{f['ip']['fail_ban'][2]}，中位數 "
          f"{fmt(f['ip']['fail_ban'][1])}；banned_until＝最後一次嘗試後 "
          f"{'、'.join(f'{int(k) // 60} 小時' if int(k) >= 60 else f'{k} 分鐘' for k in ic['ban_minutes'])}）；"
          f"未封鎖的 failed_attempts 1~4（{'、'.join(f'{k} 次 {v} 個' for k, v in f['ip']['fail_ok'].items())}），"
          "banned_until 為 NULL。"]

    # 6. validation
    s1 = checks["stage1"]
    sec = checks["sections"]
    L += ["", "## 6. 資料驗證（`python src/validate_data.py`）", "",
          "產生本報告前已自動執行下列檢查，全部通過：", "",
          f"- 第一階段（`data/processed/` 的真實資料，`src/check_processed.py`）：{s1[0]}/{s1[1]} 項通過。" if s1 else
          "- 第一階段（`data/processed/` 的真實資料）：全部通過。",
          f"- 第二階段（13 張 CSV）：{checks['stage2']}/{checks['stage2']} 項通過：", ""]
    L += md_table(["類別", "項數", "檢查內容"], [
        ["[format]", sec["format"], "13 個檔案都存在、UTF-8 無 BOM、沒有「臺」、欄位名稱與順序符合 SPEC、每列欄位數正確"],
        ["[db]", sec["db"], "逐條套用資料庫匯出的 NOT NULL／CHECK（`docx/message.txt`）與全部外鍵（`docx/FK.txt`，含複合外鍵）、"
                            "主鍵、欄位型別；並依資料庫的 pg_dump（`docx/supabase_schema.sql`）檢查欄位順序、varchar 長度、"
                            "NOT NULL 與全部 UNIQUE，以及上述 CHECK／外鍵清單與資料庫完全一致"],
        ["[rule]", sec["rule"], "CLAUDE.md 鐵律：只有 OPEN／CLOSED、year_month = 2026-12、固定 5 分類、bcrypt `$2b$`、"
                                "店主角色、門市與飲品品牌一致、價格為正整數"],
        ["[spec]", sec["spec"], "SPEC 規格：匯出範圍（與 `data/processed/` 比對）、筆數下限、各項比例與分佈、時間先後、Demo 帳號可登入"]])
    L += ["", "`validate_data.py` 另外會檢查本報告、README 與三個 SQL 檔是否和目前的 CSV 與資料庫結構一致（[handoff]）。"]

    # 7. limitations
    n_est = ps.get("estimated_model", 0) + ps.get("estimated_from_M", 0)
    small = [b for b in kept if f["brand_drinks"][b] <= 21]
    L += ["", "## 7. 已知限制", "",
          f"- **價格多為推估**：{fmt(n_prods)} 項飲品中有 {fmt(n_est)} 項（{pct(n_est, n_prods)}）的官網沒有文字價格，"
          "default_price 是價格模型的推估值；sell_price 的區域價差（±5 元）也是模擬的。",
          f"- **部分品牌菜單不完整**：{'、'.join(f'{b} {f['brand_drinks'][b]} 項' for b in small)}"
          "（官網只有部分飲品是文字，其餘是圖片或由 JavaScript 載入），這些品牌門市的菜單較短。",
          f"- **未涵蓋的品牌**：茶湯會（菜單只有圖片）以及可不可熟成紅茶、大苑子、日出茶太、八曜和茶（抓不到門市）不在交接包中；"
          "50嵐、CoCo都可、得正等官網無法靜態取得；鮮茶道、Mr. Wish 因 robots.txt 不採用（見第 3.3 節）。",
          f"- **行為資料皆為模擬**：users、評分、收藏、瀏覽數、IP 紀錄，以及門市的店主、營業狀態與時間都是依第 5 節的分佈產生，"
          "不代表真實消費者行為；評論是模板組合，少數評論提到的甜度（例如「微糖」）可能不是該飲品實際提供的選項。",
          f"- **門市資料的時效**：門市清單是 {cr['first'][:10]} 從官網抓取的快照；{inferred} 間門市的行政區為推斷，"
          f"{fmt(sum(rf['no_district'].values()))} 間無法判定行政區的國內門市未收錄。",
          f"- **品牌集中**：清心福全有 {fmt(f['brand_stores']['清心福全'])} 間門市，占 store_products 的 "
          f"{pct(f['sp_brand']['清心福全'], n_sp)}、評分的 {pct(f['r_brand']['清心福全'], n_r)}；做跨品牌比較時請留意。"]

    # 8. reproduce
    L += ["", "## 8. 重現方式", "",
          "```",
          "python src/run_stage1.py --no-crawl   # 第一階段：只讀 data/raw/ 的快取，重建 data/processed/",
          "python src/simulate_data.py           # 第二階段：產生 output/csv/，並自動重建三個 SQL 檔、README 與本報告",
          "python src/validate_data.py           # 驗證：必須 100% PASS",
          "```", ""]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------------ main
def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    checks = run_checks()
    if checks is None:
        return 1
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["accounts"]
    t = {n: read_csv(CSV_DIR / f"{n}.csv") for n in TABLES}
    f, rf, sf = facts(t, cfg), real_facts(t), schema_facts()
    fp = vd.csv_fingerprint(CSV_DIR)
    write(SCHEMA_SQL_PATH, build_schema_sql(sf, fp))
    write(CSV_SQL_PATH, build_csv_psql(f, fp))
    write(FINISH_SQL_PATH, build_finish_sql(sf, t, f, fp))
    write(README_PATH, build_readme(t, f, rf, sf, demo, fp))
    write(REPORT_PATH, build_report(t, f, rf, cfg, checks, fp))
    for p in (SCHEMA_SQL_PATH, CSV_SQL_PATH, FINISH_SQL_PATH, README_PATH, REPORT_PATH):
        print(f"wrote {p.relative_to(OUTPUT_DIR.parent)}  ({len(p.read_text(encoding='utf-8').splitlines())} lines)")
    print(f"CSV fingerprint {fp}; checks: stage 1 {checks['stage1']}, stage 2 {checks['stage2']} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
