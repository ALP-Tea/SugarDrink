"""清心福全 (chingshin.tw) -- official PHP site.

Menu: product.php lists every series (div.pro_box: li.pro_tit_s = series name,
      div.pro_name li = product names). No prices in text (price list is an image).
Stores: store.php?city=<id>&area=&keyword=&page=<n> (plain GET, 10 stores / page);
      div.store_block > h3 = 台北市士林區「德行東店」, first <p> = address.
"""
import re

from scrapers.base import BrandScraper

STORE_URL = "https://www.chingshin.tw/store.php"
NAME_RE = re.compile(r"「(.+?)」")


class Chingshin(BrandScraper):
    brand_name = "清心福全"
    slug = "chingshin"
    homepage = "https://www.chingshin.tw/"
    MENU_URL = "https://www.chingshin.tw/product.php"

    def scrape_menu(self):
        soup, _ = self.get(self.MENU_URL, kind="menu")
        if soup is None:
            return
        for box in soup.select("div.pro_box"):
            series = self.text(box.select_one("li.pro_tit_s"))
            for li in box.select("div.pro_name li"):
                name = self.text(li)
                if not name:
                    continue
                parts = [p.strip() for p in re.split(r"\s*/\s*", name) if p.strip()]
                note = f"official alias: {' / '.join(parts[1:])}" if len(parts) > 1 else ""
                self.add_item(parts[0], raw_category=series, note=note, source_url=self.MENU_URL)

    def scrape_stores(self):
        soup, _ = self.get(STORE_URL, kind="store")
        if soup is None:
            return
        cities = [(o.get("value"), self.text(o)) for o in soup.select("select[name=city] option") if o.get("value")]
        seen: set[tuple[str, str]] = set()
        for city_id, city_name in cities:
            page = 1
            while page <= 60:
                psoup, _ = self.get(STORE_URL, kind="store",
                                    params={"city": city_id, "area": "", "keyword": "", "page": str(page)})
                if psoup is None:
                    break
                new = 0
                for block in psoup.select("div.store_block"):
                    h3, ps = block.select_one("h3"), block.select("p")
                    if not h3 or not ps:
                        continue
                    title = self.text(h3)
                    m = NAME_RE.search(title)
                    store = m.group(1) if m else title
                    addr = self.text(ps[0])
                    if (store, addr) in seen:
                        continue
                    seen.add((store, addr))
                    self.add_store(store, addr, hint_city=city_name, source_url=f"{STORE_URL}?city={city_id}&page={page}",
                                   note=title[: m.start()] if m else "")
                    new += 1
                has_next = any("Next" in self.text(a) for a in psoup.select("a[href*='page=']"))
                if new == 0 or not has_next:
                    break
                page += 1
