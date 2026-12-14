"""金茶伍 WOOCHA (woocha.com.tw) -- official WordPress / Elementor site, static HTML.

Menu: /menu/ ("飲品菜單") shows the 中北部 / 南部 menus and both 熱量表 as JPG images only;
      the only drink names printed as text on the official site are the homepage's
      "人氣推薦" TOP5 slider (div.woocha-slider-container h4.woocha-slide-title), the same five
      drinks /menu/ shows as images ("金茶伍人氣推薦飲品"). They are recorded without a series
      label (the slider is a ranking, not a menu series) and without prices.
      News posts (蜜桃系列, 金寶伍號 珍Q椰, 輕乳酪奶蓋) print no prices and are not used.
Stores: /stores/ -- one table.msl-stores-table per region, preceded by an Elementor divider
      label ("Tainan．台南", "Kaohsiung．高雄", "Northern．北部地區", "AirForce．空軍店");
      rows: td[data-label=門市名稱], td[data-label=地址] (printed with city).
"""
from __future__ import annotations

from urllib.parse import urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
HOME_URL = "https://www.woocha.com.tw/"  # redirects to https://woocha.com.tw/
STORE_URL = "https://woocha.com.tw/stores/"


class Woocha(BrandScraper):
    brand_name = "金茶伍"
    slug = "woocha"
    homepage = HOME_URL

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
        soup, _ = self.get(HOME_URL, kind="menu")
        if soup is None:
            return
        seen: set[str] = set()
        for h in soup.select("div.woocha-slider-container h4.woocha-slide-title"):
            name = self.text(h)
            if name and name not in seen:
                seen.add(name)
                self.add_item(name, note="homepage TOP5 人氣推薦 (no series label printed)", source_url=HOME_URL)
        if not self.result.menu:
            self.issue("no TOP5 drink names found on the homepage")
        self.issue("full menu not in text: /menu/ menus (中北部/南部) and 熱量表 are images; "
                   "only the homepage TOP5 drink names are printed as text -> no prices")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, _ = self.get(STORE_URL, kind="store")
        if soup is None:
            return
        region = ""
        for el in soup.select(".elementor-divider__text, table.msl-stores-table"):
            if el.name != "table":
                region = self.text(el)
                continue
            for tr in el.select("tbody tr"):
                name = self.text(tr.select_one('td[data-label="門市名稱"]'))
                addr = self.text(tr.select_one('td[data-label="地址"]'))
                note = f"section: {region}" if region else ""
                if "空軍" in region:
                    note += " (store on an air-force base)"
                self.add_store(name, addr, source_url=STORE_URL, note=note)
        if not self.result.stores:
            self.issue("no stores parsed from /stores/")
