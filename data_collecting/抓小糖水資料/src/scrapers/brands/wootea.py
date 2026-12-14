"""五桐號 (wootea.com) -- official site.

Menu: products/ (所有飲品) -- ul.itemList li div.Txt: div.mTitle = category label
      (古早味 / 醇茶 / 奶茶 / 鮮奶 / 奶霜 / 農摘 / 新品上市), h3 = name; div.price is empty.
      Category pages are also read so items get their base category, not only 新品上市.
Stores: store/ -- li.location_li (data-hash="Taiwan" only): div.store = name, div.address.
"""
from scrapers.base import BrandScraper

BASE = "https://www.wootea.com/"


class Wootea(BrandScraper):
    brand_name = "五桐號"
    slug = "wootea"
    homepage = BASE

    def scrape_menu(self):
        soup, _ = self.get(BASE + "products/", kind="menu")
        if soup is None:
            return
        cat_links = [(a["href"], self.text(a)) for a in soup.select("ul.classLink a")
                     if a.get("href") and a["href"].rstrip("/") != (BASE + "products").rstrip("/")]
        seen: dict[str, int] = {}
        # category pages first: they give the base series of every drink
        for url, cat in cat_links:
            csoup, _ = self.get(url, kind="menu")
            if csoup is None:
                continue
            for li in csoup.select("ul.itemList li"):
                name = self.text(li.select_one("div.Txt h3"))
                if not name:
                    continue
                if name in seen:
                    prev = self.result.menu[seen[name]]
                    if cat not in prev.raw_category.split("|"):
                        prev.raw_category += f"|{cat}"
                    continue
                seen[name] = len(self.result.menu)
                self.add_item(name, raw_category=cat, source_url=url)
        for li in soup.select("ul.itemList li"):
            name = self.text(li.select_one("div.Txt h3"))
            if name and name not in seen:
                seen[name] = len(self.result.menu)
                self.add_item(name, raw_category=self.text(li.select_one("div.mTitle")), source_url=BASE + "products/")

    def scrape_stores(self):
        url = BASE + "store/"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        for li in soup.select("li.location_li"):
            if (li.get("data-hash") or "Taiwan") != "Taiwan":
                continue
            name = self.text(li.select_one("div.store"))
            self.add_store(name, self.text(li.select_one("div.address")), source_url=url)
