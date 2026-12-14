"""龜記茗品 (guiji-group.com) -- official PHP site (GOODS DESIGN CMS).

Menu: /drinks embeds the series list as a JS array in its own HTML
      (`const drinks = [{"name": "醇萃", "en": "Tea", "link": ".../drinks/detail/醇萃"}, ...]`,
      6 series: 醇萃, 果茶, 鄉韻, 奶茶, 小農鮮乳坊, 蜜蜂工坊). Every series is a static page
      /drinks/detail/<series>: main div.list > div.item > div.info div.title -> h6 = drink
      name, h5 = one-character cup tag such as "(葡)" (kept in note).
      Prices are printed only in the regional menu images (upload_file/productMenu/*.jpg)
      -> no prices in text.
Stores: /location shows the default city (台北市) and embeds `categoryData` (parents:
      1 台灣 / 2 亞洲 / 3 海外; children = the cities of each parent). The site's own city
      dropdown navigates with a plain GET to /location/<city name>, a static page per city:
      div#storeList > div.item[data-category-id] (div.title h4 = store name, first li of
      div.content ul = address). Only the cities under parent 台灣 are fetched.
"""
import json
from urllib.parse import unquote

from scrapers.base import BrandScraper

BASE = "https://www.guiji-group.com"
NON_ADDRESS_PREFIXES = ("TEL", "LINE", "營業", "電話")


def _json_after(text: str, marker: str):
    """Decode the JSON value that follows `marker` (e.g. 'const drinks =') in inline JS."""
    i = text.find(marker)
    if i < 0:
        return None
    j = i + len(marker)
    while j < len(text) and text[j] in " \t\r\n=:":
        j += 1
    try:
        value, _ = json.JSONDecoder().raw_decode(text, j)
    except json.JSONDecodeError:
        return None
    return value


class Guiji(BrandScraper):
    brand_name = "龜記茗品"
    slug = "guiji"
    homepage = BASE + "/"

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = BASE + "/drinks"
        soup, res = self.get(url, kind="menu")
        if soup is None:
            return
        series = _json_after(res.text, "const drinks") or []
        if not series:
            self.issue("series array `const drinks` not found on /drinks; menu not scraped")
            return
        by_name = {}
        for cat in series:
            cat_name = self.text_of(cat.get("name"))
            link = unquote(cat.get("link") or "") or f"{BASE}/drinks/detail/{cat_name}"
            csoup, _ = self.get(link, kind="menu")
            if csoup is None:
                continue
            n = 0
            for item in csoup.select("main div.list > div.item"):
                title = item.select_one("div.info div.title")
                name = self.text(title.select_one("h6")) if title else ""
                if not name:
                    continue
                n += 1
                tag = self.text(title.select_one("h5"))
                if name in by_name:  # same drink listed in two series: keep the first, remember both
                    prev = by_name[name]
                    prev.note = (prev.note + "; " if prev.note else "") + f"also listed under {cat_name}"
                    continue
                self.add_item(name, raw_category=cat_name, note=f"cup tag {tag}" if tag else "",
                              source_url=link)
                by_name[name] = self.result.menu[-1]
            if n == 0:
                self.issue(f"no drinks parsed on series page {link}")
        self.issue("prices not scraped: printed only in the regional menu images (upload_file/productMenu/*.jpg)")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        url = BASE + "/location"
        soup, res = self.get(url, kind="store")
        if soup is None:
            return
        parents = _json_after(res.text, "parents:") or []
        children = _json_after(res.text, "children:") or {}
        tw_id = next((str(p.get("t_id")) for p in parents if p.get("t_name") == "台灣"), "1")
        cities = sorted(children.get(tw_id, []), key=lambda c: c.get("sort_order") or 0)
        if not cities:
            self.issue("Taiwan city list (categoryData.children) not found on /location")
            return
        city_input = soup.select_one("input#City")
        default_city = city_input.get("value", "") if city_input else ""
        other_regions = [p.get("t_name") for p in parents if str(p.get("t_id")) != tw_id]
        seen: set[tuple[str, str]] = set()
        for city in cities:
            cid, cname = str(city.get("t_id")), self.text_of(city.get("t_name"))
            slug = city.get("t_slug") or cid
            if cid == default_city:
                page_soup, page_url = soup, url
            else:
                page_url = f"{BASE}/location/{slug}"
                page_soup, _ = self.get(page_url, kind="store")
            if page_soup is None:
                continue
            for block in page_soup.select("div#storeList > div.item"):
                if block.get("data-category-id") not in (None, cid):
                    continue  # defensive: only the stores of the requested city
                name = self.text(block.select_one("div.title h4"))
                addr = ""
                for li in block.select("div.content ul li"):
                    txt = self.text(li)
                    if txt and not txt.upper().startswith(NON_ADDRESS_PREFIXES):
                        addr = txt
                        break
                if not name or not addr or (name, addr) in seen:
                    continue
                seen.add((name, addr))
                self.add_store(name, addr, hint_city=cname, source_url=page_url)
        if other_regions:
            self.issue(f"skipped non-Taiwan store regions on the official list: {', '.join(other_regions)}")

    @staticmethod
    def text_of(value) -> str:
        return " ".join(str(value or "").split())
