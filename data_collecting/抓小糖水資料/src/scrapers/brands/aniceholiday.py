"""一沐日 (aniceholiday.com.tw) -- official site (server-rendered PHP).

Stores: store?country=1&district=<id>[&page=<n>] -- the page's own GET filter form
        (district 3 = 北部門市, 1 = 中部門市, 2 = 南部門市; 12 stores per page, paginated).
        Block div.list07 dl: dt = store name, dd.addr = address (with city/district).
        The district ids come from the JSON the page embeds (const countries = [...]).
Menu:   beverages-menu is only a store selector; it embeds the same JSON with links to
        beverages/store/<id>, a server-rendered *text* menu per store:
        div.item-inner > h3 = series ("茶人 系列 原味茶"), li > h4 = drink, li > span = the
        single printed price (one cup size: ice 660 ml / hot 600 ml).
        Prices were identical for the 北部 and 中部 store menus checked during development,
        so one 北部門市 store (the first Taipei store in the list) is used as the reference.
        Skipped: 4公升的一沐日 (4-litre party barrels, not a cup drink) and 加好料 (toppings).
        Parenthesised remarks such as （固定糖度） / （無咖啡因） are moved to `note`.
"""
import json
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

BASE = "https://www.aniceholiday.com.tw/"
STORE_URL = BASE + "store"
MENU_URL = BASE + "beverages-menu"
SKIP_SERIES = ("4公升", "加好料")
PAREN_RE = re.compile(r"\(([^()]*)\)")


def embedded_countries(html: str) -> list[dict]:
    """The district/store JSON embedded in store / beverages-menu pages."""
    m = re.search(r"(?:const\s+countries|this\.data)\s*=\s*(\[.*?\])\s*;", html, re.S)
    if not m:
        return []
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return []


def split_remarks(name: str) -> tuple[str, str]:
    """'牡丹紅柚（固定糖度）' -> ('牡丹紅柚', '固定糖度')."""
    s = halfwidth(name)
    remarks = [clean_text(r) for r in PAREN_RE.findall(s) if clean_text(r)]
    return clean_text(PAREN_RE.sub(" ", s)), "; ".join(remarks)


# --- coordinator policy: robots.txt groups for Anthropic agents apply to this crawl ----------
AI_AGENTS = ("claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")


def robots_blocks_ai(body: str) -> bool:
    """True if a robots.txt group naming an Anthropic agent has 'Disallow: /'."""
    agents, in_rules = set(), False
    for raw in body.splitlines():
        key, _, val = raw.split("#", 1)[0].partition(":")
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if in_rules:
                agents, in_rules = set(), False
            agents.add(val.lower())
        elif key:
            in_rules = True
            if key == "disallow" and val == "/" and agents.intersection(AI_AGENTS):
                return True
    return False


class AIRobotsFetcher(PoliteFetcher):
    """PoliteFetcher that also obeys robots.txt groups for Anthropic agents: nothing new is
    requested from such a host, pages already cached are still served (fetch() reads the
    cache before it checks robots)."""

    def ai_blocked(self, url: str) -> bool:
        p = urlsplit(url)
        base = f"{p.scheme}://{p.netloc}"
        memo = self.__dict__.setdefault("_ai_memo", {})
        if base not in memo:
            res = self.fetch(base + "/robots.txt", namespace="_robots", check_robots=False)
            body = res.text if res.ok and "<html" not in res.text[:600].lower() else ""
            memo[base] = robots_blocks_ai(body)
        return memo[base]

    def allowed(self, url: str) -> bool:
        return not self.ai_blocked(url) and super().allowed(url)


class Aniceholiday(BrandScraper):
    brand_name = "一沐日"
    slug = "aniceholiday"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        soup, res = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        stores = []
        for country in embedded_countries(res.text):
            for district in country.get("districts", []):
                if "北部" in district.get("name", ""):
                    stores += district.get("stores", [])
        if not stores:
            self.issue("menu: no 北部門市 store found in beverages-menu JSON")
            return
        ref = next((s for s in stores if "台北" in s.get("name", "")), stores[0])
        url = self.abs(BASE, ref["url"])
        msoup, _ = self.get(url, kind="menu")
        if msoup is None:
            return
        seen = set()
        for box in msoup.select("div.item-inner"):
            h3 = box.find("h3")
            if h3 is None:
                continue
            series = clean_text(h3.get_text(" ")).replace(" 系列 ", "系列 ")
            if any(k in series for k in SKIP_SERIES):
                continue
            for li in box.select("li"):
                h4, span = li.find("h4"), li.find("span")
                if h4 is None or span is None:
                    continue
                name, remark = split_remarks(self.text(h4))
                price = self.text(span)
                if not name or name in seen:
                    continue
                seen.add(name)
                note = f"reference store: {ref['name']}"
                if remark:
                    note = f"remark: {remark}; " + note
                self.add_item(name, raw_category=series,
                              price_single=int(price) if price.isdigit() else None,
                              sizes="660ml" if price.isdigit() else "", note=note, source_url=url)
        if not self.result.menu:
            self.issue(f"menu: no drinks parsed from {url}")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, res = self.get(STORE_URL, kind="store")
        if soup is None:
            return
        districts = [(str(c["id"]), str(d["id"]), d.get("name", ""))
                     for c in embedded_countries(res.text) for d in c.get("districts", [])]
        if not districts:
            self.issue("stores: district list not found; only the default store page is read")
            districts = [("", "", "")]
        seen: set[tuple[str, str]] = set()
        for country_id, district_id, district_name in districts:
            first = f"{STORE_URL}?country={country_id}&district={district_id}" if district_id else STORE_URL
            todo, done = [first], set()
            while todo and len(done) < 30:
                url = todo.pop(0)
                if url in done:
                    continue
                done.add(url)
                psoup, _ = self.get(url, kind="store")
                if psoup is None:
                    continue
                for dl in psoup.select("div.list07 dl"):
                    name, addr = self.text(dl.find("dt")), self.text(dl.select_one("dd.addr"))
                    if name and addr and (name, addr) not in seen:
                        seen.add((name, addr))
                        self.add_store(name, addr, source_url=url, note=district_name)
                for a in psoup.select("a[href*='page=']"):
                    nxt = self.abs(url, a["href"])
                    if re.search(r"[?&]page=1(?!\d)", nxt):
                        continue  # page 1 == the first (un-paged) URL
                    if nxt not in done and nxt not in todo:
                        todo.append(nxt)
        if not self.result.stores:
            self.issue("stores: no store blocks parsed")
