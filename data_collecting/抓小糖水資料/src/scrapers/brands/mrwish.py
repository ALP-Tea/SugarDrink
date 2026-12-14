"""Mr. Wish 希望好茶 (mr-wish.com) -- official PHP site.

Stores: load_page/get_address_list/36/all/all[/<page>] -- the page's own GET search URL
        (navi_1_id 36 = 台灣 Taiwan; 35 = USA is excluded), 12 stores per page.
        Block a.address_wrap: div.address_box_title_wrap = name; address = the div.address_box_text
        with the map-pin icon (i.fa-wish-8). Rows whose address field is not an address are
        skipped with an issue. "(開店籌備中)" / "(不對外開放)" etc. move from the name to `note`.
Menu:   load_page/get_menu_page/1 (北部菜單), /2 (中南部菜單) and get_full_page/1 (咖啡因含量表)
        are JPG images only -> the regular menu and its prices are not available as text.
        The menu page's 推薦飲品 (RECOMMEND) slider links to official news posts
        (load_page/get_news_content/...) that name the featured drinks in text as
        "<drink>｜<description>" or "<drink>｜L $79". Those drinks are recorded with
        raw_category "推薦飲品"; a price is kept only when printed as "M/L $NN" next to the
        name (limited-time 嘗鮮價 promo prices are ignored).
robots.txt: the '*' group allows everything, but the file also has 'Disallow: /' groups for
        ClaudeBot, anthropic-ai and Claude-Web. Coordinator policy: such groups apply to this
        AI-run crawl -> no further requests to www.mr-wish.com; the module only re-parses the
        pages cached before the policy (AIRobotsFetcher) and records the issue
        'robots.txt disallows Anthropic AI agents'; the build step excludes this brand by default.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from common.textnorm import clean_text, halfwidth
from scrapers.base import BrandScraper

BASE = "https://www.mr-wish.com/"
MENU_URL = BASE + "load_page/get_menu_page"
STORE_URL = BASE + "load_page/get_address_list/36/all/all"
DRINK_WORDS = ("茶", "奶", "拿鐵", "檸", "柳橙", "荔枝", "果", "蓋", "冬瓜", "多多", "可可", "咖啡", "鮮乳", "牛乳")
MERCH_WORDS = ("罐", "袋", "杯", "周邊", "吸管", "券")
ITEM_RE = re.compile(r"^(?P<name>[^｜|\s$]{3,20})\s*[｜|]\s*(?P<rest>.*)$")
SIZE_PRICE_RE = re.compile(r"\b([ML])\s*\$\s*(\d{2,3})(?!\d)")
ADDR_RE = re.compile(r"[路街道巷弄號段]")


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


class Mrwish(BrandScraper):
    brand_name = "Mr. Wish"
    slug = "mrwish"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        soup, _ = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        self.issue("menu: 北部/中南部菜單 and 咖啡因含量表 are JPG images -> regular menu & prices not in text; "
                   "only drinks named in the menu page's 推薦飲品 news posts are recorded")
        posts = []
        for a in soup.select("a.main_product_slider_content_wrap[href*='get_news_content']"):
            if a["href"] not in [p for p, _ in posts]:
                posts.append((a["href"], self.text(a.select_one("div.main_product_text"))))
        seen = set()
        for url, headline in posts:
            psoup, _ = self.get(url, kind="menu")
            if psoup is None:
                continue
            lines: list[str] = []
            for raw in psoup.get_text("\n").splitlines():
                line = clean_text(halfwidth(raw))
                if not line:
                    continue
                if line.startswith(("｜", "|")) and lines:
                    lines[-1] += line  # "<strong>name</strong>｜description" split by the markup
                else:
                    lines.append(line)
            for line in lines:
                m = ITEM_RE.match(line)
                if not m:
                    continue
                name, rest = m.group("name"), m.group("rest")
                if not any(w in name for w in DRINK_WORDS) or any(w in name for w in MERCH_WORDS):
                    continue
                if name in seen:
                    continue
                seen.add(name)
                prices = {s: int(p) for s, p in SIZE_PRICE_RE.findall(rest[:20])}
                self.add_item(name, raw_category="推薦飲品", price_m=prices.get("M"), price_l=prices.get("L"),
                              sizes="/".join(s for s in ("M", "L") if s in prices),
                              note=f"featured in news post: {headline}", source_url=url)
        if not self.result.menu:
            self.issue("menu: no drink names found in the 推薦飲品 news posts")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        todo, done, seen = [STORE_URL], set(), set()
        while todo and len(done) < 30:
            url = todo.pop(0)
            if url in done:
                continue
            done.add(url)
            soup, _ = self.get(url, kind="store")
            if soup is None:
                continue
            for box in soup.select("a.address_wrap"):
                title = self.text(box.select_one("div.address_box_title_wrap"))
                icon = box.select_one("div.address_box_text i.fa-wish-8")  # map-pin icon = address line
                addr = self.text(icon.find_parent("div") if icon else box.select_one("div.address_box_text"))
                note = ""
                m = re.search(r"\s*[(（]([^)）]*)[)）]\s*$", title)
                if m:
                    title, note = title[: m.start()].strip(), m.group(1)
                if addr and (re.match(r"^\d{1,2}:\d{2}", addr) or not ADDR_RE.search(addr)):
                    self.issue(f"stores: {title} skipped -- its address field shows '{addr[:30]}' (not an address)")
                    continue
                if title and addr and (title, addr) not in seen:
                    seen.add((title, addr))
                    self.add_store(title, addr, source_url=url, note=note)
            for a in soup.select("a[href*='get_address_list/36/all/all/']"):
                nxt = self.abs(url, a["href"]).rstrip("/")
                if re.search(r"/all/all/1$", nxt):
                    continue  # page 1 == STORE_URL
                if nxt not in done and nxt not in todo:
                    todo.append(nxt)
        if not self.result.stores:
            self.issue("stores: no store blocks parsed")
