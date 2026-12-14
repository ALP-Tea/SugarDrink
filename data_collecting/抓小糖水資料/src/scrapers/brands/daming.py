"""大茗本位製茶堂 (damingtea.com.tw) -- official site.

Stores: stores/ -- div.item: h3.storeText.name span.text = name,
        div.storeText.address div.text = address (all stores on one page).
Menu:  products/<id>/ series pages (嚴選茗品, 經典純粹, 職人手作, 雲朵奶蓋, 香醇濃郁, 牧場直送,
       期間限定): div.item div.Txt h3.title = drink name. 匠人茶點 (food) and 門市菜單
       (price-list images) are skipped. No prices in text.
"""
from scrapers.base import BrandScraper

BASE = "https://www.damingtea.com.tw/"


class Daming(BrandScraper):
    brand_name = "大茗本位製茶堂"
    slug = "daming"
    homepage = BASE

    SKIP_CATS = ("匠人茶點", "門市菜單")  # food / menu images

    def scrape_menu(self):
        soup, _ = self.get(BASE + "products/", kind="menu")
        if soup is None:
            return
        cats = []
        for a in soup.select("a[href*='/products/']"):
            href, name = a["href"], self.text(a)
            if href.rstrip("/") == (BASE + "products").rstrip("/") or not name or name in self.SKIP_CATS:
                continue
            if (href, name) not in cats:
                cats.append((href, name))
        seen = set()
        for url, cat in cats:
            csoup, _ = self.get(url, kind="menu")
            if csoup is None:
                continue
            for h3 in csoup.select("div.item div.Txt h3.title"):
                name = self.text(h3)
                if name and name not in seen:
                    seen.add(name)
                    self.add_item(name, raw_category=cat, source_url=url)

    def scrape_stores(self):
        url = BASE + "stores/"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        self.stores_from_blocks(soup, "div.item", "h3.storeText.name span.text", "div.storeText.address div.text", url)
