"""迷客夏 Milksha (milksha.com) -- official PHP site.

Menu: products.php lists every series: div.products_box h3 = series name (+ English <span>),
      the following ul li a = drink name, linking to products_detail.php?cID=<series id>.
      Each series page products_detail.php?cID=<n> repeats the drinks as
      div.products_box2 div.col-md-7 h3 = drink name + one <span> per printed cup size
      (M / L). The 嚼對配料 (toppings) series is skipped (not drinks).
      Prices are printed only in the PDF menus under /upload/price/, which robots.txt
      disallows (Disallow: /upload/) -> no prices.
Stores: store.php links one page per country/region; store_detail.php?uID=1 (台灣) lists
      every Taiwan store statically: div.store_box > h3 = store name, first <p> = address.
      Some names carry a "❄️" marker (no legend on the page): stripped from the name and
      kept in note.
"""
import re
from urllib.parse import parse_qs, urlsplit

from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

BASE = "https://www.milksha.com/"
SNOWFLAKE_RE = re.compile(r"\s*❄️?\s*")


def _norm(s: str) -> str:
    return clean_text(halfwidth(s or ""))


class Milksha(BrandScraper):
    brand_name = "迷客夏"
    slug = "milksha"
    homepage = BASE

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        index_url = BASE + "products.php"
        soup, _ = self.get(index_url, kind="menu")
        if soup is None:
            return
        series: list[tuple[str, str, list[str]]] = []  # (series name, cID, drink names)
        skipped = []
        for h3 in soup.select("div.products_box h3"):
            span = h3.find("span")
            en = self.text(span)
            if span:
                span.extract()
            name = self.text(h3)
            ul = h3.find_next_sibling("ul")
            if not name or ul is None:
                continue
            if "配料" in name or en.lower() == "toppings":
                skipped.append(name)
                continue
            cid, drinks = "", []
            for a in ul.select("li a[href]"):
                q = parse_qs(urlsplit(a["href"]).query)
                cid = cid or q.get("cID", [""])[0]
                if _norm(a.get_text(" ")):
                    drinks.append(_norm(a.get_text(" ")))
            series.append((name, cid, drinks))
        if not series:
            self.issue("no series parsed on products.php")
            return

        seen: set[str] = set()
        for cat, cid, drinks in series:
            sizes: dict[str, str] = {}
            detail_order: list[str] = []
            detail_url = f"{BASE}products_detail.php?cID={cid}" if cid else ""
            if detail_url:
                dsoup, _ = self.get(detail_url, kind="menu")
                for h3 in dsoup.select("div.products_box2 div.col-md-7 h3") if dsoup else []:
                    marks = [self.text(s) for s in h3.find_all("span")]
                    for s in h3.find_all("span"):
                        s.extract()
                    dname = _norm(h3.get_text(" "))
                    if dname:
                        detail_order.append(dname)
                        sizes[dname] = "/".join(m for m in marks if m in ("M", "L"))
            # products.php order first, then anything that only appears on the series page
            for dname in drinks + [d for d in detail_order if d not in drinks]:
                if dname in seen:
                    continue
                seen.add(dname)
                on_detail = dname in sizes
                note = "" if on_detail or not detail_url else "not on series page (no size info)"
                if "家庭號" in dname:
                    note = (note + "; " if note else "") + "family-size bottle"
                self.add_item(dname, raw_category=cat, sizes=sizes.get(dname, ""), note=note,
                              source_url=detail_url if on_detail else index_url)
        if skipped:
            self.issue(f"skipped non-drink series: {', '.join(skipped)}")
        self.issue("prices not scraped: only in PDF menus under /upload/price/ (robots.txt: Disallow /upload/)")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        index_url = BASE + "store.php"
        soup, _ = self.get(index_url, kind="store")
        tw_url = BASE + "store_detail.php?uID=1"
        if soup is not None:
            for a in soup.select("a[href*='store_detail.php']"):
                if self.text(a) in ("台灣", "臺灣"):
                    tw_url = self.abs(BASE, a["href"])
                    break
        tsoup, _ = self.get(tw_url, kind="store")
        if tsoup is None:
            return
        seen: set[tuple[str, str]] = set()
        for box in tsoup.select("div.store_box"):
            raw_name = self.text(box.select_one("h3"))
            addr = self.text(box.select_one("p"))
            name = SNOWFLAKE_RE.sub(" ", raw_name).strip()
            if not name or not addr or (name, addr) in seen:
                continue
            seen.add((name, addr))
            note = "❄️ marker on official list" if name != raw_name else ""
            self.add_store(name, addr, source_url=tw_url, note=note)
        if not self.result.stores:
            self.issue(f"no stores parsed on {tw_url}")
