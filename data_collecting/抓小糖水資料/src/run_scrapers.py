"""Run brand scrapers against official websites (static HTML, cache-first).

Brand modules live in src/scrapers/brands/<slug>.py and are discovered
automatically (any BrandScraper subclass with a non-empty `slug`).

Per brand it writes (one file per brand, so brands can be developed independently):
    data/interim/menus/<slug>.csv       raw menu rows (MenuItem fields)
    data/interim/stores/<slug>.csv      raw store rows (StoreRecord fields)
    data/interim/summaries/<slug>.json  counts, source URLs, issues, request stats

Usage:
    python src/run_scrapers.py             # every discovered brand
    python src/run_scrapers.py kebuke ...  # selected slugs
    python src/run_scrapers.py --list
"""
from __future__ import annotations

import importlib
import json
import pkgutil
import sys
from dataclasses import asdict, fields
from datetime import datetime

import scrapers.brands as brands_pkg
from common.http_client import TZ_TAIPEI
from common.io_utils import write_csv
from common.paths import INTERIM_DIR
from scrapers.base import BrandScraper, MenuItem, StoreRecord

MENU_COLS = [f.name for f in fields(MenuItem)]
STORE_COLS = [f.name for f in fields(StoreRecord)]


def discover() -> dict[str, type[BrandScraper]]:
    found: dict[str, type[BrandScraper]] = {}
    for m in pkgutil.iter_modules(brands_pkg.__path__):
        mod = importlib.import_module(f"scrapers.brands.{m.name}")
        for obj in vars(mod).values():
            if isinstance(obj, type) and issubclass(obj, BrandScraper) and obj is not BrandScraper and obj.slug:
                found[obj.slug] = obj
    return found


def run_one(cls: type[BrandScraper]) -> dict:
    scraper = cls()
    res = scraper.run()
    write_csv(INTERIM_DIR / "menus" / f"{cls.slug}.csv", [asdict(x) for x in res.menu], MENU_COLS)
    write_csv(INTERIM_DIR / "stores" / f"{cls.slug}.csv", [asdict(x) for x in res.stores], STORE_COLS)
    summary = {
        "slug": cls.slug, "brand_name": cls.brand_name, "homepage": cls.homepage,
        "menu_items": len(res.menu), "stores": len(res.stores),
        "menu_items_with_price": sum(1 for x in res.menu if x.price_l or x.price_single or x.price_m),
        "menu_sources": res.menu_sources, "store_sources": res.store_sources,
        "issues": res.issues, "requests": dict(scraper.fetcher.stats),
        "ran_at": datetime.now(TZ_TAIPEI).isoformat(timespec="seconds"),
    }
    out = INTERIM_DIR / "summaries" / f"{cls.slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def main(argv: list[str]) -> int:
    scrapers = discover()
    if "--list" in argv:
        for slug, cls in sorted(scrapers.items()):
            print(f"{slug:16s} {cls.brand_name}")
        return 0
    targets = argv or sorted(scrapers)
    unknown = [t for t in targets if t not in scrapers]
    if unknown:
        print(f"unknown slugs: {unknown}; known: {sorted(scrapers)}", file=sys.stderr)
        return 2
    for slug in targets:
        s = run_one(scrapers[slug])
        print(f"[{slug}] {s['brand_name']}: menu={s['menu_items']} (priced {s['menu_items_with_price']}) "
              f"stores={s['stores']} network={s['requests'].get('network', 0)} "
              f"cache={s['requests'].get('cache_hit', 0)} issues={len(s['issues'])}", flush=True)
        for msg in s["issues"][:8]:
            print(f"    ! {msg}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
