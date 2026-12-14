"""再睡5分鐘 NAP TEA (napteazzz.com) -- official Wix site, server-side rendered HTML.

Menu: /recommendations ("療癒飲品"). Seven Wix slideshow galleries, one per series; each
      gallery item prints the drink name (gallery-item-title) and an English name
      (gallery-item-description). The series headers are images whose file names are the
      labels ("2026新版菜單_躺著喝歐蕾.png" -> 躺著喝歐蕾); a gallery is paired with the
      header image directly above it using the grid row / left offset from the page CSS.
      LIMIT: the static HTML holds only the first 3 slides of each gallery (21 drinks) while
      the counters ("1/5", "1/7" ...) announce 39; the other slides are loaded by Wix's
      JavaScript from its page-data CDN and are not scraped. /recommendations/菜單menu and
      /茶飲資訊與產地表 are menu images only -> no prices in text.
Stores: /門市據點 -- one Wix rich-text element per store: "<店名>  (02)xxxx-xxxx  <address>".
      Only Taiwan addresses are kept (the 香港 stores on the same page are skipped).
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from common.http_client import FetchResult
from common.sources import ai_blocked_agents
from common.textnorm import clean_text
from scrapers.base import BrandScraper

AI_POLICY_ISSUE = "robots.txt disallows Anthropic AI agents"
BASE = "https://www.napteazzz.com"
MENU_URL = BASE + "/recommendations"
STORE_URL = BASE + "/門市據點"
TW_CITIES = ("台北市|臺北市|新北市|桃園市|台中市|臺中市|台南市|臺南市|高雄市|基隆市|新竹市|新竹縣|苗栗縣|"
             "彰化縣|南投縣|雲林縣|嘉義市|嘉義縣|屏東縣|宜蘭縣|花蓮縣|台東縣|臺東縣|澎湖縣|金門縣|連江縣")
ADDR_RE = re.compile(rf"(?:^|\s)((?:{TW_CITIES}).+)$")
PHONE_RE = re.compile(r"\(\d{2,4}\)\s*[\d\-]{6,}")
# [id="comp-xxx"], ... {position:relative;margin:...;left:92px;grid-area:2 / 1 / 3 / 2;...}
POS_RE = re.compile(r'\[id="(comp-[\w-]+)"\][^{]*\{[^}]*?left:(-?\d+)px;grid-area:(\d+)\s*/')
GALLERY = '[data-testid="slide-show-gallery"]'


class Napteazzz(BrandScraper):
    brand_name = "再睡5分鐘"
    slug = "napteazzz"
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
        soup, res = self.get(MENU_URL, kind="menu")
        if soup is None:
            return
        pos = {m.group(1): (int(m.group(3)), int(m.group(2))) for m in POS_RE.finditer(res.text)}
        seen: set[str] = set()
        announced = 0
        for sec in soup.select("section.wixui-section"):
            labels = []  # (label, comp id) of series header images in this section
            for img in sec.select("img[alt]"):
                alt = img.get("alt", "")
                if img.find_parent(attrs={"data-testid": "slide-show-gallery"}) or "菜單_" not in alt:
                    continue
                comp = img.find_parent(id=re.compile(r"^comp-"))
                if comp is not None:
                    labels.append((alt.rsplit(".", 1)[0].rsplit("_", 1)[-1].strip(), comp["id"]))
            for gal in sec.select(GALLERY):
                label = self._label_above(gal.get("id", ""), labels, pos)
                cnt = self.text(gal.select_one('[data-testid="gallery-counter"]'))
                m = re.search(r"/\s*(\d+)", cnt)
                announced += int(m.group(1)) if m else 0
                for item in gal.select('[data-testid="gallery-item-panel"]'):
                    name = self.text(item.select_one('[data-testid="gallery-item-title"]'))
                    en = self.text(item.select_one('[data-testid="gallery-item-description"]'))
                    if not name or name in seen:
                        continue
                    seen.add(name)
                    self.add_item(name, raw_category=label, note=f"en: {en}" if en else "", source_url=MENU_URL)
        if not self.result.menu:
            self.issue("no drinks parsed from /recommendations")
        elif announced > len(self.result.menu):
            self.issue(f"only {len(self.result.menu)} of {announced} drinks are in the static HTML (Wix slideshows "
                       "render 3 slides; the rest load via Wix JS page data) -> remaining drinks not scraped")
        self.issue("no prices in text: menu pages (/recommendations/菜單menu, /茶飲資訊與產地表) are images")

    @staticmethod
    def _label_above(gal_id: str, labels: list[tuple[str, str]], pos: dict) -> str:
        gp = pos.get(gal_id)
        best = None
        for name, cid in labels:
            lp = pos.get(cid)
            if gp is None or lp is None or lp[0] >= gp[0]:
                continue
            score = (gp[0] - lp[0], abs(gp[1] - lp[1]))  # nearest row above, then same column
            if best is None or score < best[0]:
                best = (score, name)
        return best[1] if best else ""

    # ---------------------------------------------------------------- stores
    def scrape_stores(self):
        soup, _ = self.get(STORE_URL, kind="store")
        if soup is None:
            return
        skipped = 0
        for el in soup.select('[data-testid="richTextElement"]'):
            text = clean_text(el.get_text(" "))
            m = ADDR_RE.search(text)
            if not m:
                skipped += bool(re.match(r"^香港.*?店", text))  # overseas store (name starts with 香港)
                continue
            name = clean_text(PHONE_RE.sub(" ", text[: m.start(1)]))
            if name.endswith("店"):
                self.add_store(name, m.group(1), source_url=STORE_URL)
        if not self.result.stores:
            self.issue("no stores parsed from /門市據點")
        if skipped:
            self.issue(f"skipped {skipped} overseas 香港 stores listed on the same page")
