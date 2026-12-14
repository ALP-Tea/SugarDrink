"""日出茶太 Chatime Taiwan (chatime.com.tw) -- official WordPress site.

Menu: /zh/menu/ lists every drink statically: ul.drinkslist > li (span = name, class
      dcat-<term id> = series); the series filter nav.drinkscategories a[data-drinkcat=<term id>]
      gives the series names (獨．太極, 茶．清香, 奶．醇厚, 果．鮮爽, 雪．冰沁, 咖．黑金, 奶．特調).
      The page is read from the copy cached by the probe (http://chatime.com.tw/zh/menu/, which
      redirects to https://www.chatime.com.tw/zh/menu/). Soft-serve / sundae desserts
      (霜淇淋 / 聖代, series 雪．冰沁) are skipped as non-drinks. No prices in text.
Stores: /zh/locations-zh/ answers HTTP 403 with a Cloudflare JavaScript challenge
      ("Just a moment... Enable JavaScript and cookies"), and the English /en/locations/ finder
      needs JavaScript too -> not scraped; the challenge is not bypassed and not retried.
"""
import re

from scrapers.base import BrandScraper

MENU_URL = "http://chatime.com.tw/zh/menu/"  # probe-cached URL; final URL is the https www one
STORE_URL = "https://www.chatime.com.tw/zh/locations-zh/"
DESSERT_RE = re.compile(r"(聖代|霜淇淋)$")


class Chatime(BrandScraper):
    brand_name = "日出茶太"
    slug = "chatime"
    homepage = "https://www.chatime.com.tw/zh/"

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        soup, res = self.get(MENU_URL)
        if soup is None:
            return
        src = res.final_url or MENU_URL
        self.result.menu_sources.append(src)
        series: dict[str, str] = {}
        for a in soup.select("nav.drinkscategories a[data-drinkcat]"):
            for svg in a.find_all("svg"):
                svg.decompose()
            if self.text(a):
                series[a["data-drinkcat"]] = self.text(a)
        rows: dict[str, tuple[str, str]] = {}  # name -> (series label, item url)
        for li in soup.select("ul.drinkslist > li"):
            name = self.text(li.find("span"))
            if not name:
                continue
            ids = [c[5:] for c in li.get("class", []) if c.startswith("dcat-")]
            labels = [series.get(i, f"dcat-{i}") for i in ids]
            label = " / ".join(labels)
            if name in rows and (rows[name][0] or not label):
                continue  # duplicate entry: keep the copy that carries a series
            a = li.find("a", href=True)
            rows[name] = (label, a["href"] if a else src)
        skipped = []
        for name, (label, _href) in rows.items():
            if DESSERT_RE.search(name):
                skipped.append(name)
                continue
            self.add_item(name, raw_category=label, source_url=src)
        if not self.result.menu:
            self.issue("no drinks parsed on /zh/menu/")
        if skipped:
            self.issue(f"skipped non-drink desserts: {', '.join(skipped)}")
        missing = [n for n, (lab, _h) in rows.items() if not lab and not DESSERT_RE.search(n)]
        if missing:
            self.issue(f"drinks without a series class on /zh/menu/: {', '.join(missing)}")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        res = self.fetcher.fetch(STORE_URL)  # the probe's 403 is cached -> no new request
        if res.ok:
            self.result.store_sources.append(STORE_URL)
            self.issue(f"{STORE_URL} now answers {res.status}, but its store markup has not been "
                       "mapped -- inspect the cached page and extend this module")
            return
        challenge = "Just a moment" in res.text
        self.issue(f"stores not scraped: {STORE_URL} returns HTTP {res.status}"
                   f"{' (Cloudflare JavaScript challenge)' if challenge else ''} and /en/locations/ "
                   "needs JavaScript; the challenge is not bypassed and not retried")
