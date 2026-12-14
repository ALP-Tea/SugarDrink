"""鮮茶道 Presotea (presotea.com) -- official Next.js site (headless WordPress backend).

Both pages are plain GETs of server-rendered HTML; the data is read from the page's own
embedded JSON (script#__NEXT_DATA__), which is what the page renders from:
Menu: /drinks -> pageProps.drinksListData.drinks.nodes (title + drinkCategories) for every
      drink; the same names are rendered as h3 cards under each series heading
      (奶茶 繽紛樂, 奶霜系列, 季節限定, 果然纖滋味, 無咖啡因, 特等茶, 雨林聯盟認證茶葉, 鮮奶系列,
      鮮萃茶). Prices are printed only in the regional menu images on /online-menu
      -> no prices in text.
Stores: /storemap -> pageProps.stores (name, address, city, district) holds the full Taiwan
      store list; the page's city / district selects are only filled from it by JS.
"""
import json
import re

from scrapers.base import BrandScraper

BASE = "https://www.presotea.com/"
CJK_GAP_RE = re.compile(r"(?<=[一-鿿])\s+(?=[一-鿿])")
TW_CITY_RE = re.compile(r"^[一-鿿]{2}[市縣]$")


def _label(s: str) -> str:
    """Series label as shown on the page: '奶茶 繽紛樂' is split over two headings -> '奶茶繽紛樂'."""
    return CJK_GAP_RE.sub("", " ".join((s or "").split()))


class Presotea(BrandScraper):
    brand_name = "鮮茶道"
    slug = "presotea"
    homepage = BASE

    def _next_data(self, soup, url: str) -> dict:
        tag = soup.select_one("script#__NEXT_DATA__")
        if tag is None or not tag.string:
            self.issue(f"__NEXT_DATA__ not found on {url}")
            return {}
        try:
            return json.loads(tag.string).get("props", {}).get("pageProps", {})
        except json.JSONDecodeError as exc:
            self.issue(f"__NEXT_DATA__ not JSON on {url}: {exc}")
            return {}

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = BASE + "drinks"
        soup, _ = self.get(url, kind="menu")
        if soup is None:
            return
        props = self._next_data(soup, url)
        drinks = ((props.get("drinksListData") or {}).get("drinks") or {})
        nodes = drinks.get("nodes") or []
        if (drinks.get("pageInfo") or {}).get("hasNextPage"):
            self.issue("drinks list reports hasNextPage=True; only the first page is embedded")
        rendered = {self.text(h) for h in soup.select("h3")}
        seen: set[str] = set()
        for node in nodes:
            if node.get("status", "publish") != "publish":
                continue
            name = self.text_of(node.get("title"))
            if not name or name in seen:
                continue
            seen.add(name)
            cats = [_label(c.get("name", "")) for c in (node.get("drinkCategories") or {}).get("nodes") or []]
            note = f"also in: {', '.join(cats[1:])}" if len(cats) > 1 else ""
            if rendered and name not in rendered:
                note = (note + "; " if note else "") + "not rendered as a card"
            self.add_item(name, raw_category=cats[0] if cats else "", note=note, source_url=url)
        if not self.result.menu:
            self.issue("no drinks parsed from /drinks")
        self.issue("prices not scraped: printed only in the regional menu images on /online-menu")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        url = BASE + "storemap"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        stores = self._next_data(soup, url).get("stores") or []
        seen: set[tuple[str, str]] = set()
        skipped = 0
        for st in stores:
            name, addr = self.text_of(st.get("name")), self.text_of(st.get("address"))
            city = self.text_of(st.get("city"))
            if city and not TW_CITY_RE.match(city):
                skipped += 1  # Taiwan stores only
                continue
            if not name or not addr or (name, addr) in seen:
                continue
            seen.add((name, addr))
            self.add_store(name, addr, hint_city=city, source_url=url)
        if skipped:
            self.issue(f"skipped {skipped} stores outside Taiwan cities")
        if not self.result.stores:
            self.issue("no stores parsed from /storemap")

    @staticmethod
    def text_of(value) -> str:
        return " ".join(str(value or "").split())
