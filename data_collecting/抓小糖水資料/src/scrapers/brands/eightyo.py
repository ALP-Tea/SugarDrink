"""八曜和茶 Hachiyo (8yotea.com) -- official WordPress site (Revolution Slider / image layouts).

Menu:   menu/ shows the full menu only as a JPG (wp-content/uploads/1204_menu.jpg); its series
        links (8a01/ 和風茶系列 ... 8f01/ 乳酸樂多系列) redirect to the homepage. Drink names
        that do exist as text on the official site are collected:
        * the site-wide pop-up (div.pum-container, read from menu/): "🍓 <name>｜<style>"
          paragraphs of the current campaign series (「莓幻馬戲團」草莓系列);
        * the 不凡之作 product pages (jasmine505/, premium_white/, probiotics/, premiumpeanut/,
          strawberrysogood/): an image alt text "「茉妃505」系列產品包含：A、B（x/y）、C" and the
          page copy "推出兩隻新飲品「A」、「B」". Variants printed in brackets go to `note`.
        No prices are printed in text -> price fields stay empty.
Stores: address/ is a Revolution Slider whose store cards are PNG images with Google-Maps
        buttons; no store name or address exists as text -> stores are not scraped.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

BASE = "https://8yotea.com/"
MENU_URL = BASE + "menu/"
ADDRESS_URL = BASE + "address/"
PRODUCT_PAGES = ("jasmine505/", "premium_white/", "probiotics/", "premiumpeanut/", "strawberrysogood/")
ALT_LIST_RE = re.compile(r"「(.+?)」\s*系列產品包含[:：]\s*(.+)")
NEW_DRINKS_RE = re.compile(r"新飲品\s*((?:「[^」]+」[、，,\s]*)+)")
POPUP_SERIES_RE = re.compile(r"「(.+?)」\s*([^\s「」]*系列)")
VARIANT_RE = re.compile(r"[（(]([^）)]*)[）)]")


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


class Eightyo(BrandScraper):
    brand_name = "八曜和茶"
    slug = "eightyo"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def add_drink(self, raw_name: str, series: str, url: str, note: str = "") -> None:
        name = clean_text(halfwidth(raw_name))
        variants = VARIANT_RE.findall(name)
        if variants:
            name = clean_text(VARIANT_RE.sub(" ", name))
            note = "; ".join([f"printed variants: {v}" for v in variants] + ([note] if note else []))
        if name and name not in self.seen:
            self.seen.add(name)
            self.add_item(name, raw_category=series, note=note, source_url=url)

    def scrape_menu(self):
        self.seen: set[str] = set()
        soup, _ = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        # series pages listed on menu/ -- check whether they still exist
        series_links = []
        for a in soup.select("a[href]"):
            label, href = self.text(a), a["href"]
            if label.endswith("系列") and re.search(r"8yotea\.com/8[a-z]\d+/?$", href) and href not in series_links:
                series_links.append(href)
        redirected = []
        for href in series_links:
            psoup, res = self.get(href)
            if psoup is not None and res.final_url.rstrip("/") == BASE.rstrip("/"):
                redirected.append(href.rstrip("/").rsplit("/", 1)[-1])
                if len(redirected) >= 2:  # dead links (each redirect costs a 1.8 MB homepage)
                    break
            else:
                self.issue(f"menu: series page {href} no longer redirects -- add a parser for it")
        # current campaign drinks in the site-wide pop-up
        popup = soup.select_one("div.pum-container")
        if popup is not None:
            title = self.text(popup.select_one("div.pum-title"))
            sm = POPUP_SERIES_RE.search(title)
            series = f"{sm.group(1)} {sm.group(2)}" if sm else title
            for p in popup.select("div.pum-content p"):
                parts = [self.text(s) for s in p.select("strong")]
                parts = [x for x in parts if x]
                if not parts or not parts[0].startswith("🍓"):
                    continue
                line = clean_text(" ".join(parts).lstrip("🍓"))
                name, _, style = line.partition("｜")
                self.add_drink(name, series, MENU_URL, note=clean_text(style))
        # 不凡之作 product pages
        for path in PRODUCT_PAGES:
            url = BASE + path
            psoup, _ = self.get(url, kind="menu")
            if psoup is None:
                continue
            page_title = self.text(psoup.title).split(" | ")[0] if psoup.title else ""
            for img in psoup.select("img[alt]"):
                am = ALT_LIST_RE.search(img.get("alt", ""))
                if am:
                    for item in re.split(r"[、，,]", am.group(2)):
                        self.add_drink(item, f"{am.group(1)}系列", url, note="listed in image alt text")
            body = clean_text(psoup.get_text(" "))
            for nm in NEW_DRINKS_RE.finditer(body):
                for name in re.findall(r"「([^」]+)」", nm.group(1)):
                    self.add_drink(name, page_title, url)
        msg = "menu: full menu only as JPG (menu/ 1204_menu.jpg), no prices in text"
        if redirected:
            msg += f"; series pages {', '.join(redirected)} redirect to the homepage"
        self.issue(msg + f"; {len(self.result.menu)} drink names from the pop-up and product pages")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, _ = self.get(ADDRESS_URL, kind="store")
        if soup is None:
            return
        cards = len(soup.select("rs-layer[data-type=image], [data-type=image]"))
        maps = len(soup.select("a[href*='goo.gl/maps'], a[href*='g.page'], a[href*='maps.app.goo.gl']"))
        self.issue(f"stores not scraped: address/ shows store cards as images ({cards} image layers, "
                   f"{maps} Google-Maps buttons); no store name/address exists as text")
