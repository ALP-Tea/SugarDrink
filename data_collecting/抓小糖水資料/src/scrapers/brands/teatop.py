"""TEA TOP第一味 (teatop.com.tw) -- official site.

Stores: the homepage store finder is server-rendered: li > div.item with
        h3.title = name and li.addr span.listTxt = address.
Menu:   regional price lists are images (menu/north-menu/); drink names come from the 好茶介紹
        tabs tea/<id>/ (找好茶, 找奶茶, 找鮮果, 找鮮奶, 找特調, 季節限定, 無咖啡因, 海鹽奶蓋).
"""
from scrapers.base import BrandScraper

BASE = "https://www.teatop.com.tw/"


class Teatop(BrandScraper):
    brand_name = "TEA TOP第一味"
    slug = "teatop"
    homepage = BASE

    TABS = {"68": "找好茶", "67": "找奶茶", "72": "找鮮果", "69": "找鮮奶", "71": "找特調", "70": "季節限定",
            "decaf": "無咖啡因", "milk_foam": "海鹽奶蓋"}

    def scrape_menu(self):
        index: dict[str, int] = {}
        for key, cat in self.TABS.items():
            url = f"{BASE}tea/{key}/"
            soup, _ = self.get(url, kind="menu")
            if soup is None:
                continue
            for li in soup.select("ul.teaList li"):
                a = li.select_one("h3.title a")
                name = (a.get("title") if a else "") or self.text(a)
                if not name:
                    continue
                desc = self.text(li.select_one("p"))
                if name in index:
                    row = self.result.menu[index[name]]
                    if cat not in row.raw_category.split("|"):
                        row.raw_category += f"|{cat}"
                    continue
                index[name] = len(self.result.menu)
                note = "regional: " + desc if "限定" in desc and ("北部" in desc or "中部" in desc or "南部" in desc) else ""
                self.add_item(name, raw_category=cat, note=note, source_url=url)
        if not self.result.menu:
            self.issue("menu: no drink names found on /tea/ pages")

    def scrape_stores(self):
        soup, _ = self.get(BASE, kind="store")
        if soup is None:
            return
        for item in soup.select("li > div.item"):
            name = self.text(item.select_one("h3.title"))
            addr = self.text(item.select_one("li.addr span.listTxt"))
            self.add_store(name, addr, source_url=BASE)
