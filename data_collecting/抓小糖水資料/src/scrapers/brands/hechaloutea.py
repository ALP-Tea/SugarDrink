"""鶴茶樓 (hechaloutea.com.tw) -- official WordPress site (Flatsome theme).

Stores: shops/?location=taiwan-area[&paged=<n>] -- the page's own GET filter form
        (臺灣據點; 海外據點 are excluded), 10 stores per page, WordPress pagination.
        Block div.store-item: span.store-name = name, span.store-address = address.
Menu:   drinks/ shows the 2026 menu only as JPG images (prices are not available as text).
        Drink names are read from the official 鶴茶樓 2.0 news posts, which are text:
        * new_hcl_{white,black,red}oolongtea_series/ -- one post per tea base; every drink
          is a "◖name◗" line inside div.entry-content; series = "<X>烏龍—系列" from the title;
        * new_hcl_2_07/ "二代菜單 ‧ 全系列" -- the menu's own series headings ("❙ 水果茶 — 系列")
          with a few drinks named under them; when a drink is named there, that printed-menu
          series is used as raw_category (otherwise the tea-base series of its post).
        No prices are printed in text -> price fields stay empty.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

BASE = "https://hechaloutea.com.tw/"
SHOPS_URL = BASE + "shops/?location=taiwan-area"
FULL_MENU_POST = BASE + "new_hcl_2_07/"
DRINK_RE = re.compile(r"^◖(.+?)◗\s*(.*)$")
SERIES_RE = re.compile(r"([一-鿿]{2,8})\s*[—–-]\s*系列")
CJK_RE = re.compile(r"[一-鿿]")


def entry_lines(soup) -> list[str]:
    body = soup.select_one("div.entry-content")
    if body is None:
        return []
    return [clean_text(x) for x in body.get_text("\n").splitlines() if clean_text(x)]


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


class Hechaloutea(BrandScraper):
    brand_name = "鶴茶樓"
    slug = "hechaloutea"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        """Series headings + their lines from the 二代菜單 ‧ 全系列 post."""
        soup, _ = self.get(FULL_MENU_POST, kind="menu")
        if soup is None:
            return []
        title = self.text(soup.select_one("h1.entry-title"))
        if "菜單" not in title:
            self.issue(f"menu: {FULL_MENU_POST} is no longer the full-menu post ({title[:40]})")
            return []
        sections: list[tuple[str, list[str]]] = []
        for line in entry_lines(soup):
            if line.startswith("❙"):
                sections.append((line.lstrip("❙ ").strip(), []))
            elif sections:
                sections[-1][1].append(line)
        return sections

    def scrape_menu(self):
        home, _ = self.get(BASE, kind="menu")
        if home is None:
            return
        posts = []
        for a in home.select("a[href*='_series']"):
            if a["href"] not in posts:
                posts.append(a["href"])
        if not posts:
            self.issue("menu: no tea-series posts linked from the homepage")
            return
        sections = self.menu_sections()

        def printed_series(name: str) -> str:
            for head, lines in sections:
                if "系列" not in head:
                    continue
                for line in lines:
                    line = re.sub(r"^[—–\-\s✦]*(主推)?[｜|]?\s*", "", line)
                    if line.startswith(name):
                        return re.sub(r"\s*[—–-]\s*", "", head)
            return ""

        seen = set()
        for url in posts:
            soup, _ = self.get(url, kind="menu")
            if soup is None:
                continue
            m = SERIES_RE.search(self.text(soup.select_one("h1.entry-title")))
            post_series = f"{m.group(1)}系列" if m else ""
            for line in entry_lines(soup):
                dm = DRINK_RE.match(line)
                if not dm:
                    continue
                name = clean_text(re.split(r"\s+[—–-]\s+", dm.group(1))[0])
                extra = clean_text(halfwidth(dm.group(2))).strip("()")
                if not name or not CJK_RE.search(name) or name in seen:
                    continue
                seen.add(name)
                menu_series = printed_series(name)
                notes = [f"tea-base post: {post_series}"] if menu_series and post_series else []
                if extra:
                    notes.insert(0, f"remark: {extra}")
                self.add_item(name, raw_category=menu_series or post_series, note="; ".join(notes),
                              source_url=url)
        if self.result.menu:
            self.issue("menu: prices only in the JPG menu on /drinks/ -> names from the 2.0 series news "
                       "posts, no prices")
        else:
            self.issue("menu: no drink names parsed from the series posts")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        todo, done, seen = [SHOPS_URL], set(), set()
        while todo and len(done) < 30:
            url = todo.pop(0)
            if url in done:
                continue
            done.add(url)
            soup, _ = self.get(url, kind="store")
            if soup is None:
                continue
            for item in soup.select("div.store-item"):
                name = self.text(item.select_one("span.store-name"))
                addr = self.text(item.select_one("span.store-address"))
                if not name or not addr or not CJK_RE.search(addr):  # overseas rows have Latin addresses
                    continue
                if (name, addr) not in seen:
                    seen.add((name, addr))
                    self.add_store(name, addr, source_url=url)
            for a in soup.select("a[href*='paged=']"):
                # hrefs look like /shops/page/3/?location=taiwan-area&paged=7 (only `paged` counts)
                pm = re.search(r"[?&]paged=(\d+)", a["href"])
                if not pm or "location=taiwan-area" not in a["href"]:
                    continue
                nxt = SHOPS_URL if pm.group(1) == "1" else f"{SHOPS_URL}&paged={pm.group(1)}"
                if nxt not in done and nxt not in todo:
                    todo.append(nxt)
        if not self.result.stores:
            self.issue("stores: no store blocks parsed")
