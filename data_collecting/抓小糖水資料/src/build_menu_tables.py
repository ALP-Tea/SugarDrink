"""Clean scraped menus -> processed brands / categories / products / product_categories.

Input : data/interim/menus/<slug>.csv, data/interim/stores/<slug>.csv, data/interim/summaries/<slug>.json
Output: data/processed/
    brands.csv              brand_name
    categories.csv          category_name   (the 5 fixed values of docx/SPEC.md: 純茶 奶類 果茶 調飲 其他)
    products.csv            product_id, brand_name, product_name, default_price
    product_categories.csv  product_id, category_name           (1-2 rows per product, rules in common/categories.py)
    products_detail.csv     traceability (raw category, printed prices, price_source, source_url)
    brand_sources.csv       per-brand source URLs and counts
Logs  : logs/menu_cleaning.log  (every filtered / renamed / merged row and every estimated price)

Price rule (products.default_price = large cup, L):
  1. printed L price (north column when the site shows regions)    -> official_L
  2. only one size printed (single-size drinks, bottles)            -> official_single_size
  3. only M printed  -> M + the brand's median (L-M) gap (else +10) -> estimated_from_M
  4. no printed price -> category model fitted on all printed L prices:
       median L of plain drinks of the same price group (tea / milk / fruit / coffee / herbal)
       + feature add-ons (fresh milk / foam / chewy / seasonal / premium fruit), learnt from the data
       x brand factor (learnt for brands that print prices; otherwise the price tier assumption in
         config/price_tiers.json, 1.0 when absent), rounded to 5, clipped 25..120
                                                                    -> estimated_model
  Printed prices outside 20..180 are treated as anomalies (logged, then estimated).
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from common.categories import STANDARD_CATEGORIES, classify, feature_flags, price_group
from common.io_utils import read_csv, write_csv
from common.paths import INTERIM_DIR, LOG_DIR, PROCESSED_DIR, SRC_DIR
from common.sources import exclusion_reason
from common.textnorm import clean_text, halfwidth

PRICE_MIN, PRICE_MAX = 20, 180
EST_MIN, EST_MAX = 25, 120
DEFAULT_BASE = {"tea": 35, "milk": 55, "fruit": 60, "coffee": 65, "herbal": 45}  # by price_group()
DEFAULT_ADDON = {"fresh_milk": 10, "foam": 10, "chewy": 5, "seasonal": 10, "premium_fruit": 10}

NON_DRINK_RE = re.compile(r"蛋糕|餅乾|鬆餅|吐司|麵包|三明治|茶葉(?!蛋)|禮盒|茶包|杯套|提袋|保溫|環保杯|吸管|周邊|贈品|點心|"
                          r"蛋塔|甜甜圈|補給箱|\b4L\b|桶裝|大桶|家庭號|罐裝|會員|優惠|折價|兌換|加購|商品卡|禮券|輕食|厚片")
JUNK_RE = re.compile(r"查看|更多|more|詳細|回列表|下一頁|上一頁|點我|立即|線上點餐|加入|首頁|menu$", re.I)
PREFIX_RE = re.compile(r"^[\[【(（]?\s*(新品|新上市|NEW|限定|季節限定|期間限定|人氣|推薦|HOT|必喝)\s*[\]】)）]?\s*[:：]?\s*", re.I)
TAG_RE = re.compile(r"^[【\[《〔]\s*[^】\]》〕]{1,6}\s*[】\]》〕]\s*")  # 【夏限】葡萄柚綠茶 -> 葡萄柚綠茶
SUFFIX_RE = re.compile(r"\s*[(（]\s*(冷|熱|冷/熱|冷熱|冰|熱飲|冷飲|僅冷飲|L|M|XL|大|中|瓶|大杯|中杯)\s*[)）]\s*$")


def clean_product_name(raw: str) -> str:
    n = clean_text(halfwidth(raw))
    if "|" in n:  # "冬季烏龍茶作|極上焙茶烏龍奶": series prefix | drink name
        n = n.split("|")[-1].strip()
    for _ in range(2):
        n = TAG_RE.sub("", n)
        n = PREFIX_RE.sub("", n)
        n = SUFFIX_RE.sub("", n)
    n = re.sub(r"\s+(L|M|XL)$", "", n)
    n = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", n)  # 功夫烏龍茶丸 黑鶴那堤 -> one word
    return n.strip(" -–—·・/:：")


def to_int(v) -> int | None:
    try:
        return int(float(v)) if str(v).strip() else None
    except ValueError:
        return None


def round5(x: float) -> int:
    return int(5 * round(x / 5.0))


class Log:
    def __init__(self, path: Path):
        self.lines: list[str] = []
        self.path = path
        self.counter: Counter = Counter()

    def __call__(self, kind: str, msg: str) -> None:
        self.counter[kind] += 1
        self.lines.append(f"[{kind}] {msg}")

    def save(self) -> None:
        head = [f"# menu cleaning log -- {sum(self.counter.values())} entries", *(f"#   {k}: {v}" for k, v in
                                                                                  sorted(self.counter.items()))]
        self.path.write_text("\n".join(head + self.lines) + "\n", encoding="utf-8")


def brand_order() -> list[str]:
    cfg = json.loads((SRC_DIR / "config" / "brand_candidates.json").read_text(encoding="utf-8"))
    return list(cfg["brands"])


def load_interim(log: "Log | None" = None) -> tuple[dict[str, list[dict]], dict[str, list[dict]], dict[str, dict]]:
    """Scraped menus / stores per brand, minus brands excluded by the source policy (common/sources.py)."""
    menus, stores, summaries = defaultdict(list), defaultdict(list), {}
    for f in sorted((INTERIM_DIR / "summaries").glob("*.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        why = exclusion_reason(s)
        if why:
            if log:
                log("exclude_brand", f"{s['brand_name']} | {why}")
            continue
        summaries[s["brand_name"]] = s
        mp, sp = INTERIM_DIR / "menus" / f"{s['slug']}.csv", INTERIM_DIR / "stores" / f"{s['slug']}.csv"
        if mp.exists():
            menus[s["brand_name"]].extend(read_csv(mp))
        if sp.exists():
            stores[s["brand_name"]].extend(read_csv(sp))
    return menus, stores, summaries


class PriceModel:
    """Category model fitted on printed L prices (see module docstring).

    1. base[cat]      median printed L of plain drinks (no add-on feature) of that base category
    2. brand_factor   median(price / base) over a brand's plain printed drinks (>= 3), else over all its
                      printed drinks; brands that print nothing use the tier in config/price_tiers.json
    3. addon[f]       median(price / brand_factor - base) over printed drinks whose ONLY feature is f
    """

    FEATURES = ("fresh_milk", "foam", "chewy", "seasonal", "premium_fruit")

    def __init__(self, priced: list[dict], tiers: dict[str, float] | None = None):
        self.priced = priced
        self.tiers = tiers or {}
        plain = defaultdict(list)
        for p in priced:
            if not any(p["flags"][f] for f in self.FEATURES):
                plain[p["base"]].append(p["price"])
        self.base = {cat: (statistics.median(plain[cat]) if len(plain[cat]) >= 3 else DEFAULT_BASE[cat])
                     for cat in DEFAULT_BASE}
        self.base_source = {cat: (f"median of {len(plain[cat])} printed plain drinks" if len(plain[cat]) >= 3
                                  else "default (too few printed samples)") for cat in DEFAULT_BASE}
        by_brand_plain, by_brand_all = defaultdict(list), defaultdict(list)
        for p in priced:
            r = p["price"] / self.base[p["base"]]
            by_brand_all[p["brand"]].append(p["price"] / max(1.0, self._raw(p["base"], p["flags"], DEFAULT_ADDON)))
            if not any(p["flags"][f] for f in self.FEATURES):
                by_brand_plain[p["brand"]].append(r)
        self.brand_factor, self.brand_factor_source = {}, {}
        for b in by_brand_all:
            ratios = by_brand_plain[b] if len(by_brand_plain[b]) >= 3 else by_brand_all[b]
            if len(ratios) >= 5 or len(by_brand_plain[b]) >= 3:
                self.brand_factor[b] = max(0.75, min(1.35, statistics.median(ratios)))
                self.brand_factor_source[b] = f"printed prices ({len(ratios)} drinks)"
        self.addon, self.addon_source = {}, {}
        for f in self.FEATURES:
            diffs = [p["price"] / self.brand_factor.get(p["brand"], 1.0) - self.base[p["base"]] for p in priced
                     if p["flags"][f] and not any(p["flags"][g] for g in self.FEATURES if g != f)]
            if len(diffs) >= 3:
                self.addon[f] = max(0, min(20, round5(statistics.median(diffs))))
                self.addon_source[f] = f"median gap over {len(diffs)} printed drinks having only this feature"
            else:
                self.addon[f], self.addon_source[f] = DEFAULT_ADDON[f], "default (too few printed samples)"

    def _raw(self, base: str, flags: dict, addon: dict) -> float:
        return self.base[base] + sum(addon[f] for f in self.FEATURES if flags[f])

    def factor(self, brand: str) -> tuple[float, str]:
        if brand in self.brand_factor:
            return self.brand_factor[brand], "brand"
        if brand in self.tiers:
            return self.tiers[brand], "tier"
        return 1.0, ""

    def estimate(self, brand: str, base: str, flags: dict) -> tuple[int, str]:
        fac, kind = self.factor(brand)
        raw = self._raw(base, flags, self.addon) * fac
        price = max(EST_MIN, min(EST_MAX, round5(raw)))
        parts = [f"base[{base}]={self.base[base]:.0f}"] + [f"+{f}{self.addon[f]}" for f in self.FEATURES if flags[f]]
        if kind:
            parts.append(f"x {kind} {fac:.2f}")
        return price, " ".join(parts)

    def describe(self) -> dict:
        return {"base_L": {k: round(v, 1) for k, v in self.base.items()}, "base_source": self.base_source,
                "addons": self.addon, "addon_source": self.addon_source,
                "brand_factor": {k: round(v, 3) for k, v in self.brand_factor.items()},
                "brand_factor_source": self.brand_factor_source, "tier_factor": self.tiers,
                "n_printed_L_prices": len(self.priced)}


def load_tiers() -> dict[str, float]:
    f = SRC_DIR / "config" / "price_tiers.json"
    if not f.exists():
        return {}
    cfg = json.loads(f.read_text(encoding="utf-8"))
    return {b: cfg["tiers"][t] for b, t in cfg["brands"].items()}


def main() -> int:
    log = Log(LOG_DIR / "menu_cleaning.log")
    menus, stores, summaries = load_interim(log)
    order = {b: i for i, b in enumerate(brand_order())}

    # ---- 1. clean names, filter, dedupe per brand
    items: list[dict] = []
    for brand in sorted(menus, key=lambda b: (order.get(b, 999), b)):
        seen: dict[str, dict] = {}
        for r in menus[brand]:
            raw_name = r["product_name"]
            name = clean_product_name(raw_name)
            if name != clean_text(raw_name):
                log("rename", f"{brand} | '{raw_name}' -> '{name}'")
            if not (2 <= len(name) <= 30) or JUNK_RE.search(name):
                log("filter_junk", f"{brand} | '{raw_name}'")
                continue
            if NON_DRINK_RE.search(name) or NON_DRINK_RE.search(r.get("raw_category", "")):
                log("filter_non_drink", f"{brand} | '{name}' [{r.get('raw_category', '')}]")
                continue
            key = re.sub(r"[\s()（）]", "", name)
            row = {"brand_name": brand, "product_name": name, "raw_category": clean_text(r.get("raw_category", "")),
                   "price_m": to_int(r.get("price_m")), "price_l": to_int(r.get("price_l")),
                   "price_single": to_int(r.get("price_single")), "sizes": r.get("sizes", ""),
                   "price_region": r.get("price_region", ""), "note": r.get("note", ""),
                   "source_url": r.get("source_url", "")}
            for col in ("price_m", "price_l", "price_single"):
                v = row[col]
                if v is not None and not (PRICE_MIN <= v <= PRICE_MAX):
                    log("price_anomaly", f"{brand} | {name} | {col}={v} outside {PRICE_MIN}-{PRICE_MAX}; ignored")
                    row[col] = None
            if key in seen:
                prev = seen[key]
                if not (prev["price_l"] or prev["price_single"]) and (row["price_l"] or row["price_single"]):
                    for col in ("price_m", "price_l", "price_single", "sizes", "price_region"):
                        prev[col] = row[col]
                if row["raw_category"] and row["raw_category"] not in prev["raw_category"].split(" | "):
                    prev["raw_category"] = (prev["raw_category"] + " | " + row["raw_category"]).strip(" |")
                log("merge_duplicate", f"{brand} | '{name}'")
                continue
            seen[key] = row
            items.append(row)

    # ---- 2. categories + features
    for it in items:
        it["categories"] = classify(it["product_name"], it["raw_category"])
        it["base"] = price_group(it["product_name"], it["raw_category"])
        it["flags"] = feature_flags(it["product_name"], it["raw_category"])

    # ---- 3. prices
    priced = [{"brand": it["brand_name"], "base": it["base"], "flags": it["flags"],
               "price": it["price_l"] or it["price_single"]} for it in items if it["price_l"] or it["price_single"]]
    model = PriceModel(priced, load_tiers())
    deltas = defaultdict(list)
    for it in items:
        if it["price_l"] and it["price_m"]:
            deltas[it["brand_name"]].append(it["price_l"] - it["price_m"])
    for it in items:
        if it["price_l"]:
            it["default_price"], it["price_source"] = it["price_l"], "official_L"
            it["price_basis"] = f"printed L{(' (' + it['price_region'] + ')') if it['price_region'] else ''}"
        elif it["price_single"]:
            it["default_price"], it["price_source"] = it["price_single"], "official_single_size"
            it["price_basis"] = f"only one size printed ({it['sizes'] or 'single'})"
            log("single_size", f"{it['brand_name']} | {it['product_name']} | {it['price_single']}")
        elif it["price_m"]:
            d = statistics.median(deltas[it["brand_name"]]) if deltas[it["brand_name"]] else 10
            it["default_price"], it["price_source"] = round5(it["price_m"] + d), "estimated_from_M"
            it["price_basis"] = f"M {it['price_m']} + brand L-M gap {d:g}"
            log("estimated_from_M", f"{it['brand_name']} | {it['product_name']} | {it['price_basis']} -> {it['default_price']}")
        else:
            price, basis = model.estimate(it["brand_name"], it["base"], it["flags"])
            it["default_price"], it["price_source"], it["price_basis"] = price, "estimated_model", basis
            log("estimated_model", f"{it['brand_name']} | {it['product_name']} | {basis} -> {price}")

    # ---- 4. ids + outputs
    for i, it in enumerate(items, start=1):
        it["product_id"] = i
    brands_with_data = sorted({it["brand_name"] for it in items} | {b for b, rows in stores.items() if rows},
                              key=lambda b: (order.get(b, 999), b))
    write_csv(PROCESSED_DIR / "brands.csv", [{"brand_name": b} for b in brands_with_data], ["brand_name"])
    write_csv(PROCESSED_DIR / "categories.csv", [{"category_name": c} for c in STANDARD_CATEGORIES], ["category_name"])
    write_csv(PROCESSED_DIR / "products.csv", items, ["product_id", "brand_name", "product_name", "default_price"])
    write_csv(PROCESSED_DIR / "product_categories.csv",
              [{"product_id": it["product_id"], "category_name": c} for it in items for c in it["categories"]],
              ["product_id", "category_name"])
    for it in items:
        it["categories_joined"] = "、".join(it["categories"])
    write_csv(PROCESSED_DIR / "products_detail.csv", items,
              ["product_id", "brand_name", "product_name", "raw_category", "categories_joined", "base", "default_price",
               "price_source", "price_basis", "price_m", "price_l", "price_single", "sizes", "price_region", "note",
               "source_url"])
    src_rows = []
    for b in brands_with_data:
        s = summaries.get(b, {})
        b_items = [it for it in items if it["brand_name"] == b]
        src_rows.append({
            "brand_name": b, "homepage": s.get("homepage", ""), "products": len(b_items),
            "products_printed_price": sum(it["price_source"].startswith("official") for it in b_items),
            "raw_store_rows": len(stores.get(b, [])), "menu_sources": " ".join(s.get("menu_sources", [])),
            "store_sources": " ".join(s.get("store_sources", [])), "issues": " || ".join(s.get("issues", [])),
        })
    write_csv(PROCESSED_DIR / "brand_sources.csv", src_rows,
              ["brand_name", "homepage", "products", "products_printed_price", "raw_store_rows", "menu_sources",
               "store_sources", "issues"])
    stats = {
        "brands": len(brands_with_data), "brands_with_products": len({it["brand_name"] for it in items}),
        "products": len(items), "product_category_rows": sum(len(it["categories"]) for it in items),
        "price_source": Counter(it["price_source"] for it in items),
        "category_usage": Counter(c for it in items for c in it["categories"]),
        "price_model": model.describe(), "log_counts": log.counter,
    }
    (PROCESSED_DIR / "menu_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1, default=dict),
                                                    encoding="utf-8")
    log.save()
    print(json.dumps({k: stats[k] for k in ("brands", "brands_with_products", "products", "product_category_rows",
                                            "price_source")}, ensure_ascii=False, default=dict))
    print("price model:", json.dumps(model.describe()["base_L"], ensure_ascii=False), model.addon)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
