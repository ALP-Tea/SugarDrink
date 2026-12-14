"""珍煮丹 TRUEDAN (truedan.com.tw) -- official PHP site.

Menu: product.php renders the whole drink list as text, one block per series
      (div#menu-p2 .. div#menu-p5: h2 = series name + <b> English subtitle), items
      div.mm-cc > h3 = drink name (icon <img alt> = 招牌推薦 / 只做冷飲, kept in note), then
      span b i = the printed cup sizes (M / L). There is a single text list; the per-store-type
      price lists (一般門市 / TRUEDAN 輕食+ / TRUEDAN + / 輕食門市) are only images
      (manager_admin/upload_file/*.jpg) -> no prices in text.
Stores: store.php's region select s_city (pre-filled for 台灣, s_contury=1) navigates with a
      plain GET (location.href) to portal_d1_cnt.php?s_contury=1&s_city=<id>, a static page
      per region: article.store > h3 = store name, li.sa-add b = address. 英國 / 中國大陸
      (other s_contury values) are skipped. Region labels are short ("新北"); hint_city gets the
      full city name when the label maps to exactly one city/county ("新北" -> 新北市), and
      stays as printed when ambiguous ("新竹", "嘉義").
"""
from scrapers.base import BrandScraper

BASE = "https://www.truedan.com.tw/"
TAIWAN = "1"
TW_CITIES = ("台北市", "新北市", "桃園市", "台中市", "台南市", "高雄市", "基隆市", "新竹市", "嘉義市",
             "新竹縣", "苗栗縣", "彰化縣", "南投縣", "雲林縣", "嘉義縣", "屏東縣", "宜蘭縣", "花蓮縣",
             "台東縣", "澎湖縣", "金門縣", "連江縣")


def full_city(label: str) -> str:
    """'新北' -> '新北市'; '新竹' (市 and 縣 exist) stays '新竹'."""
    label = label.replace("臺", "台")
    if label in TW_CITIES:
        return label
    hits = [c for c in TW_CITIES if c[:-1] == label]
    return hits[0] if len(hits) == 1 else label


class Truedan(BrandScraper):
    brand_name = "珍煮丹"
    slug = "truedan"
    homepage = BASE

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = BASE + "product.php"
        soup, _ = self.get(url, kind="menu")
        if soup is None:
            return
        seen: set[str] = set()
        for block in soup.select("main div[id^='menu-p']"):
            h2 = block.find("h2")
            items = block.select("div.mm-cc")
            if h2 is None or not items:
                continue
            for b in h2.find_all("b"):
                b.extract()
            series = self.text(h2)
            for item in items:
                h3 = item.find("h3")
                if h3 is None:
                    continue
                icons = [img.get("alt", "").strip() for img in h3.find_all("img") if img.get("alt")]
                name = self.text(h3)
                if not name or name in seen:
                    continue
                seen.add(name)
                sizes = [self.text(i) for i in item.select("span b i")]
                self.add_item(name, raw_category=series, sizes="/".join(s for s in sizes if s in ("M", "L")),
                              note="; ".join(icons), source_url=url)
        if not self.result.menu:
            self.issue("no drinks parsed on product.php")
        self.issue("prices not scraped: per-store-type price lists on product.php are images only")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        index_url = BASE + "store.php"
        soup, _ = self.get(index_url, kind="store")
        if soup is None:
            return
        countries = {o.get("value"): self.text(o) for o in soup.select("select[name=s_contury] option") if o.get("value")}
        regions = [(o.get("value"), self.text(o)) for o in soup.select("select[name=s_city] option") if o.get("value")]
        if not regions:
            self.issue("region list (select s_city) empty on store.php; stores not scraped")
            return
        list_url = BASE + "portal_d1_cnt.php"
        seen: set[tuple[str, str]] = set()
        for city_id, city_name in regions:
            psoup, res = self.get(list_url, kind="store region", params={"s_contury": TAIWAN, "s_city": city_id})
            if psoup is None:
                continue
            src = res.final_url or f"{list_url}?s_contury={TAIWAN}&s_city={city_id}"
            if src not in self.result.store_sources:
                self.result.store_sources.append(src)
            heading = self.text(psoup.select_one("h2.store-location-title"))
            if heading and city_name not in heading:
                self.issue(f"region page {src} shows '{heading}', expected {city_name}; skipped")
                continue
            n = 0
            for art in psoup.select("article.store"):
                name = self.text(art.find("h3"))
                addr = self.text(art.select_one("li.sa-add b"))
                if not name or not addr or (name, addr) in seen:
                    continue
                seen.add((name, addr))
                self.add_store(name, addr, hint_city=full_city(city_name), source_url=src)
                n += 1
            if n == 0:
                self.issue(f"no stores listed for region {city_name} ({src})")
        skipped = [v for k, v in countries.items() if k != TAIWAN]
        if skipped:
            self.issue(f"skipped non-Taiwan store regions: {', '.join(skipped)}")
