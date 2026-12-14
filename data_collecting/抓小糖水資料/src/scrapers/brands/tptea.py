"""茶湯會 TP TEA (tw.tp-tea.com) -- official PHP site (iBest CMS).

Menu:   menu/index.php?index_m1_id=17&index_m2_id=<id> -- one page per store type
        (293 = 北區門市, 295 = 中區門市, 298 = 南區門市, 292 = 百貨門市, ... 輕食門市). Each page
        shows the price list only as a JPG ("2026_11月小DM_價目_北區(N)") plus a 菜單下載 link that
        serves the same image; sugar/index.php (飲品標示) has no text table either.
        -> no drink names or prices in text; the menu is left empty (issue recorded).
Stores: store/?index_m_id=1&city=<縣市> -- the page's own GET city filter (country 1 = 台灣;
        the default view lists 台中市 only). table.storeList tbody tr: td h3 a = store name,
        third td a = address. Store-type remarks such as "(輕食限定店)" / "(未來概念店)" are
        moved from the name to `note`; the page's city is passed as hint_city.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from scrapers.base import BrandScraper

BASE = "https://tw.tp-tea.com/"
MENU_URL = BASE + "menu/index.php"
STORE_URL = BASE + "store/"
REMARK_RE = re.compile(r"\s*[(（]([^()（）]*)[)）]\s*$")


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


class Tptea(BrandScraper):
    brand_name = "茶湯會"
    slug = "tptea"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        url = f"{MENU_URL}?index_m1_id=17&index_m2_id=293"  # 北區門市
        soup, _ = self.get(url, kind="menu")
        if soup is None:
            return
        intro = soup.select_one("div.drinkIntro")
        imgs = [img.get("alt") or img.get("title") or "" for img in (intro.select("img") if intro else [])]
        rows = intro.select("table tbody tr td") if intro else []
        priced_text = [self.text(td) for td in rows if re.search(r"\d{2,3}", self.text(td))]
        if imgs and not priced_text:
            self.issue(f"menu: 北區門市 menu is only a JPG image ({imgs[0]}); no text drink list on "
                       "tw.tp-tea.com (飲品標示 page has no text table either) -> menu left empty")
        else:
            self.issue("menu: menu page layout changed -- check div.drinkIntro for a text drink list")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, _ = self.get(STORE_URL, kind="store")
        if soup is None:
            return
        cities = [o["value"] for o in soup.select("select#data_city option[value]") if o["value"].strip()]
        if not cities:
            self.issue("stores: city list not found")
            return
        seen = set()
        for city in cities:
            src = f"{STORE_URL}?index_m_id=1&city={city}"
            csoup, _ = self.get(STORE_URL, kind="store", params={"index_m_id": "1", "city": city})
            if csoup is None:
                continue
            for tr in csoup.select("table.storeList tbody tr"):
                tds = tr.find_all("td", recursive=False)
                if len(tds) < 3:
                    continue
                name, addr = self.text(tds[0].select_one("h3") or tds[0]), self.text(tds[2])
                note = ""
                m = REMARK_RE.search(name)
                if m:
                    name, note = name[: m.start()].strip(), m.group(1)
                if name and addr and (name, addr) not in seen:
                    seen.add((name, addr))
                    self.add_store(name, addr, hint_city=city, source_url=src, note=note)
        if not self.result.stores:
            self.issue("stores: no store rows parsed")
