"""上宇林 (shangyulin.com.tw) -- official PHP site (Dake CMS).

Menu:   product.php?main=<id> -- one page per series (頂級茶道系列, 純天然鮮乳系列, 濃郁雪浮系列,
        高山冷泡茶, 口感鮮茶系列, 養生熱飲系列, 新品介紹); drink names in li.item p.card-title.
        product.php (所有商品, paginated) is read last to catch drinks not in any series.
        The price spans of the shop template are hidden placeholders ("0", class d-none) and
        the 線上菜單 (about.php?item=1..3, regional tabs) are JPG images -> no prices in text.
        A drink listed in several series keeps its first (non-新品) series; the others go to note.
Stores: location.php?&page=<n> -- all stores, 10 per page ("Page 1/6"); ul.store_list > li:
        div.info-title = name, first div.info-others p = address. Overseas rows (美國) skipped.
        When an address is printed without its city, an unambiguous city word in the store
        name (台南, 台北, ...) is passed as hint_city.
"""
import re
from urllib.parse import urlsplit

from common.http_client import PoliteFetcher
from scrapers.base import BrandScraper

BASE = "https://www.shangyulin.com.tw/"
PRODUCT_URL = BASE + "product.php"
LOCATION_URL = BASE + "location.php"
CJK_RE = re.compile(r"[一-鿿]")
CITY_HEAD_RE = re.compile(r"^.{1,3}[市縣]")
# unambiguous city words used in store names (新竹 / 嘉義 are skipped: city or county)
NAME_CITY = {"基隆": "基隆市", "台北": "台北市", "新北": "新北市", "桃園": "桃園市", "苗栗": "苗栗縣",
             "台中": "台中市", "彰化": "彰化縣", "台南": "台南市", "高雄": "高雄市", "宜蘭": "宜蘭縣",
             "金門": "金門縣"}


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


class Shangyulin(BrandScraper):
    brand_name = "上宇林"
    slug = "shangyulin"
    homepage = BASE

    def __init__(self, fetcher=None):
        super().__init__(fetcher or AIRobotsFetcher(namespace=f"brands/{self.slug}"))
        if isinstance(self.fetcher, AIRobotsFetcher) and self.fetcher.ai_blocked(self.homepage):
            self.issue("robots.txt disallows Anthropic AI agents")

    def page_urls(self, soup, base_url: str) -> list[str]:
        """Other listing pages of a paginated list (a.next / li[onclick] / Page x/N)."""
        hrefs = [a["href"] for a in soup.select("a.btn[href*='page=']")]
        hrefs += re.findall(r"href='([^']*page=\d+[^']*)'", " ".join(el.get("onclick", "")
                                                                    for el in soup.select("[onclick*='page=']")))
        urls = []
        for h in hrefs:
            if "sort=" in h or "product_" in h:
                continue
            u = self.abs(base_url, h)
            if re.search(r"[?&]page=1(?!\d)", u) or u in urls:
                continue
            urls.append(u)
        return urls

    def read_list(self, url: str, kind: str, parse, max_pages: int = 20) -> None:
        todo, done = [url], set()
        while todo and len(done) < max_pages:
            u = todo.pop(0)
            if u in done:
                continue
            done.add(u)
            soup, _ = self.get(u, kind=kind)
            if soup is None:
                continue
            parse(soup, u)
            for nxt in self.page_urls(soup, u):
                if nxt not in done and nxt not in todo:
                    todo.append(nxt)

    # ------------------------------------------------------------------ menu
    def scrape_menu(self):
        soup, _ = self.get(PRODUCT_URL, kind="menu")
        if soup is None:
            return
        series: list[tuple[str, str]] = []
        for a in soup.select("a[href*='product.php?main=']"):
            item = (self.abs(PRODUCT_URL, a["href"]), self.text(a))
            if item[1] and item not in series:
                series.append(item)
        series.sort(key=lambda s: "新品" in s[1])  # new-product list last: base series wins
        index: dict[str, int] = {}

        def collect(label: str):
            def parse(psoup, url):
                for p in psoup.select("li.item p.card-title"):
                    name = self.text(p)
                    if not name:
                        continue
                    if name in index:
                        prev = self.result.menu[index[name]]
                        if label and label != prev.raw_category and label not in prev.note:
                            prev.note = (prev.note + "; " if prev.note else "") + f"also listed in {label}"
                        continue
                    index[name] = len(self.result.menu)
                    self.add_item(name, raw_category=label, source_url=url,
                                  note="" if label else "listed only in 所有商品")
            return parse

        for url, label in series:
            self.read_list(url, "menu", collect(label))
        self.read_list(PRODUCT_URL, "menu", collect(""))
        if self.result.menu:
            self.issue("menu: prices not in text (線上菜單 about.php is JPG; product pages show hidden '0' "
                       "placeholders) -> names only")
        else:
            self.issue("menu: no product names parsed")

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        seen = set()

        def parse(soup, url):
            for li in soup.select("ul.store_list > li"):
                name = self.text(li.select_one("div.info-title"))
                addr_el = li.select_one("div.info-others p")
                addr = self.text(addr_el)
                if not name or not addr or not CJK_RE.search(addr) or "美國" in addr:
                    continue  # overseas store
                if (name, addr) not in seen:
                    seen.add((name, addr))
                    hint = ""
                    if not CITY_HEAD_RE.match(addr):  # address printed without its city
                        hint = next((c for k, c in NAME_CITY.items() if k in name), "")
                    self.add_store(name, addr, hint_city=hint, source_url=url,
                                   note="hint_city from store name" if hint else "")

        self.read_list(LOCATION_URL, "store", parse, max_pages=30)
        if not self.result.stores:
            self.issue("stores: no store blocks parsed")
