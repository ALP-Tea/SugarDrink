"""Address -> (city_name, district_name) resolution against data/processed/districts.csv.

Handles: 臺->台, full-width digits, leading postal codes, spaces, 台灣省 prefix,
pre-2010/2014 county names (台北縣->新北市, 桃園縣->桃園市, 台中縣/台南縣/高雄縣 -> 市),
old township suffixes (板橋市->板橋區, 員林鎮->員林市, 頭份鎮->頭份市 ...), and addresses
that omit the city when the district name is unique nationwide (or a city hint is given).
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import lru_cache

from .io_utils import read_csv
from .paths import PROCESSED_DIR
from .textnorm import clean_address, tai

LEGACY_COUNTY = {"台北縣": "新北市", "桃園縣": "桃園市", "台中縣": "台中市", "台南縣": "台南市", "高雄縣": "高雄市"}
SHORT_CITY = {  # informal 2-char prefixes occasionally used on store pages
    "北市": "台北市", "新北": "新北市", "桃市": "桃園市", "中市": "台中市", "南市": "台南市", "高市": "高雄市",
}
TOWN_SUFFIX = "鄉鎮市區"
ROAD_TAIL_RE = re.compile(r"^[東西南北中]?[一二三四五六七八九十\d]*(路|街|大道|巷|段|里|村|市場|公園|國小|國中|高中|車站)")


class DistrictIndex:
    def __init__(self, districts_csv=PROCESSED_DIR / "districts.csv"):
        rows = read_csv(districts_csv)
        self.by_city: dict[str, list[str]] = defaultdict(list)
        self.cities_of: dict[str, set[str]] = defaultdict(set)
        for r in rows:
            self.by_city[r["city_name"]].append(r["district_name"])
            self.cities_of[r["district_name"]].add(r["city_name"])
        for c in self.by_city:
            self.by_city[c].sort(key=len, reverse=True)
        self.all_districts = sorted(self.cities_of, key=len, reverse=True)
        # district stem (without 鄉鎮市區) -> {(city, district)} for legacy-suffix matching
        self.stem_of: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for d, cs in self.cities_of.items():
            if len(d) >= 3:
                for c in cs:
                    self.stem_of[d[:-1]].add((c, d))

    def valid(self, city: str, district: str) -> bool:
        return district in self.by_city.get(city, ())

    def _match_district(self, city: str, rest: str) -> tuple[str | None, str]:
        """Return (district, remainder-after-district); remainder == rest when unmatched."""
        for d in self.by_city[city]:
            if rest.startswith(d):
                after = rest[len(d):]
                # "屏東市潮州鎮…": a district written twice -> the second, more specific one wins
                d2 = next((x for x in self.by_city[city] if len(x) >= 3 and x != d and after.startswith(x)), None)
                return (d2, after[len(d2):]) if d2 else (d, after)
        # legacy suffix in the same city: 板橋市 -> 板橋區, 員林鎮 -> 員林市, 太保鄉 -> 太保市 ...
        for d in self.by_city[city]:
            stem = d[:-1]
            if len(stem) >= 2 and rest.startswith(stem) and len(rest) > len(stem) and rest[len(stem)] in TOWN_SUFFIX:
                return d, rest[len(stem) + 1:]
        # suffix omitted altogether: 新北市中和中安街 -> 中和區, 新竹縣竹北光明六路 -> 竹北市
        # (refused when what follows reads as the rest of a road name: 中山北路, 信義路, 松山路 ...)
        for d in self.by_city[city]:
            stem = d[:-1]
            if len(stem) >= 2 and rest.startswith(stem) and not ROAD_TAIL_RE.match(rest[len(stem):]):
                return d, rest[len(stem):]
        return None, rest

    def parse(self, address: str, hint_city: str | None = None) -> tuple[str | None, str | None, str]:
        a = clean_address(address)
        for old, new in LEGACY_COUNTY.items():
            if a.startswith(old):
                a = new + a[3:]
                break
        for short, full in SHORT_CITY.items():
            if a.startswith(short) and not a.startswith(full) and a[:3] not in self.by_city:
                a = full + a[2:]
                break
        if (a[:3] not in self.by_city and a[:3] not in self.cities_of and len(a) > 3 and a[2] in "區縣市"
                and a[:2] + "市" in self.by_city):
            a = a[:2] + "市" + a[3:]  # typo: 台南區安南區 -> 台南市安南區 (彰化市... stays: it is a district)
        city = a[:3] if a[:3] in self.by_city else None
        if city:
            d, rest = self._match_district(city, a[3:])
            return city, d, (city + d + rest) if d else a
        hint = tai(hint_city) if hint_city else None
        if hint in self.by_city:
            d, rest = self._match_district(hint, a)
            if d:
                return hint, d, hint + d + rest
        # no city in the text: accept only a district name that is unique nationwide
        for d in self.all_districts:
            if a.startswith(d) and len(self.cities_of[d]) == 1:
                c = next(iter(self.cities_of[d]))
                d, rest = self._match_district(c, a)
                return c, d, c + d + rest
        return None, None, a


@lru_cache(maxsize=1)
def district_index() -> DistrictIndex:
    return DistrictIndex()
