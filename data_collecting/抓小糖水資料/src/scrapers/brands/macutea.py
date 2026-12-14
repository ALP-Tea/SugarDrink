"""麻古茶坊 (macutea.com.tw) -- official PHP site.

Menu: drink.php?area=5&cat=<id> -- area 5 = 北部 (NORTHERN TAIWAN); one page per
      category (季節限定, 芝芝系列, 果粒茶系列, 鮮果茶飲, 原味茶, ...). Item names are in
      ul.drinkList div.item div.title div.ch. Prices only in menu images -> none in text.
Stores: shop.php lists every store: ul.storeList > li (div.title div.inner = name,
      the div.item whose label is ADDRESS -> div.ch = address).
"""
from urllib.parse import parse_qs, urlsplit

from scrapers.base import BrandScraper

BASE = "https://www.macutea.com.tw/"
NORTH_AREA = "5"


class Macutea(BrandScraper):
    brand_name = "麻古茶坊"
    slug = "macutea"
    homepage = BASE

    def scrape_menu(self):
        soup, _ = self.get(BASE + "drink.php", kind="menu")
        if soup is None:
            return
        cats: dict[str, str] = {}
        for a in soup.select("a[href*='drink.php?area=']"):
            q = parse_qs(urlsplit(a["href"]).query)
            if q.get("area", [""])[0] == NORTH_AREA and q.get("cat"):
                cats.setdefault(q["cat"][0], self.text(a))
        seen = set()
        for cat_id, cat_name in cats.items():
            url = f"{BASE}drink.php?area={NORTH_AREA}&cat={cat_id}"
            csoup, _ = self.get(url, kind="menu")
            if csoup is None:
                continue
            for el in csoup.select("ul.drinkList div.item div.title div.ch"):
                name = self.text(el)
                if name and (name, cat_name) not in seen:
                    seen.add((name, cat_name))
                    self.add_item(name, raw_category=cat_name, price_region="北部", source_url=url)

    def scrape_stores(self):
        url = BASE + "shop.php"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        for li in soup.select("ul.storeList > li"):
            title = li.select_one("div.title div.inner")
            if title is None:
                continue
            for hidden in title.select("i"):
                hidden.decompose()
            addr = ""
            for item in li.select("div.item"):
                if "ADDRESS" in self.text(item.select_one("div.en")).upper():
                    addr = self.text(item.select_one("div.ch"))
                    break
            self.add_store(self.text(title), addr, source_url=url)
        if not self.result.stores:
            self.issue("no stores parsed from shop.php")
