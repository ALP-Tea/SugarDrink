"""拾汣茶屋 19TeaHouse (19teahouse.com) -- official site (webblize CMS), static HTML.

Menu: /products ("飲品介紹 / 所有飲品") prints every drink as text with its price.
      Series headers are paragraphs "▎靜岡抹茶", "▎果茶馥謐", ... (p.p3 starting with ▎);
      each drink is a paragraph block with p.p4 = name (may be split over several <b>/
      <strong> tags, e.g. 金蜜珍珠<b>鮮</b>奶茶), h5._clip_title = price ("M $65 ｜L $75",
      "M 60｜L $70", "L $55 M$45", "L $65") and optional h6 / p.p6 = notes printed under
      the name (tea-base choice "紅茶/綠茶/青茶/烏龍/蕎麥", "＊固定甜度", "微咖啡因" ...),
      kept in `note`. The 定番推薦 / 新品上市 teasers above the list have no price block and
      are ignored; parsing stops at "加料選購區" (toppings). /products/menu is an image.
Stores: /locations -- article._worksCard: p._worksCard_name = "✦ 板橋莒光✦" (decorative ✦
      removed), then address<br>phone<br>hours in div._worksCard_info (first address-like line).
      Two pages; page 2 is reached through the page's own "→" pagination link.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
BASE = "https://www.19teahouse.com"
MENU_URL = BASE + "/products"
STORE_URL = BASE + "/locations"
M_RE, L_RE = re.compile(r"M\s*\$?\s*(\d{2,3})"), re.compile(r"L\s*\$?\s*(\d{2,3})")
ADDR_HINT_RE = re.compile(r"[市縣].*[區鄉鎮市路街道巷號]")
MAX_PAGES = 10


class Nineteen(BrandScraper):
    brand_name = "拾汣茶屋"
    slug = "nineteen"
    homepage = BASE + "/"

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
        soup, _ = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        series, seen = "", set()
        for block in soup.select("div._clip_paragraph__content"):
            text = clean_text(block.get_text(" "))
            if "加料選購區" in text:
                break  # toppings section
            head = block.select_one("p.p3")
            if head is not None and clean_text(head.get_text("")).startswith("▎"):
                series = clean_text(head.get_text("")).lstrip("▎").strip()
                continue
            name_el, price_el = block.select_one("p.p4"), block.select_one("h5._clip_title")
            if name_el is None or price_el is None or not series:
                continue
            name = clean_text(name_el.get_text(""))
            price_txt = halfwidth(clean_text(price_el.get_text(" ")))
            pm, pl = M_RE.search(price_txt), L_RE.search(price_txt)
            if not name or not (pm or pl) or name in seen:
                continue
            seen.add(name)
            notes = [clean_text(x.get_text(" ")) for x in block.select("h6._clip_title, p.p6")]
            notes = [n for n in notes if n]
            self.add_item(
                name, raw_category=series,
                price_m=int(pm.group(1)) if pm else None, price_l=int(pl.group(1)) if pl else None,
                sizes="M/L" if pm and pl else ("L" if pl else "M"),
                note="; ".join(notes), source_url=MENU_URL,
            )
        if not self.result.menu:
            self.issue("no priced drinks parsed from /products")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        url, visited = STORE_URL, set()
        while url and url not in visited and len(visited) < MAX_PAGES:
            visited.add(url)
            soup, _ = self.get(url, kind="store")
            if soup is None:
                break
            for card in soup.select("article._worksCard"):
                name_el = card.select_one("p._worksCard_name")
                name = self.text(name_el).replace("✦", "").strip()
                if not name:
                    continue
                name_el.decompose()
                # the address is the first line after the name; some cards nest it in an extra <p>
                # (which lxml splits out of p._worksCard_desc), so read the whole info box
                info = card.select_one("div._worksCard_info") or card
                lines = [clean_text(x) for x in info.get_text("\n").split("\n") if clean_text(x)]
                addr = next((ln for ln in lines if ADDR_HINT_RE.search(ln)), "")
                if addr:
                    self.add_store(name, addr, source_url=url)
                else:
                    self.issue(f"no address line for store card {name!r}")
            nxt = next((a["href"] for a in soup.select("a[href]") if self.text(a) == "→"), "")
            url = self.abs(url, nxt) if nxt else ""
        if not self.result.stores:
            self.issue("no stores parsed from /locations")
