"""先喝道 TAO TAO TEA (taotaotea.com.tw) -- official Shopline site, static HTML.

Menu: /pages/drinks ("全飲品Menu"). After the "飲 品 介 紹" heading every series is an
      h3.text-block__title (莊 園 好 茶, 英 式 鮮 奶 茶, ...) followed by a gallery of image
      links (a.gallery__link) to one static page per drink (/pages/ceylon-black-tea ...).
      The series menu itself is images, so the drink name is read from each drink page
      (og:title / first line of #Content); the page also prints the cup size of its
      nutrition line ("大杯(L)：總糖量..."), used for `sizes`. The 加料 (toppings) series and
      off-site links (nidin ordering, franchise) are skipped. /pages/calories is images only.
      Prices: the menu / drink pages print none. Two official launch pages print a price
      next to drink + size and are used only for those drinks:
        /pages/green-plum-taiwan-spring-oolong  "青梅四季春 (L) $50"
        /pages/summer-mango-mission             "中杯 M｜65 元、大杯 L｜75 元" per product,
                                                in the order the intro names the products.
      Merchandise prices ($99 magnets ...) on /pages/news are ignored.
Stores: /pages/北部門市, 中部門市, 南部門市, 東部門市 (海外門市 skipped: overseas).
      Each store is a div.Grid-text-item: title "先喝道｜<店名>", content <p> "門市地址 <address>".
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
BASE = "https://www.taotaotea.com.tw"
MENU_URL = BASE + "/pages/drinks"
REGION_PAGES = ("北部門市", "中部門市", "南部門市", "東部門市")
PRICE_PAGES = (BASE + "/pages/green-plum-taiwan-spring-oolong", BASE + "/pages/summer-mango-mission")
MENU_START, TOPPING_SERIES = "飲品介紹", "加料"
CJK_SPACE_RE = re.compile(r"(?<=[㐀-鿿＀-￯])\s+(?=[㐀-鿿＀-￯])")
# "青梅四季春 (L) $50", "鹹酸甜麻粿（青梅口味）(L) $65"
INLINE_PRICE_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<size>[ML])\)\s*\$\s*(?P<price>\d{2,3})\s*$")
# "中杯 M｜65 元、大杯 L｜75 元"
ML_BLOCK_RE = re.compile(r"中杯\s*M\s*[｜|]\s*(\d{2,3})\s*元\s*[、,，]\s*大杯\s*L\s*[｜|]\s*(\d{2,3})\s*元")
QUOTED_RE = re.compile(r"「([^」]{2,20})」")


def squash(s: str) -> str:
    """Remove decorative letter-spacing between CJK characters ("莊 園 好 茶" -> "莊園好茶")."""
    return CJK_SPACE_RE.sub("", clean_text(s))


def key(s: str) -> str:
    return re.sub(r"[\s()（）]", "", halfwidth(s or ""))


class Taotaotea(BrandScraper):
    brand_name = "先喝道"
    slug = "taotaotea"
    homepage = BASE + "/"

    def get(self, url, *, kind="", **kw):
        """Source policy: a host whose robots.txt fully disallows an Anthropic AI agent (ClaudeBot,
        anthropic-ai, Claude-Web, Claude-User, Claude-SearchBot) gets no further requests; only
        pages that are already cached are used."""
        self.fetcher.allowed(url)  # cache-first: makes sure the host's robots.txt is cached
        if ai_blocked_agents(urlsplit(url).netloc):
            if AI_POLICY_ISSUE not in self.result.issues:
                self.issue(AI_POLICY_ISSUE)
            f, params = self.fetcher, kw.get("params")
            if not any(f._load_cached(f._stem(ns, "GET", url, params, None), url)
                       for ns in (f.namespace, *f.fallback_namespaces)):
                return None, FetchResult(url, url, -1, "", b"", False, None, AI_POLICY_ISSUE)
        return super().get(url, kind=kind, **kw)

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        soup, _ = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        content = soup.select_one("#Content")
        if content is None:
            self.issue("drinks page has no #Content")
            return
        series, started, links = "", False, []
        for el in content.select("h3.text-block__title, a.gallery__link"):
            if el.name == "h3":
                series = squash(el.get_text(" "))
                started = started or series == MENU_START
                continue
            href = el.get("href", "")
            if not started or series in (MENU_START, TOPPING_SERIES) or not href.startswith(BASE + "/pages/"):
                continue
            if href not in [h for h, _ in links]:
                links.append((href, series))
        if not links:
            self.issue("no drink links found on /pages/drinks")
            return
        drinks: list[tuple[str, str, str, str]] = []  # (name, series, sizes, url)
        seen: set[str] = set()
        for href, cat in links:
            dsoup, _ = self.get(href, kind="menu")
            if dsoup is None:
                continue
            og = dsoup.select_one('meta[property="og:title"]')
            name = clean_text(og.get("content", "")) if og else ""
            body = dsoup.select_one("#Content")
            lines = [clean_text(x) for x in body.get_text("\n").split("\n") if clean_text(x)] if body else []
            if not name and lines:
                name = lines[0]
            if not name or name in seen:
                continue
            seen.add(name)
            text = " ".join(lines)
            has_m = bool(re.search(r"中杯\s*[(（]M[)）]", text))
            has_l = bool(re.search(r"大杯\s*[(（]L[)）]", text))
            drinks.append((name, cat, "M/L" if has_m and has_l else ("L" if has_l else ("M" if has_m else "")), href))
        prices = self._launch_prices({key(n) for n, *_ in drinks})
        for name, cat, sizes, href in drinks:
            p = prices.get(key(name), {})
            self.add_item(name, raw_category=cat, price_m=p.get("M"), price_l=p.get("L"),
                          sizes=p.get("sizes") or sizes, note=f"price printed on {p['src']}" if p else "",
                          source_url=href)
        self.issue("menu/drink pages print no prices (series menus are images); "
                   f"{len(prices)} drink price(s) taken from official launch pages")

    def _launch_prices(self, known: set[str]) -> dict[str, dict]:
        """name-key -> {"M"/"L": int, "sizes": str, "src": url} for drinks whose price is printed
        on a launch page together with the cup size. Only names of menu drinks are accepted."""
        out: dict[str, dict] = {}
        for url in PRICE_PAGES:
            soup, _ = self.get(url, kind="menu")
            body = soup.select_one("#Content") if soup is not None else None
            if body is None:
                continue
            for t in body(["script", "style"]):
                t.decompose()
            lines = [clean_text(halfwidth(x)) for x in body.get_text("\n").split("\n") if clean_text(x)]
            for ln in lines:  # name, size and price on one line
                m = INLINE_PRICE_RE.match(ln)
                if not m:
                    continue
                if key(m.group("name")) in known:
                    out[key(m.group("name"))] = {m.group("size"): int(m.group("price")),
                                                 "sizes": m.group("size"), "src": url}
                else:
                    self.issue(f"{url}: priced name not on the drinks menu, skipped: {m.group('name')}")
            text = "\n".join(lines)
            blocks = ML_BLOCK_RE.findall(text)
            if not blocks:
                continue
            # one "中杯 M｜.. 元、大杯 L｜.. 元" block per product, in the order the intro names them
            names: list[str] = []
            for n in QUOTED_RE.findall(text):
                if key(n) in known and n not in names:
                    names.append(n)
            if len(names) == len(blocks):
                for n, (pm, pl) in zip(names, blocks):
                    out[key(n)] = {"M": int(pm), "L": int(pl), "sizes": "M/L", "src": url}
            else:
                self.issue(f"{url}: {len(blocks)} price blocks vs {len(names)} menu names quoted; prices skipped")
        return out

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        for region in REGION_PAGES:
            url = f"{BASE}/pages/{region}"
            soup, _ = self.get(url, kind="store")
            if soup is None:
                continue
            n = 0
            for item in soup.select("div.Grid-text-item"):
                title = clean_text(item.select_one("div.Grid-item-title").get_text("")) \
                    if item.select_one("div.Grid-item-title") else ""
                if "｜" not in title:
                    continue
                name = title.split("｜", 1)[1].strip()
                ps = item.select("div.Grid-item-content p")
                addr = ""
                for i, p in enumerate(ps):
                    t = clean_text(p.get_text(""))
                    if "門市地址" in t:
                        addr = t.split("門市地址", 1)[1].strip()
                        if not addr and i + 1 < len(ps):
                            addr = clean_text(ps[i + 1].get_text(""))
                        break
                if name and addr:
                    self.add_store(name, addr, source_url=url, note=f"page: {region}")
                    n += 1
            if n == 0:
                self.issue(f"no stores parsed from {url}")
