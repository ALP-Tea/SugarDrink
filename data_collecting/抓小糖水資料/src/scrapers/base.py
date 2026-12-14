"""Common types and helpers for brand scrapers.

Each brand module defines a BrandScraper subclass that knows the brand's official
site layout. Scrapers only *extract* raw facts (product name, raw category, printed
prices, store name, address); cleaning, price rules, category mapping and address
resolution happen later in build_menu_tables.py / build_store_table.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from common.http_client import FetchResult, PoliteFetcher
from common.textnorm import clean_text, halfwidth

PRICE_NUM_RE = re.compile(r"(?<!\d)(\d{2,3})(?!\d)")


@dataclass
class MenuItem:
    brand_name: str
    product_name: str
    raw_category: str = ""
    price_m: int | None = None       # printed medium-cup price (north region when regional)
    price_l: int | None = None       # printed large-cup price (north region when regional)
    price_single: int | None = None  # printed price when only one size / bottle is sold
    sizes: str = ""                  # sizes printed on the page, e.g. "M/L" or "L"
    price_region: str = ""           # which regional price column was read
    note: str = ""
    source_url: str = ""


@dataclass
class StoreRecord:
    brand_name: str
    store_name: str
    address: str
    hint_city: str = ""   # city implied by the page section (used when the address omits it)
    source_url: str = ""
    note: str = ""


@dataclass
class ScrapeResult:
    brand_name: str
    menu: list[MenuItem] = field(default_factory=list)
    stores: list[StoreRecord] = field(default_factory=list)
    menu_sources: list[str] = field(default_factory=list)
    store_sources: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


class BrandScraper:
    brand_name: str = ""
    slug: str = ""
    homepage: str = ""

    def __init__(self, fetcher: PoliteFetcher | None = None):
        self.fetcher = fetcher or PoliteFetcher(namespace=f"brands/{self.slug}")
        self.result = ScrapeResult(self.brand_name)

    # ------------------------------------------------------------- overrides
    def scrape_menu(self) -> None:  # fill self.result.menu
        return None

    def scrape_stores(self) -> None:  # fill self.result.stores
        return None

    # --------------------------------------------------------------- helpers
    def get(self, url: str, *, kind: str = "", **kw) -> tuple[BeautifulSoup | None, FetchResult]:
        res = self.fetcher.fetch(url, **kw)
        if not res.ok:
            self.issue(f"{kind or 'page'} fetch failed {res.status} {url} {res.error[:120]}")
            return None, res
        if kind == "menu" and url not in self.result.menu_sources:
            self.result.menu_sources.append(url)
        if kind == "store" and url not in self.result.store_sources:
            self.result.store_sources.append(url)
        return BeautifulSoup(res.text, "lxml"), res

    def issue(self, msg: str) -> None:
        self.result.issues.append(msg)

    def add_item(self, name: str, **kw) -> None:
        name = clean_text(halfwidth(name))
        if name:
            self.result.menu.append(MenuItem(self.brand_name, name, **kw))

    def add_store(self, name: str, address: str, **kw) -> None:
        name, address = clean_text(name), clean_text(address)
        if name and address:
            self.result.stores.append(StoreRecord(self.brand_name, name, address, **kw))

    def stores_from_blocks(self, soup: BeautifulSoup, block_sel: str, name_sel: str, addr_sel: str,
                           url: str, hint_city: str = "") -> int:
        n = 0
        for b in soup.select(block_sel):
            name_el, addr_el = b.select_one(name_sel), b.select_one(addr_sel)
            if not name_el or not addr_el:
                continue
            self.add_store(name_el.get_text(" "), addr_el.get_text(" "), hint_city=hint_city, source_url=url)
            n += 1
        return n

    @staticmethod
    def text(el: Tag | None) -> str:
        return clean_text(el.get_text(" ")) if el is not None else ""

    @staticmethod
    def abs(base: str, href: str) -> str:
        return urljoin(base, href)

    def run(self) -> ScrapeResult:
        for step in (self.scrape_menu, self.scrape_stores):
            try:
                step()
            except Exception as exc:  # keep other brands running; record the failure
                self.issue(f"{step.__name__} crashed: {type(exc).__name__}: {exc}")
        return self.result
