"""青山 PeakTea 青茶專業製作 (peak-tea.com) -- official WordPress / WooCommerce site.

Menu: /classic-tea/ ("經典茶飲") lists every drink as a WooCommerce product card:
      div.product-small > p.product-cat = the site's one-character series badge
      (奶 / 料 / 果 / 青 / 調 / 無 / 蓋 / 茶, or 期間限定) and p.product-title = drink name.
      div.price-wrapper is empty and the product detail pages print no price or size;
      /tea-menu/ ("完整菜單") is a single JPG and /calorie-and-sugar-chart/ only links to an
      off-site short URL -> no prices in text. /limited/ repeats the 期間限定 card (deduped).
Stores: /all-stores/?location=taiwan-area (the page's own GET filter form; 海外據點 excluded),
      paginated with &paged=N (a.next.page-numbers). div.store-item: span.store-name
      ("楊梅大成店 | 12/12開幕" -> the part after " | " is kept as a note),
      span.store-address = printed address.
"""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
BASE = "https://peak-tea.com"
MENU_PAGES = (BASE + "/classic-tea/", BASE + "/limited/")
STORE_URL = BASE + "/all-stores/"
MAX_PAGES = 30


class Peaktea(BrandScraper):
    brand_name = "青山"
    slug = "peaktea"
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
        seen: set[str] = set()
        for url in MENU_PAGES:
            soup, _ = self.get(url, kind="menu")
            if soup is None:
                continue
            for card in soup.select("main div.product-small"):
                name = self.text(card.select_one("p.product-title"))
                cat = self.text(card.select_one("p.product-cat"))
                if not name or name in seen:
                    continue
                seen.add(name)
                price = self.text(card.select_one("div.price-wrapper"))
                self.add_item(name, raw_category=cat, note=f"printed price: {price}" if price else "",
                              source_url=url)
        if not self.result.menu:
            self.issue("no product cards parsed from /classic-tea/")
        self.issue("no prices in text: product cards/detail pages print none; full menu /tea-menu/ is an image")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        page, seen = 1, set()
        while page <= MAX_PAGES:
            params = {"location": "taiwan-area"} if page == 1 else {"location": "taiwan-area", "paged": str(page)}
            soup, _ = self.get(STORE_URL, kind="store", params=params)
            if soup is None:
                break
            src = f"{STORE_URL}?location=taiwan-area" + (f"&paged={page}" if page > 1 else "")
            new = 0
            for item in soup.select("div.store-item"):
                raw_name = self.text(item.select_one("span.store-name"))
                addr = self.text(item.select_one("span.store-address"))
                name, _, status = (p.strip() for p in raw_name.partition("|"))
                if not name or not addr or (name, addr) in seen:
                    continue
                seen.add((name, addr))
                self.add_store(name, addr, source_url=src, note=f"printed status: {status}" if status else "")
                new += 1
            nxt = soup.select_one("a.next.page-numbers[href]")
            if new == 0 or nxt is None:
                break
            nxt_page = parse_qs(urlsplit(nxt["href"]).query).get("paged", [""])[0]
            if not nxt_page.isdigit() or int(nxt_page) <= page:
                break
            page = int(nxt_page)
        if not self.result.stores:
            self.issue("no stores parsed from /all-stores/")
