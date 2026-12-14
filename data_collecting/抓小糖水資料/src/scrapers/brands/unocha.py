"""烏弄 UNOCHA 烏弄原茶 (unocha.com.tw) -- official PHP site rendered with petite-vue.

The visible markup is a template ({{p.title}} ...); the facts are printed server-side as
JavaScript object literals inside `v-scope="{...}"` attributes of the same static HTML
page (no XHR / API involved), so they are read from those attributes:

Menu: drinks.php
      * the 台灣原茶 block: posts = [{title, note, m1, l1, m2, l2, m3, l3, m4, l4}, ...]
      * section#drinkWrap: posts = [{catCh: <series>, drinks: [{title, note, m1, l1, ...}]}]
        (a second, identical copy exists for the mobile layout -> deduped)
      Price columns per region: 1 = 北 (shown by the default page), 2 = 中 (?p=1),
      3 = 南 (?p=2), 4 = 離 (?p=3); 0 = not sold in that region ("無價格即該區無供應").
      The 北 column (m1 / l1) is used; M = 中杯, L = 大杯. The "加朵朵奶霜" row of the
      台灣原茶 block is a +25 topping, not a drink, and toppings (NT.10 珍珠 ...) are skipped.
Stores: store.php -- allstores = [region][city]{stores: [{title, address, phone, link}]};
      city labels (花蓮, 台北, ...) come from the city-slider v-scope block, same nesting.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
BASE = "https://unocha.com.tw/"
REGION_COLS = (("1", "北"), ("2", "中"), ("3", "南"), ("4", "離"))
CITY_FULL = {  # short labels used on store.php -> full city / county names (hint only)
    "台北": "台北市", "新北": "新北市", "桃園": "桃園市", "台中": "台中市", "台南": "台南市",
    "高雄": "高雄市", "基隆": "基隆市", "宜蘭": "宜蘭縣", "花蓮": "花蓮縣", "台東": "台東縣",
    "苗栗": "苗栗縣", "南投": "南投縣", "彰化": "彰化縣", "雲林": "雲林縣", "屏東": "屏東縣",
    "澎湖": "澎湖縣", "金門": "金門縣", "連江": "連江縣",
    # 新竹 / 嘉義 are ambiguous (市 vs 縣) -> no hint; the printed address decides
}
NOTE_RE = re.compile(r"\(([^()]*限定)\)|(限定[^｜|]*供應)")
NAME_STATUS_RE = re.compile(r"^(.*?店)\s*[(（]([^()（）]*)[)）]\s*$")


def js_literal_to_json(src: str) -> str:
    """Convert a JS object/array literal (unquoted keys, '...' / `...` strings, trailing
    commas, HTML comments, bare identifiers) into JSON text."""
    src = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    out: list[str] = []
    i, n = 0, len(src)

    def drop_trailing_comma():
        k = len(out) - 1
        while k >= 0 and out[k].isspace():
            k -= 1
        if k >= 0 and out[k] == ",":
            del out[k]

    while i < n:
        c = src[i]
        if c in "'\"`":
            j, buf = i + 1, []
            while j < n and src[j] != c:
                if src[j] == "\\" and j + 1 < n:
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(src[j + 1], src[j + 1]))
                    j += 2
                    continue
                buf.append(src[j])
                j += 1
            out.append(json.dumps("".join(buf), ensure_ascii=False))
            i = j + 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i)
            i = n if j < 0 else j + 2
            continue
        if c.isalpha() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            word, k = src[i:j], j
            while k < n and src[k].isspace():
                k += 1
            if k < n and src[k] == ":":
                out.append(json.dumps(word))
            elif word in ("true", "false", "null"):
                out.append(word)
            else:
                out.append("null")  # reference to a template variable, e.g. `citys: p`
            i = j
            continue
        if c in "}]":
            drop_trailing_comma()
        out.append(c)
        i += 1
    return "".join(out)


def parse_scope(text: str):
    try:
        return json.loads(js_literal_to_json(text))
    except json.JSONDecodeError:
        return None


def to_int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


class Unocha(BrandScraper):
    brand_name = "烏弄"
    slug = "unocha"
    homepage = BASE

    def get(self, url, *, kind="", **kw):
        """Source policy: a host whose robots.txt fully disallows an Anthropic AI agent (ClaudeBot,
        anthropic-ai, Claude-Web, Claude-User, Claude-SearchBot) gets no further requests; only
        pages that are already cached are used."""
        self.fetcher.allowed(url)  # cache-first: makes sure the host's robots.txt is cached
        if ai_blocked_agents(urlsplit(url).netloc):
            if AI_POLICY_ISSUE not in self.result.issues:
                self.issue(AI_POLICY_ISSUE)
            f, params = self.fetcher, kw.get("params")
            if not any(f._load_cached(f._stem(ns, "GET", url, params, None), url)
                       for ns in (f.namespace, *f.fallback_namespaces)):
                return None, FetchResult(url, url, -1, "", b"", False, None, AI_POLICY_ISSUE)
        return super().get(url, kind=kind, **kw)

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = BASE + "drinks.php"
        soup, _ = self.get(url, kind="menu")
        if soup is None:
            return
        scopes = [d for d in (parse_scope(el["v-scope"]) for el in soup.select("[v-scope]")) if isinstance(d, dict)]
        # category of the block anchored at #drink-0 (台灣原茶) from the category navigation list
        first_cat = ""
        for d in scopes:
            for p in d.get("posts") or []:
                if isinstance(p, dict) and p.get("goto") == "#drink-0" and p.get("title"):
                    first_cat = p["title"]
                    break
            if first_cat:
                break
        seen: set[str] = set()
        for d in scopes:
            posts = [p for p in d.get("posts") or [] if isinstance(p, dict)]
            if posts and all("drinks" in p for p in posts):
                for cat in posts:
                    for drink in cat.get("drinks") or []:
                        self._add_drink(drink, cat.get("catCh", ""), url, seen)
            elif posts and any("l1" in p for p in posts):
                for drink in posts:
                    self._add_drink(drink, first_cat or "台灣原茶", url, seen)
        if not self.result.menu:
            self.issue("no drinks parsed from drinks.php v-scope data")

    def _add_drink(self, drink: dict, category: str, url: str, seen: set[str]) -> None:
        title = (drink.get("title") or "").strip()
        if not title or title in seen:
            return
        if title.startswith("加"):  # "加朵朵奶霜" = +25 topping row, not a drink
            return
        seen.add(title)
        region, pm, pl = "", 0, 0
        for col, label in REGION_COLS:  # 北 first; fall back only when not sold in 北
            pm, pl = to_int(drink.get("m" + col)), to_int(drink.get("l" + col))
            if pm or pl:
                region = label
                break
        notes = [m.group(1) or m.group(2) for m in NOTE_RE.finditer(drink.get("note") or "")]
        if region and region != "北":
            notes.append(f"not sold in 北區; used {region}區 price")
        if not region:
            notes.append("no price printed for any region")
        self.add_item(
            title, raw_category=category,
            price_m=pm or None, price_l=pl or None,
            sizes="M/L" if pm and pl else ("L" if pl else ("M" if pm else "")),
            price_region=f"{region}區" if region else "", note="; ".join(notes), source_url=url,
        )

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        url = BASE + "store.php"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        allstores, city_labels = None, None
        for el in soup.select("[v-scope]"):
            d = parse_scope(el["v-scope"])
            if not isinstance(d, dict):
                continue
            if isinstance(d.get("allstores"), list):
                allstores = d["allstores"]
            posts = d.get("posts")
            if isinstance(posts, list) and posts and all(isinstance(g, list) for g in posts):
                city_labels = posts
        if allstores is None:
            self.issue("store.php: allstores v-scope data not found")
            return
        if city_labels is None:
            self.issue("store.php: city labels not found; no hint_city")
        for ri, region in enumerate(allstores):
            for ci, city in enumerate(region if isinstance(region, list) else []):
                label = ""
                if city_labels and ri < len(city_labels) and ci < len(city_labels[ri]):
                    label = city_labels[ri][ci]
                for st in (city or {}).get("stores") or []:
                    name, addr = (st.get("title") or "").strip(), (st.get("address") or "").strip()
                    note = ""
                    m = NAME_STATUS_RE.match(name)
                    if m:  # e.g. 板橋府中店(2026.11裝修預計12月重新開幕) -> status kept as note
                        name, note = m.group(1), f"printed status: {m.group(2)}"
                    self.add_store(name, addr, hint_city=CITY_FULL.get(label, ""),
                                   source_url=url, note=(f"city tab: {label}" + (f"; {note}" if note else "")))
        if not self.result.stores:
            self.issue("no stores parsed from store.php")
