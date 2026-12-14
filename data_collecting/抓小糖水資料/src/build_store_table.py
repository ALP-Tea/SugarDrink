"""Scraped store lists -> data/processed/stores.csv (real stores aligned to districts.csv).

Input : data/interim/stores/<slug>.csv  (brand_name, store_name, address, hint_city, source_url, note)
Output: data/processed/
    stores.csv             store_id, brand_name, city_name, district_name, store_name, address,
                           page_status (e.g. 暫停營業 when the source page says so), source_url
    stores_unresolved.csv  rows whose address could not be aligned to a (city, district) pair, with the reason
    store_stats.json       counts per brand / city
Logs  : logs/store_cleaning.log (every dropped, merged or renamed row)

Rules
  * address: 臺->台, half-width, no spaces / postal code / 台灣省 prefix; legacy county and township
    names are rewritten to the current ones (台北縣板橋市 -> 新北市板橋區), see common/geo.py.
  * (city, district) must exist in districts.csv; otherwise the row goes to stores_unresolved.csv
    (overseas stores of TEA TOP etc. are listed there with reason "overseas").
  * city known but district missing or not a real district (台北市天母區…, 嘉義市文化路…): the district
    is taken from the store name when it spells a full district name of that city (新竹東區林森店),
    else inferred from the other scraped stores on the same road + section in that city, only when at
    least two exist and all lie in one district (logged as district_inferred_from_road); else unresolved.
    When the page itself states the city (hint_city: a city filter or a heading), it is used for
    addresses that omit it. A district name that is unique nationwide also resolves the city.
  * one row per (brand, normalized address); the same address listed twice (two pages, two
    spellings of the store name) is merged and logged.
  * store_name: brand prefix removed (the brand is its own column), whitespace normalized.
    owner_id, operating_status and timestamps are simulated in the output stage, not here.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from build_menu_tables import brand_order
from common.geo import district_index
from common.io_utils import read_csv, write_csv
from common.paths import INTERIM_DIR, LOG_DIR, PROCESSED_DIR
from common.sources import exclusion_reason
from common.textnorm import clean_text, halfwidth, tai

CLOSED_RE = re.compile(r"(暫停營業|暫停|歇業|已結束營業|停業|整修中|整修|裝修|即將開幕|籌備中|coming\s*soon)", re.I)
ADDR_KEY_RE = re.compile(r"[\s,，、()（）\-－—]")
ROAD_RE = re.compile(r"^(?P<road>[\u4e00-\u9fff\d]{1,8}?(?:路|街|大道)(?:[一二三四五六七八九十]+段)?)")
FAKE_DISTRICT_RE = re.compile(r"^[\u4e00-\u9fff]{1,3}區(?=[\u4e00-\u9fff])")  # 台北市「天母區」德行東路
OVERSEAS_RE = re.compile(r"香港|澳門|九龍|新界|馬來西亞|新加坡|日本|美國|加拿大|澳洲|USA|Canada|Australia", re.I)


def brand_aliases(brand: str) -> list[str]:
    """Spellings of the brand that may prefix a store name (TEA TOP第一味 -> TEA TOP, 第一味 ...)."""
    out = {brand}
    m = re.match(r"^([A-Za-z][A-Za-z .'&]*?)\s*([一-鿿].*)$", brand)
    if m:
        out |= {m.group(1).strip(), m.group(2).strip()}
    m = re.match(r"^([一-鿿]+)\s*([A-Za-z].*)$", brand)
    if m:
        out |= {m.group(1).strip(), m.group(2).strip()}
    return sorted((a for a in out if len(a) >= 2), key=len, reverse=True)


def clean_store_name(name: str, brand: str) -> str:
    n = clean_text(tai(halfwidth(name)))
    for alias in brand_aliases(brand):
        if n.lower().startswith(alias.lower()) and len(n) > len(alias):
            n = n[len(alias):]
            break
    n = n.strip(" -–—·・|:：_")
    return n


def address_key(address: str) -> str:
    """Comparison key: drop punctuation and the floor / room part (樓, F, 之x) of the address."""
    k = ADDR_KEY_RE.sub("", address)
    k = re.sub(r"(\d+號).*$", r"\1", k)
    return k


def main() -> int:
    idx = district_index()
    order = {b: i for i, b in enumerate(brand_order())}
    log_lines: list[str] = []
    counter: Counter = Counter()

    def log(kind: str, msg: str) -> None:
        counter[kind] += 1
        log_lines.append(f"[{kind}] {msg}")

    raw: list[dict] = []
    for sf in sorted((INTERIM_DIR / "summaries").glob("*.json")):
        summary = json.loads(sf.read_text(encoding="utf-8"))
        why = exclusion_reason(summary)
        f = INTERIM_DIR / "stores" / f"{summary['slug']}.csv"
        if why:
            log("exclude_brand", f"{summary['brand_name']} | {why}")
            continue
        if f.exists():
            raw.extend(read_csv(f))
    raw.sort(key=lambda r: (order.get(r["brand_name"], 999), r["brand_name"]))

    stores: list[dict] = []
    unresolved: list[dict] = []
    seen: dict[tuple[str, str], dict] = {}
    for r in raw:
        brand = r["brand_name"].strip()
        name = clean_store_name(r.get("store_name", ""), brand)
        address_raw = r.get("address", "") or ""
        hint = tai(clean_text(r.get("hint_city", ""))) or None
        if not name:
            name = ""
        if not address_raw.strip():
            unresolved.append({**r, "reason": "no address on the source page", "parsed_city": "",
                               "normalized": ""})
            log("drop_no_address", f"{brand} | {name}")
            continue
        m = CLOSED_RE.search(f"{r.get('store_name', '')} {r.get('note', '')}")
        page_status = m.group(1) if m else ""
        if page_status:
            log("page_status", f"{brand} | {name} | page says: {page_status}")
        city, district, addr = idx.parse(address_raw, hint_city=hint)
        if not (city and district):
            # second chance: some pages give "台北市士林區" as a heading (note column) and omit it in the address
            note = tai(clean_text(r.get("note", "")))
            c2, d2, rest = idx.parse(note, hint_city=hint) if note else (None, None, "")
            if c2 and d2 and rest == c2 + d2 and not (city and city != c2):
                body = clean_text(address_raw)
                for prefix in (c2 + d2, c2, d2):
                    if body.startswith(prefix):
                        body = body[len(prefix):]
                        break
                city, district, addr = c2, d2, c2 + d2 + body
                log("resolved_via_note", f"{brand} | {name} | '{address_raw}' + heading '{note}' -> {addr}")
        if not (city and district and idx.valid(city, district)):
            if not city and (OVERSEAS_RE.search(f"{r.get('store_name', '')} {address_raw}")
                             or not re.search(r"[\u4e00-\u9fff]", address_raw)):
                reason = "overseas store (outside Taiwan)"
            else:
                reason = ("city found but district not in districts.csv" if city else
                          "no city / district could be parsed")
            unresolved.append({**r, "reason": reason, "parsed_city": city or "", "normalized": addr,
                               "page_status": page_status})
            continue
        if not name:
            name = district + "店"
            log("name_from_district", f"{brand} | '{address_raw}' -> '{name}'")
        key = (brand, address_key(addr))
        if key in seen:
            prev = seen[key]
            log("merge_duplicate", f"{brand} | '{name}' == '{prev['store_name']}' @ {addr}")
            continue
        row = {"brand_name": brand, "city_name": city, "district_name": district, "store_name": name,
               "address": addr, "page_status": page_status, "source_url": r.get("source_url", "")}
        seen[key] = row
        stores.append(row)

    # second pass: city known, district missing (台北市天母區…, 嘉義市文化路…): infer the district from the
    # other scraped stores on the same road (+ section) in the same city, only when at least two of them
    # exist and all lie in one district (boundary roads such as 市民大道 split across districts).
    roads: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for s_ in stores:
        m = ROAD_RE.match(s_["address"][len(s_["city_name"]) + len(s_["district_name"]):])
        if m:
            roads[(s_["city_name"], m.group("road"))][s_["district_name"]] += 1
    still: list[dict] = []
    for u in unresolved:
        city = u.get("parsed_city")
        if not city:
            still.append(u)
            continue
        rest = FAKE_DISTRICT_RE.sub("", u["normalized"][len(city):]).lstrip("區")
        # (a) the store name states the district: 上宇林新竹東區林森店 -> 東區 (full district names only)
        sname = clean_store_name(u.get("store_name", ""), u["brand_name"])
        named = [d for d in idx.by_city[city] if len(d) >= 2 and d in sname]
        if len(named) == 1:
            district = named[0]
            addr = city + district + rest
            if (u["brand_name"], address_key(addr)) not in seen:
                log("district_from_store_name", f"{u['brand_name']} | {sname} | '{u['address']}' -> {addr}")
                row = {"brand_name": u["brand_name"], "city_name": city, "district_name": district,
                       "store_name": sname, "address": addr, "page_status": u.get("page_status", ""),
                       "source_url": u.get("source_url", "")}
                seen[(u["brand_name"], address_key(addr))] = row
                stores.append(row)
            continue
        # (b) other stores on the same road
        m = ROAD_RE.match(rest)
        cands = roads.get((city, m.group("road"))) if m else None
        if not cands or len(cands) != 1 or sum(cands.values()) < 2:
            u["reason"] += (f"; road '{m.group('road')}' seen in {dict(cands)}" if cands else
                            f"; road '{m.group('road') if m else '?'}' not seen in other stores of {city}")
            still.append(u)
            continue
        district = next(iter(cands))
        brand = u["brand_name"]
        name = clean_store_name(u.get("store_name", ""), brand) or district + "店"
        addr = city + district + rest
        if (brand, address_key(addr)) in seen:
            log("merge_duplicate", f"{brand} | '{name}' @ {addr} (after road inference)")
            continue
        log("district_inferred_from_road", f"{brand} | {name} | '{u['address']}' -> {addr} "
                                           f"({cands[district]} other store(s) on {m.group('road')})")
        row = {"brand_name": brand, "city_name": city, "district_name": district, "store_name": name,
               "address": addr, "page_status": u.get("page_status", ""), "source_url": u.get("source_url", "")}
        seen[(brand, address_key(addr))] = row
        stores.append(row)
    unresolved = still
    for u in unresolved:
        log("unresolved", f"{u['brand_name']} | {u.get('store_name', '')} | '{u['address']}' -> {u['reason']}")
    stores.sort(key=lambda r: (order.get(r["brand_name"], 999), r["brand_name"]))

    # store names must be unique inside a brand for readability: add the district when two collide
    by_name = defaultdict(list)
    for s in stores:
        by_name[(s["brand_name"], s["store_name"])].append(s)
    for (brand, name), group in by_name.items():
        if len(group) > 1:
            for s in group:
                new = f"{name}({s['district_name']})"
                log("rename_duplicate_name", f"{brand} | '{name}' -> '{new}' @ {s['address']}")
                s["store_name"] = new
    for i, s in enumerate(stores, start=1):
        s["store_id"] = i

    cols = ["store_id", "brand_name", "city_name", "district_name", "store_name", "address", "page_status",
            "source_url"]
    write_csv(PROCESSED_DIR / "stores.csv", stores, cols)
    write_csv(PROCESSED_DIR / "stores_unresolved.csv", unresolved,
              ["brand_name", "store_name", "address", "hint_city", "parsed_city", "normalized", "reason",
               "source_url"])
    stats = {
        "raw_rows": len(raw), "stores": len(stores), "unresolved": len(unresolved),
        "merged_duplicates": counter["merge_duplicate"],
        "by_brand": dict(sorted(Counter(s["brand_name"] for s in stores).items(),
                                key=lambda kv: (order.get(kv[0], 999), kv[0]))),
        "raw_by_brand": dict(Counter(r["brand_name"] for r in raw)),
        "by_city": dict(Counter(s["city_name"] for s in stores).most_common()),
        "log_counts": dict(counter),
    }
    (PROCESSED_DIR / "store_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1),
                                                     encoding="utf-8")
    head = [f"# store cleaning log -- {sum(counter.values())} entries",
            *(f"#   {k}: {v}" for k, v in sorted(counter.items()))]
    (LOG_DIR / "store_cleaning.log").write_text("\n".join(head + log_lines) + "\n", encoding="utf-8")
    print(json.dumps({k: stats[k] for k in ("raw_rows", "stores", "unresolved", "merged_duplicates")},
                     ensure_ascii=False))
    print(json.dumps(stats["by_brand"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
