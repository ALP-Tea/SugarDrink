"""Probe candidate menu / store sources before writing any parser.

For every brand in src/config/brand_candidates.json:
  1. fetch candidate homepages (first 2xx wins) through the cached PoliteFetcher;
  2. discover same-site links whose text / href looks like a MENU or STORE page;
  3. fetch the best few of them and score each page:
       price_hits   ($45, 45元, NT$45 ...)        -> menu with prices in plain text?
       size_hits    (M / L / 中杯 / 大杯)
       drink_hits   (紅茶 / 奶茶 / 珍珠 ...)
       address_hits (XX市XX區XX路 ...)            -> store list in plain text?
       spa_hint     (empty body + JS app shell)   -> needs JS -> not statically parsable
Writes data/interim/probe/probe_results.json and logs/probe_report.md.

Usage: python src/probe_sources.py [brand ...]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from common.http_client import PoliteFetcher
from common.paths import INTERIM_DIR, LOG_DIR, SRC_DIR
from common.textnorm import clean_text, tai

PRICE_RE = re.compile(r"(?:NT\$|\$|＄)\s?\d{2,3}(?!\d)|(?<!\d)\d{2,3}\s?元")
SIZE_RE = re.compile(r"(?<![A-Za-z])(?:M|L|XL)(?![A-Za-z])|中杯|大杯|瓶裝")
DRINK_RE = re.compile(r"紅茶|綠茶|青茶|烏龍|奶茶|鮮奶|拿鐵|珍珠|波霸|多多|檸檬|冬瓜|奶蓋|四季春|鐵觀音")
ADDR_RE = re.compile(r"[一-鿿]{2}[市縣][一-鿿]{1,3}[區鄉鎮市][一-鿿\d]{1,12}?(?:路|街|大道)")
MENU_KW = re.compile(r"菜單|menu|飲品|產品|商品|品項|product|drink|tea", re.I)
STORE_KW = re.compile(r"門市|店舖|店鋪|據點|分店|門店|店家|store|shop|location", re.I)
SPA_MARKERS = ("__NEXT_DATA__", "window.__NUXT__", 'id="app"', "id='app'", 'id="root"', "ng-app",
               "enable JavaScript", "啟用 JavaScript", "啟用JavaScript")


def page_metrics(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = clean_text(soup.title.get_text()) if soup.title else ""
    raw_has_spa = [m for m in SPA_MARKERS if m in html]
    for t in soup(["script", "style", "noscript", "template"]):
        t.decompose()
    text = clean_text(soup.get_text(" "))
    return {
        "title": title[:80],
        "text_len": len(text),
        "price_hits": len(PRICE_RE.findall(text)),
        "size_hits": len(SIZE_RE.findall(text)),
        "drink_hits": len(DRINK_RE.findall(text)),
        "address_hits": len(ADDR_RE.findall(tai(text))),
        "spa_hint": bool(raw_has_spa) and len(text) < 1500,
        "spa_markers": raw_has_spa,
    }


def _same_site(a: str, b: str) -> bool:
    ha, hb = urlsplit(a).netloc.lower(), urlsplit(b).netloc.lower()
    strip = lambda h: h[4:] if h.startswith("www.") else h  # noqa: E731
    return strip(ha) == strip(hb) or strip(ha).endswith("." + strip(hb)) or strip(hb).endswith("." + strip(ha))


def discover_links(html: str, base_url: str) -> dict[str, list[dict]]:
    soup = BeautifulSoup(html, "lxml")
    found: dict[str, dict[str, dict]] = {"menu": {}, "store": {}}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        url = urljoin(base_url, href).split("#")[0]
        if not url.startswith("http") or not _same_site(url, base_url):
            continue
        text = clean_text(a.get_text(" "))[:40]
        blob = f"{text} {href}"
        for kind, kw in (("menu", MENU_KW), ("store", STORE_KW)):
            if kw.search(blob):
                # score: keyword in visible text beats keyword only in href; shorter text = nav item
                score = (2 if kw.search(text) else 1) + (1 if len(text) <= 8 else 0)
                prev = found[kind].get(url)
                if prev is None or score > prev["score"]:
                    found[kind][url] = {"url": url, "text": text, "score": score}
    return {k: sorted(v.values(), key=lambda d: -d["score"]) for k, v in found.items()}


def probe_brand(fetcher: PoliteFetcher, brand: str, homepages: list[str], max_links: int = 3) -> dict:
    result: dict = {"brand": brand, "homepage": None, "attempts": [], "menu_links": [], "store_links": [],
                    "pages": []}
    home_html, home_url = None, None
    for url in homepages:
        res = fetcher.fetch(url)
        attempt = {"url": url, "status": res.status, "final_url": res.final_url, "error": res.error[:160]}
        result["attempts"].append(attempt)
        if res.ok and "html" in (res.content_type or "html"):
            home_html, home_url = res.text, res.final_url
            result["homepage"] = {**attempt, **page_metrics(home_html)}
            break
    if home_html is None:
        return result
    links = discover_links(home_html, home_url)
    result["menu_links"], result["store_links"] = links["menu"][:12], links["store"][:12]
    for kind in ("menu", "store"):
        for link in links[kind][:max_links]:
            res = fetcher.fetch(link["url"])
            page = {"kind": kind, "url": link["url"], "link_text": link["text"], "status": res.status,
                    "error": res.error[:160]}
            if res.ok:
                page.update(page_metrics(res.text))
            result["pages"].append(page)
    return result


def write_report(results: dict, path: Path) -> None:
    lines = ["# 來源探測報告 (probe_sources.py)", "",
             "| 品牌 | 首頁狀態 | 首頁 | 菜單候選(價格/尺寸/飲品) | 門市候選(地址數) | SPA |",
             "|---|---|---|---|---|---|"]
    for brand, r in results.items():
        hp = r.get("homepage")
        if not hp:
            errs = "; ".join(f"{a['status']}" + (f" {a['error'][:40]}" if a["error"] else "") for a in r["attempts"])
            lines.append(f"| {brand} | FAIL | {errs} | | | |")
            continue
        menus = [p for p in r["pages"] if p["kind"] == "menu"]
        stores = [p for p in r["pages"] if p["kind"] == "store"]
        m_txt = "<br>".join(f"{p['url']} ({p.get('price_hits', '-')}/{p.get('size_hits', '-')}/{p.get('drink_hits', '-')}) [{p['status']}]" for p in menus) or "-"
        s_txt = "<br>".join(f"{p['url']} ({p.get('address_hits', '-')}) [{p['status']}]" for p in stores) or "-"
        spa = "Y" if hp.get("spa_hint") or any(p.get("spa_hint") for p in r["pages"]) else ""
        lines.append(f"| {brand} | {hp['status']} | {hp['final_url']} | {m_txt} | {s_txt} | {spa} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    cfg = json.loads((SRC_DIR / "config" / "brand_candidates.json").read_text(encoding="utf-8"))
    targets = {**cfg["aggregators"], **cfg["brands"]}
    if argv:
        targets = {k: v for k, v in targets.items() if k in argv}
    out_dir = INTERIM_DIR / "probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "probe_results.json"
    results = json.loads(out_json.read_text(encoding="utf-8")) if out_json.exists() else {}
    fetcher = PoliteFetcher(namespace="probe")
    for brand, homepages in targets.items():
        r = probe_brand(fetcher, brand, homepages)
        results[brand] = r
        hp = r["homepage"]
        print(f"{brand}: home={'OK ' + hp['final_url'] if hp else 'FAIL'} "
              f"menu_links={len(r['menu_links'])} store_links={len(r['store_links'])}", flush=True)
        out_json.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    write_report(results, LOG_DIR / "probe_report.md")
    print(f"done; network={fetcher.stats['network']} cache_hit={fetcher.stats['cache_hit']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
