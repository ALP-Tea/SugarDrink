"""可不可熟成紅茶 (kebuke.com) -- official WordPress site.

Menu: https://kebuke.com/menu/ is server-rendered; every item carries one price <p>
per regional tab (v-if="currentTab === '<region>'"):
    taipei_keelung_outlying = 北部及離島 (used, per the north-L rule)
    other_regions = 其他地區, department_store = 商場特規店
Price text looks like "中：35 / 大：40" or "大：50". Cake items ("cake") are skipped.
Stores: the store finder is filled by POST wp-admin/admin-ajax.php (no static list) -> not scraped.
"""
import json
import re

from scrapers.base import BrandScraper

NORTH, OTHER = "taipei_keelung_outlying", "other_regions"
REGION_LABEL = {NORTH: "北部及離島", OTHER: "其他地區"}
M_RE, L_RE = re.compile(r"中[：:]\s*(\d{2,3})"), re.compile(r"大[：:]\s*(\d{2,3})")


class Kebuke(BrandScraper):
    brand_name = "可不可熟成紅茶"
    slug = "kebuke"
    homepage = "https://kebuke.com/"
    MENU_URL = "https://kebuke.com/menu/"

    def scrape_menu(self):
        soup, _ = self.get(self.MENU_URL, kind="menu")
        if soup is None:
            return
        for block in soup.select("div.page-menu__product"):
            category = self.text(block.select_one("p.page-menu__product-title"))
            for item in block.select("div.menu-item"):
                vshow = item.get("v-show", "")
                if re.search(r'"cake"\s*===\s*"cake"', vshow):
                    continue  # bakery item, not a drink
                avail = {}
                m = re.search(r"\(\{(.*?)\}\[currentTab\]", vshow)
                if m:
                    try:
                        avail = json.loads("{" + m.group(1) + "}")
                    except json.JSONDecodeError:
                        avail = {}
                prices = {}
                for p in item.select("p.menu-item__price"):
                    rm = re.search(r"currentTab === '(\w+)'", p.get("v-if", ""))
                    if rm:
                        prices[rm.group(1)] = self.text(p)
                region = NORTH if NORTH in prices else (OTHER if OTHER in prices else "")
                txt = prices.get(region, "")
                pm, pl = M_RE.search(txt), L_RE.search(txt)
                name_el = item.select_one("p.menu-item__name")
                for icon in name_el.select("icon") if name_el else []:
                    icon.decompose()
                note = "" if region == NORTH else f"no 北部 price; used {REGION_LABEL.get(region, 'none')}"
                if avail and not avail.get(NORTH, True):
                    note = (note + "; " if note else "") + "not sold in 北部及離島"
                self.add_item(
                    self.text(name_el), raw_category=category,
                    price_m=int(pm.group(1)) if pm else None, price_l=int(pl.group(1)) if pl else None,
                    sizes="M/L" if pm and pl else ("L" if pl else ("M" if pm else "")),
                    price_region=REGION_LABEL.get(region, ""), note=note, source_url=self.MENU_URL,
                )

    def scrape_stores(self):
        self.issue("stores not scraped: store finder is loaded via POST admin-ajax (no static list)")
