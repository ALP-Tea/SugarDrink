"""大苑子 (dayungs.com) -- official WordPress / Elementor site.

Menu:   所有飲品 = one page per series, linked from the product tab bar:
        home/product/{seasonal, fruitjuice, sweet, (果茶系列 = home/product/), milk, teamilk,
        special, red-bull, winter-limited}/. Each page has a top-section h2 = series label
        (著時必喝, 鮮搾果汁(無咖啡因), 冰釀銀耳, 果茶系列, 許慶良鮮乳, 茶奶系列, 特調系列, 品牌聯名,
        冬季限定) and one inner column per drink (image + h2 = drink name).
        distinctive_product/ (特色飲品) adds seasonal signature drinks as
        "<label><br>name、name" headings (春季限定(約2月-5月期間), 招牌飲品, ...); only names not
        already found are added from it. Regional prefixes like "北部限定-" go to `note`.
        The price lists (item_list-html/ 北部, _2 中部, _3 南部, _4 東部) are JPG images ->
        no prices in text.
Stores: retail-html/{north,middle,south,east}/ only embed an iframe
        (dayungs-vip.eilis-ai.com/shopInfo?...&district=北部), a Vue single-page app whose data
        is loaded by JavaScript -> no static store list; stores are not scraped.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from common.textnorm import clean_text
from scrapers.base import BrandScraper

BASE = "https://www.dayungs.com/"
ALL_DRINKS_URL = BASE + "home/product/seasonal/"
DISTINCTIVE_URL = BASE + "distinctive_product/"
REGION_PREFIX_RE = re.compile(r"^((?:北部|中部|南部|東部)限定)\s*[-－–]\s*")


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


class Dayungs(BrandScraper):
    brand_name = "大苑子"
    slug = "dayungs"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def add_drink(self, name: str, series: str, url: str, index: dict[str, int]) -> None:
        name = clean_text(name)
        note = ""
        m = REGION_PREFIX_RE.match(name)
        if m:
            name, note = name[m.end():], m.group(1)
        if not name:
            return
        if name in index:
            prev = self.result.menu[index[name]]
            if series and series != prev.raw_category and series not in prev.note:
                prev.note = (prev.note + "; " if prev.note else "") + f"also listed in {series}"
            return
        index[name] = len(self.result.menu)
        self.add_item(name, raw_category=series, note=note, source_url=url)

    def scrape_menu(self):
        soup, _ = self.get(ALL_DRINKS_URL, kind="menu")
        if soup is None:
            return
        pages: list[tuple[str, str]] = []
        for a in soup.select("a[href*='/home/product/']"):
            url, label = self.abs(BASE, a["href"]).split("?")[0], self.text(a)
            if "lang=" in a["href"] or not label or label in ("所有飲品", "飲品專區", "繁體中文"):
                continue
            if url not in [u for u, _ in pages]:
                pages.append((url, label))
        pages.sort(key=lambda p: p[0] == ALL_DRINKS_URL)  # 著時必喝 is a seasonal showcase: read last
        index: dict[str, int] = {}
        for url, label in pages:
            psoup = soup if url == ALL_DRINKS_URL else self.get(url, kind="menu")[0]
            if psoup is None:
                continue
            for sec in psoup.select("section.elementor-top-section"):
                heads = [self.text(h) for h in sec.select("h2.elementor-heading-title")
                         if h.find_parent(class_="elementor-inner-section") is None]
                cols = [c for c in sec.select("div.elementor-inner-column") if c.select_one("img")]
                if not cols:
                    continue
                series = heads[-1] if heads else label
                for col in cols:
                    h2 = col.select_one("h2.elementor-heading-title")
                    if h2 is not None:
                        self.add_drink(self.text(h2), series, url, index)
        dsoup, _ = self.get(DISTINCTIVE_URL, kind="menu")
        for h2 in (dsoup.select("h2.elementor-heading-title") if dsoup else []):
            if h2.find("br") is None:
                continue
            lines = [clean_text(x) for x in h2.get_text("\n").splitlines() if clean_text(x)]
            if len(lines) < 2:
                continue
            for name in re.split(r"[、，,]", " ".join(lines[1:])):
                if name.strip():
                    self.add_drink(name, lines[0], DISTINCTIVE_URL, index)
        if self.result.menu:
            self.issue("menu: price lists (item_list-html/, _2, _3, _4) are JPG images -> names only, no prices")
        else:
            self.issue("menu: no drink names parsed")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, _ = self.get(BASE + "retail-html/north/", kind="store")
        iframe = soup.select_one("div.iframe-container iframe[src], iframe[src*='shopInfo']") if soup else None
        where = iframe["src"].split("?")[0] if iframe else "a JavaScript widget"
        self.issue(f"stores not scraped: retail-html/<region>/ only embeds {where} (Vue single-page app, "
                   "store data loaded by JavaScript) -- no static store list on the official site")
