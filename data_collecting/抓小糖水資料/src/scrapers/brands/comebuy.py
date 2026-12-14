"""COMEBUY (comebuy2002.com.tw) -- official site.

Menu: products/drink/<category>/ pages (原葉鮮萃茶, 鮮萃奶茶, 鮮萃茶拿鐵, 鮮調果茶,
      奶茶/特調, 無咖啡因, 夏季限定, 冬季限定); names in div.catalogItem h3.title a.
      No prices in text.
Stores: store/Taiwan/ -- div.item.clearfix: div.storeTitle h3.title a = name,
      div.address p.text = "COMEBUY<address>".
"""
from scrapers.base import BrandScraper

BASE = "https://www.comebuy2002.com.tw/"


class Comebuy(BrandScraper):
    brand_name = "COMEBUY"
    slug = "comebuy"
    homepage = BASE

    def scrape_menu(self):
        soup, _ = self.get(BASE + "products/drink/", kind="menu")
        if soup is None:
            return
        cats = []
        for a in soup.select("a[href*='/products/drink/']"):
            href = a["href"].rstrip("/")
            if href.endswith("/products/drink"):
                continue
            if (a["href"], self.text(a)) not in cats and self.text(a):
                cats.append((a["href"], self.text(a)))
        seen = set()
        for url, cat in cats:
            csoup, _ = self.get(url, kind="menu")
            if csoup is None:
                continue
            for a in csoup.select("div.catalogItem h3.title a"):
                name = self.text(a)
                if name and (name, cat) not in seen:
                    seen.add((name, cat))
                    self.add_item(name, raw_category=cat, source_url=url)

    def scrape_stores(self):
        url = BASE + "store/Taiwan/"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        for item in soup.select("div.item.clearfix"):
            name = self.text(item.select_one("div.storeTitle h3.title a"))
            addr = self.text(item.select_one("div.address p.text"))
            if addr.upper().startswith("COMEBUY"):
                addr = addr[len("COMEBUY"):]
            self.add_store(name, addr, source_url=url)
