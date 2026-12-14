"""茶之魔手 (teamagichand.com.tw) -- official site.

Stores: store/ -- table.storeList tr: td h3 a = name, td.address a.addrLink = address.
Menu:   product/ lists series (台灣茗茶, 特調系列, 加料系列, ...); each series has a
        "詳細茶品" page with the drink names (no prices in text).
"""
from scrapers.base import BrandScraper

BASE = "https://www.teamagichand.com.tw/"


class Teamagichand(BrandScraper):
    brand_name = "茶之魔手"
    slug = "teamagichand"
    homepage = BASE

    def scrape_menu(self):
        soup, _ = self.get(BASE + "product/", kind="menu")
        if soup is None:
            return
        series = []
        for a in soup.select("a[href]"):
            if "詳細茶品" in self.text(a):
                # series title = nearest preceding heading in the same block
                block = a.find_parent("div", class_="Txt")
                head = block.select_one("div.titleS02 div.title") if block else None
                series.append((self.abs(BASE + "product/", a["href"]), self.text(head)))
        seen = set()
        for url, cat in series:
            psoup, _ = self.get(url, kind="menu")
            if psoup is None:
                continue
            for el in psoup.select("div.item h3, li h3, div.Txt h3, .proName, .name"):
                name = self.text(el)
                if 2 <= len(name) <= 20 and (name, cat) not in seen:
                    seen.add((name, cat))
                    self.add_item(name, raw_category=cat, source_url=url)
        if not self.result.menu:
            self.issue("menu: no drink names found on series pages")

    def scrape_stores(self):
        url = BASE + "store/"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        self.stores_from_blocks(soup, "table.storeList tr", "td h3 a", "td.address a.addrLink", url)
