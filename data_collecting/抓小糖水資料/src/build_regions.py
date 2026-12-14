"""Build the real `cities` (22) and `districts` (368) tables.

Source: 內政部國土測繪中心 (NLSC) open API -- government open data.
    https://api.nlsc.gov.tw/other/ListCounty           -> 22 縣市
    https://api.nlsc.gov.tw/other/ListTown1/{county}   -> 鄉鎮市區 (戶政 edition) of one 縣市
    (ListTown/{county} -- the land-survey edition -- returns 新竹市 / 嘉義市 as a single
     town, so the household-registration edition ListTown1 is used to get all 368.)
Every response is cached in data/raw/regions/ by PoliteFetcher.
Rule: 臺 -> 台 for both city and district names (e.g. 臺東縣臺東市 -> 台東縣台東市).

Outputs (data/processed/):
    cities.csv          city_name
    districts.csv       city_name, district_name
    region_codes.csv    city_name, district_name, county_code, town_code, raw names (reference)
"""
from __future__ import annotations

import sys
import xml.etree.ElementTree as ET

from common.http_client import PoliteFetcher
from common.io_utils import write_csv
from common.paths import PROCESSED_DIR
from common.textnorm import clean_text, tai

COUNTY_URL = "https://api.nlsc.gov.tw/other/ListCounty"
TOWN_URL = "https://api.nlsc.gov.tw/other/ListTown1/{code}"
EXPECTED_CITIES, EXPECTED_DISTRICTS = 22, 368


def _items(xml_text: str, item_tag: str) -> list[dict]:
    root = ET.fromstring(xml_text.encode("utf-8"))
    return [{child.tag: clean_text(child.text) for child in item} for item in root.iter(item_tag)]


def main() -> int:
    fetcher = PoliteFetcher(namespace="regions")
    res = fetcher.fetch(COUNTY_URL)
    if not res.ok:
        print(f"county list failed: {res.status} {res.error}", file=sys.stderr)
        return 1
    counties = _items(res.text, "countyItem")

    cities, districts, codes = [], [], []
    for c in counties:
        city = tai(c["countyname"])
        cities.append({"city_name": city})
        tres = fetcher.fetch(TOWN_URL.format(code=c["countycode"]))
        if not tres.ok:
            print(f"town list failed for {city}: {tres.status} {tres.error}", file=sys.stderr)
            return 1
        for t in _items(tres.text, "townItem"):
            district = tai(t["townname"])
            districts.append({"city_name": city, "district_name": district})
            codes.append({"city_name": city, "district_name": district,
                          "county_code": c["countycode"], "county_code01": c.get("countycode01", ""),
                          "town_code": t.get("towncode", ""), "town_code01": t.get("towncode01", ""),
                          "raw_county_name": c["countyname"], "raw_town_name": t["townname"]})

    # deterministic order: official county code order, then official town order
    assert len({d["city_name"] for d in cities}) == len(cities), "duplicate city"
    assert len({(d["city_name"], d["district_name"]) for d in districts}) == len(districts), "duplicate district"
    write_csv(PROCESSED_DIR / "cities.csv", cities, ["city_name"])
    write_csv(PROCESSED_DIR / "districts.csv", districts, ["city_name", "district_name"])
    write_csv(PROCESSED_DIR / "region_codes.csv", codes,
              ["city_name", "district_name", "county_code", "county_code01", "town_code", "town_code01",
               "raw_county_name", "raw_town_name"])
    print(f"cities={len(cities)} (expected {EXPECTED_CITIES}), districts={len(districts)} "
          f"(expected {EXPECTED_DISTRICTS}); network={fetcher.stats['network']} cache={fetcher.stats['cache_hit']}")
    if len(cities) != EXPECTED_CITIES or len(districts) != EXPECTED_DISTRICTS:
        print("WARNING: counts differ from the official 22 / 368", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
