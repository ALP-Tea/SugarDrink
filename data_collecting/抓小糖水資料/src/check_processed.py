"""Integrity checks for the real-data tables in data/processed/ (stage 1, before simulation).

Checks: no 臺 anywhere, primary keys unique, every FK present in its parent table, prices are
positive integers in 20..180, 1-2 categories per product from the fixed list, store brand / product
brand exist in brands.csv, every brand has at least a product or a store; 其他 never combined with
another category (SPEC: 其他 = items outside the other four).
Exit code 0 only when every check passes.
"""
from __future__ import annotations

import sys
from collections import Counter

from common.categories import STANDARD_CATEGORIES
from common.io_utils import read_csv
from common.paths import PROCESSED_DIR

FILES = ["cities", "districts", "brands", "categories", "products", "product_categories", "stores"]


def main() -> int:
    t = {name: read_csv(PROCESSED_DIR / f"{name}.csv") for name in FILES}
    results: list[tuple[bool, str]] = []

    def check(ok: bool, msg: str) -> None:
        results.append((bool(ok), msg))

    for name in FILES:
        raw = (PROCESSED_DIR / f"{name}.csv").read_bytes()
        check(not raw.startswith(b"\xef\xbb\xbf"), f"{name}.csv has no UTF-8 BOM")
        check("臺" not in raw.decode("utf-8"), f"{name}.csv contains no 臺")
        check(len(t[name]) > 0, f"{name}.csv is not empty ({len(t[name])} rows)")

    def unique(name: str, *cols: str) -> None:
        keys = [tuple(r[c] for c in cols) for r in t[name]]
        dup = [k for k, n in Counter(keys).items() if n > 1]
        check(not dup, f"{name} PK {cols} unique" + (f" -- duplicates: {dup[:5]}" if dup else ""))

    unique("cities", "city_name")
    unique("districts", "city_name", "district_name")
    unique("brands", "brand_name")
    unique("categories", "category_name")
    unique("products", "product_id")
    unique("product_categories", "product_id", "category_name")
    unique("stores", "store_id")

    cities = {r["city_name"] for r in t["cities"]}
    districts = {(r["city_name"], r["district_name"]) for r in t["districts"]}
    brands = {r["brand_name"] for r in t["brands"]}
    cats = {r["category_name"] for r in t["categories"]}
    pids = {r["product_id"] for r in t["products"]}

    check(len(cities) == 22, f"22 cities ({len(cities)})")
    check(len(districts) == 368, f"368 districts ({len(districts)})")
    bad = [r for r in t["districts"] if r["city_name"] not in cities]
    check(not bad, f"districts.city_name -> cities ({len(bad)} bad)")
    check(cats == set(STANDARD_CATEGORIES) and len(t["categories"]) == 5,
          f"categories == the 5 fixed values of SPEC {STANDARD_CATEGORIES}")

    bad = [r for r in t["products"] if r["brand_name"] not in brands]
    check(not bad, f"products.brand_name -> brands ({len(bad)} bad)")
    bad = [r for r in t["products"] if not r["default_price"].isdigit() or not 20 <= int(r["default_price"]) <= 180]
    check(not bad, f"products.default_price integer in 20..180 ({len(bad)} bad)")
    bad = [r for r in t["products"] if not r["product_name"].strip()]
    check(not bad, f"products.product_name not empty ({len(bad)} bad)")
    ids = sorted(int(r["product_id"]) for r in t["products"])
    check(ids == list(range(1, len(ids) + 1)), "product_id = 1..N")
    dup = [k for k, n in Counter((r["brand_name"], r["product_name"]) for r in t["products"]).items() if n > 1]
    check(not dup, f"(brand, product_name) unique ({len(dup)} duplicates: {dup[:3]})")

    bad = [r for r in t["product_categories"] if r["product_id"] not in pids]
    check(not bad, f"product_categories.product_id -> products ({len(bad)} bad)")
    bad = [r for r in t["product_categories"] if r["category_name"] not in cats]
    check(not bad, f"product_categories.category_name -> categories ({len(bad)} bad)")
    per = Counter(r["product_id"] for r in t["product_categories"])
    check(all(1 <= per.get(p, 0) <= 2 for p in pids),
          f"every product has 1-2 categories (min {min(per.values())}, max {max(per.values())}, "
          f"missing {len(pids - set(per))})")

    by_pid = {}
    for r in t["product_categories"]:
        by_pid.setdefault(r["product_id"], set()).add(r["category_name"])
    bad = [p for p, cs in by_pid.items() if "其他" in cs and len(cs) > 1]
    check(not bad, f"其他 is never combined with another category ({len(bad)} bad)")

    bad = [r for r in t["stores"] if r["brand_name"] not in brands]
    check(not bad, f"stores.brand_name -> brands ({len(bad)} bad)")
    bad = [r for r in t["stores"] if (r["city_name"], r["district_name"]) not in districts]
    check(not bad, f"stores (city_name, district_name) -> districts ({len(bad)} bad)")
    bad = [r for r in t["stores"] if not r["store_name"].strip()]
    check(not bad, f"stores.store_name not empty ({len(bad)} bad)")
    bad = [r for r in t["stores"] if not r["address"].startswith(r["city_name"] + r["district_name"])]
    check(not bad, f"stores.address starts with city + district ({len(bad)} bad)")
    ids = sorted(int(r["store_id"]) for r in t["stores"])
    check(ids == list(range(1, len(ids) + 1)), "store_id = 1..N")

    used = {r["brand_name"] for r in t["products"]} | {r["brand_name"] for r in t["stores"]}
    check(brands == used, f"every brand has products or stores (unused: {sorted(brands - used)})")

    for ok, msg in results:
        print(("PASS " if ok else "FAIL ") + msg)
    n_fail = sum(not ok for ok, _ in results)
    print(f"\n{len(results) - n_fail}/{len(results)} checks passed")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
