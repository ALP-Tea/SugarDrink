"""CoCo都可 (coco-tea.com) -- official global site (ASP.NET), English only.

Menu: drink names must be Traditional-Chinese text from a Taiwan menu. The official site is
      the English global site (<html lang="en">, no language switch, no hreflang, English-only
      sitemap.xml; /tw/ and /zh-tw/ answer HTTP 410), so there is no Chinese Taiwan menu to
      read. /Products is still parsed (div#submenu: category links Products.aspx?c=<n>&CatID=<guid>,
      product links Products_detail.aspx?CatID=<guid>&ID=<guid>), but only names containing
      Chinese characters are kept -> today the menu stays empty and an issue says so. English
      names are never recorded or translated.
Stores: /Stores is a GET form (b = country select #storeCountry, c = city select #storeCity,
      city lists embedded as JSON in script#storeCityData). Taiwan is not among the countries
      offered, so no Taiwan store can be collected from the official site (recorded as an issue).
"""
import re
from urllib.parse import parse_qs, urlsplit

from scrapers.base import BrandScraper

BASE = "https://www.coco-tea.com/"
RECOMMEND_C = "99"
CJK_RE = re.compile(r"[一-鿿]")


class Coco(BrandScraper):
    brand_name = "CoCo都可"
    slug = "coco"
    homepage = BASE

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = BASE + "Products"
        soup, _ = self.get(url, kind="menu")
        if soup is None:
            return
        nav = soup.select_one("div#submenu") or soup
        categories: dict[str, str] = {}
        for a in nav.select("a[href*='Products.aspx?']"):
            q = parse_qs(urlsplit(a["href"]).query)
            cat_id, c = q.get("CatID", [""])[0].lower(), q.get("c", [""])[0]
            if cat_id and c != RECOMMEND_C and self.text(a):
                categories.setdefault(cat_id, self.text(a))
        seen: set[str] = set()
        english = 0
        for a in nav.select("a[href*='Products_detail.aspx']"):
            name = self.text(a)
            if not name or name in seen:
                continue
            seen.add(name)
            if not CJK_RE.search(name):
                english += 1  # English-only name: not usable for the Taiwan dataset, never translated
                continue
            q = parse_qs(urlsplit(a["href"]).query)
            self.add_item(name, raw_category=categories.get(q.get("CatID", [""])[0].lower(), ""),
                          source_url=url)
        if not self.result.menu:
            html = soup.find("html")
            lang = html.get("lang", "") if html else ""
            self.issue(f"menu left empty: no Traditional-Chinese Taiwan menu on the official site -- "
                       f"coco-tea.com is the English global site (html lang={lang or '?'}, no language "
                       f"switch / hreflang, English-only sitemap, /tw/ and /zh-tw/ return HTTP 410); "
                       f"{english} English product names on /Products were not recorded")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        url = BASE + "Stores"
        soup, _ = self.get(url, kind="store")
        if soup is None:
            return
        countries = [(o.get("value", ""), self.text(o)) for o in soup.select("select#storeCountry option")
                     if o.get("value", "") != ""]
        taiwan = [c for c in countries if re.search(r"taiwan|台灣|臺灣", c[1], re.I)]
        if not taiwan:
            self.issue(f"stores not scraped: the official store finder (/Stores) offers {len(countries)} "
                       "countries and Taiwan is not one of them (no Taiwan store list on the official site)")
            return
        # Taiwan appeared in the finder: its result markup has never been seen, so do not guess it.
        self.issue(f"Taiwan is now offered in the store finder (b={taiwan[0][0]}); "
                   "result parsing not implemented -- inspect /stores?b=<id>&c=<city> and extend this module")
