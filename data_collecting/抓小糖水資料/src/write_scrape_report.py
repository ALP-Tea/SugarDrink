"""Write data/processed/SCRAPE_REPORT.md: what was actually collected, from where, and what was not.

Reads the processed tables, data/interim/summaries/*.json, data/interim/probe/probe_results.json,
src/config/brand_candidates.json, data/processed/{menu,store}_stats.json and logs/crawl_requests.jsonl.
Run after build_regions.py, run_scrapers.py, build_menu_tables.py and build_store_table.py.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse

from common.io_utils import read_csv
from common.paths import INTERIM_DIR, LOG_DIR, PROCESSED_DIR, SRC_DIR
from common.sources import exclusion_reason

TW = timezone(timedelta(hours=8))
PRICE_SOURCE_ZH = {
    "official_L": "官網文字標示的大杯 (L) 價（有分區時取北部）",
    "official_single_size": "官網只標一種容量的價格（單一尺寸品牌／品項）",
    "estimated_from_M": "官網只標中杯 (M)：M + 該品牌 L−M 價差中位數",
    "estimated_model": "官網無文字價格：以全部已標價品項擬合的分類價格模型推估",
}


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def md_table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "／").replace("\n", " ") for c in r) + " |" for r in rows]
    return out


def short_reason(err: str) -> str:
    e = err or ""
    if "SSL" in e or "TLS" in e or "tlsv1" in e:
        return "TLS/SSL 連線失敗"
    if "Timeout" in e:
        return "連線逾時"
    if "NameResolution" in e or "getaddrinfo" in e or "Failed to resolve" in e:
        return "網域不存在"
    if "ConnectionError" in e or "Connection" in e:
        return "連線失敗"
    return e[:60]


def main() -> int:
    t = {n: read_csv(PROCESSED_DIR / f"{n}.csv") for n in
         ("cities", "districts", "brands", "categories", "products", "product_categories", "stores")}
    detail = read_csv(PROCESSED_DIR / "products_detail.csv")
    unresolved = read_csv(PROCESSED_DIR / "stores_unresolved.csv")
    menu_stats = load_json(PROCESSED_DIR / "menu_stats.json")
    store_stats = load_json(PROCESSED_DIR / "store_stats.json")
    cfg = load_json(SRC_DIR / "config" / "brand_candidates.json")
    probe = load_json(INTERIM_DIR / "probe" / "probe_results.json")
    summaries = {s["brand_name"]: s for s in
                 (json.loads(f.read_text(encoding="utf-8")) for f in sorted((INTERIM_DIR / "summaries").glob("*.json")))}

    reqs = []
    req_file = LOG_DIR / "crawl_requests.jsonl"
    if req_file.exists():
        reqs = [json.loads(line) for line in req_file.read_text(encoding="utf-8").splitlines() if line.strip()]

    price_src = Counter(r["price_source"] for r in detail)
    overseas = sum("overseas" in r["reason"] for r in unresolved)
    brands = [r["brand_name"] for r in t["brands"]]
    store_count = Counter(r["brand_name"] for r in t["stores"])
    prod_count = Counter(r["brand_name"] for r in detail)
    printed = Counter(r["brand_name"] for r in detail if r["price_source"].startswith("official"))

    L: list[str] = []
    now = datetime.now(TW).strftime("%Y-%m-%d %H:%M")
    L += [f"# 小糖水 — 真實資料採集報告（第一階段：靜態採集）", "", f"產生時間：{now}（UTC+8）", ""]
    L += ["## 1. 總覽", ""]
    L += md_table(["資料表（data/processed/）", "筆數", "來源／說明"], [
        ["cities.csv", len(t["cities"]), "內政部國土測繪中心 NLSC 開放 API `ListCounty`（臺→台）"],
        ["districts.csv", len(t["districts"]), "NLSC 開放 API `ListTown1/{縣市代碼}`（戶政版，新竹市、嘉義市含東/北/香山區、東/西區）"],
        ["brands.csv", len(t["brands"]), "官網可靜態取得菜單或門市的品牌"],
        ["categories.csv", len(t["categories"]), "SPEC 固定的 5 類：純茶、奶類、果茶、調飲、其他"],
        ["products.csv", len(t["products"]), "；".join(f"{k} {v}" for k, v in sorted(price_src.items()))],
        ["product_categories.csv", len(t["product_categories"]), "規則式分類，每品項 1~2 類"],
        ["stores.csv", len(t["stores"]),
         f"官網門市列表原始 {store_stats.get('raw_rows', '?')} 筆 → 海外 {overseas} 筆、無法對齊行政區 "
         f"{len(unresolved) - overseas} 筆（見 stores_unresolved.csv）、重複合併 {store_stats.get('merged_duplicates', 0)} 筆"],
    ])
    L += ["", "## 2. 各品牌實際取得筆數", ""]
    rows = []
    for b in brands:
        s = summaries.get(b, {})
        host = urlparse(s.get("homepage", "")).netloc
        rows.append([b, host, prod_count.get(b, 0), printed.get(b, 0), store_count.get(b, 0),
                     "；".join(s.get("issues", []))[:160]])
    rows.append(["**合計**", "", sum(prod_count.values()), sum(printed.values()), sum(store_count.values()), ""])
    L += md_table(["品牌", "官網", "飲品", "官網文字價格", "門市", "備註（爬蟲記錄的限制）"], rows)

    L += ["", "## 3. 未採用或無法取得的來源", ""]
    for host, why in cfg.get("excluded_sources", {}).items():
        L.append(f"- **{host}**：{why}")
    for b in cfg.get("brands", {}):
        if b in brands:
            continue
        s = summaries.get(b)
        if s and exclusion_reason(s):
            L.append(f"- **{b}**：已抓取（快取保留）但未採用 — {exclusion_reason(s)}")
            continue
        if s:
            L.append(f"- **{b}**：爬蟲已執行但沒有可用資料（{'；'.join(s.get('issues', [])) or '無'}）")
            continue
        p = probe.get(b, {})
        attempts = p.get("attempts", [])
        if not attempts:
            L.append(f"- **{b}**：找不到官方網站")
        elif p.get("homepage"):
            hp = p["homepage"]
            hp = hp.get("final_url") or hp.get("url") if isinstance(hp, dict) else hp
            L.append(f"- **{b}**：官網可連線（{hp}），但菜單／門市沒有可用的靜態 HTML"
                     "（JS 動態載入、圖片菜單或 AJAX 查詢），未抓取")
        else:
            def why_one(a: dict) -> str:
                st = a.get("status")
                if st == -1:
                    return "robots.txt 不允許"
                return f"HTTP {st}" if st else short_reason(a.get("error", ""))
            why = "；".join(sorted({f"{urlparse(a['url']).netloc} {why_one(a)}" for a in attempts}))
            L.append(f"- **{b}**：官網無法取得（{why}）")

    L += ["", "## 4. 價格口徑（products.default_price＝大杯 L）", ""]
    for k, v in PRICE_SOURCE_ZH.items():
        L.append(f"- `{k}`（{price_src.get(k, 0)} 項）：{v}")
    pm = menu_stats.get("price_model", {})
    if pm:
        L += ["", f"價格模型（擬合自 {pm.get('n_printed_L_prices', 0)} 個官網標價）：",
              f"- 各價格分組（tea 純茶／milk 奶／fruit 果茶與調味茶／coffee 咖啡可可／herbal 無咖啡因）L 價中位數：{json.dumps(pm.get('base_L', {}), ensure_ascii=False)}",
              f"- 加價特徵：{json.dumps(pm.get('addons', {}), ensure_ascii=False)}",
              f"- 品牌係數（有標價品牌）：{json.dumps(pm.get('brand_factor', {}), ensure_ascii=False)}",
              f"- 平價品牌係數（假設，見 src/config/price_tiers.json）：{json.dumps(pm.get('tier_factor', {}), ensure_ascii=False)}",
              "- 取 5 的倍數，限制在 25~120；每一筆推估都記錄在 logs/menu_cleaning.log 與 products_detail.csv 的 price_basis。"]

    L += ["", "## 5. 清洗規則", "",
          "- 縣市與地址一律「臺」→「台」、全形轉半形、去除郵遞區號與空白；舊縣市／鄉鎮名改為現名（台北縣板橋市→新北市板橋區）。",
          "- 門市地址需能對齊 districts.csv 的 (縣市, 行政區)；只有縣市沒有區時，以同城市同路段（含段）至少 2 間其他門市且全在同一區時推斷，否則列入 stores_unresolved.csv。",
          "- 同品牌同地址只保留一筆；同品牌同店名（如多個「站前店」）在店名後加上行政區。",
          "- 品名去除「新品／NEW／限定」等前綴與 (冷)(熱)(L) 等後綴；過濾非飲品（蛋糕、厚片、茶葉禮盒、周邊等）與重複品項（合併分類與價格）。",
          "- 分類：依 SPEC 固定的 5 類（純茶、奶類、果茶、調飲、其他），以品名關鍵字為主、官網原始分類為輔；第一類＝含奶→奶類、否則含水果→果茶、否則茶→純茶；"
          "第二類＝奶＋水果→果茶，或具奶蓋／冬瓜／多多／蜂蜜黑糖／冰沙／複合配料等特徵→調飲；四類皆不符才歸「其他」（咖啡、可可、穀物養生茶、純仙草等）。",
          "- 官網標價超出 20~180 視為異常，記錄後改用推估。"]

    net = [r for r in reqs if r.get("status") is not None]
    hosts = Counter(urlparse(r["url"]).netloc for r in net)
    status = Counter(r.get("status") for r in net)
    L += ["", "## 6. 爬蟲禮儀與請求統計", "",
          f"- 實際對外請求 {len(net)} 次，涵蓋 {len(hosts)} 個網域；HTTP 狀態分佈：{dict(sorted(status.items(), key=lambda kv: str(kv[0])))}"
          "（0 = 連線失敗）。",
          "- 每次請求間隔隨機 1.5~2.0 秒；先讀 robots.txt（不允許即跳過）；User-Agent 標明課程用途爬蟲；"
          "所有回應（含錯誤）快取於 data/raw/，重跑只讀快取。",
          "- 只解析靜態 HTML 與政府開放資料；不下載圖片、不抓網友評論或個資；會員、登入、AJAX/POST 門市查詢一律不抓。",
          "- 請求明細：logs/crawl_requests.jsonl；清洗明細：logs/menu_cleaning.log、logs/store_cleaning.log。"]
    out = PROCESSED_DIR / "SCRAPE_REPORT.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
