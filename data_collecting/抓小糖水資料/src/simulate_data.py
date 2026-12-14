"""Stage 2: simulate the account / behaviour tables and export the 13-table hand-off package.

    python src/simulate_data.py      # -> output/csv/01_*.csv .. 13_*.csv, data/interim/sim/*, logs/simulation.log,
                                     #    then src/build_handoff.py -> output/sql/*.sql|*.psql,
                                     #    output/README_FOR_TEAMMATE.md, output/DATA_REPORT.md
    python src/validate_data.py      # must then report 100% PASS (CLAUDE.md)

Inputs: data/processed/ (real data from run_stage1.py), src/config/simulation.json (every simulation
parameter) and src/config/demo_accounts.json (fixed demo logins). Hard constraints come from the live DB
exports docx/message.txt (NOT NULL / CHECK) and docx/FK.txt (foreign keys); targets from docx/SPEC.md.

  Export scope (SPEC 二.1): only brands that have both real stores and real drinks. A brand with stores but no
  drinks (茶湯會: image-only menu) or drinks but no stores (可不可熟成紅茶, 大苑子, 日出茶太, 八曜和茶) is left out
  together with its stores / drinks; data/processed/ keeps everything that was scraped.
  01-04, 07, 08  real tables (categories == the 5 fixed values); product_id renumbered 1..N in source order
  06 stores      every real store of the exported brands (no sampling, no upper limit), store_id 1..N in source
                 order; owner, OPEN / CLOSED (never BREAK) and timestamps are simulated
  05 users       demo accounts + store owners (1-3 stores each, same brand and city) + normal users
  09-13          simulated: store menus with regional prices, Zipf-shaped store / drink popularity,
                 monthly views, 1-10 ratings with comments, favourites, IP rate limits
A fixed seed plus a bcrypt hash cache (data/interim/sim/bcrypt_cache.json) makes reruns byte-identical.
data/interim/sim/store_map.csv and product_map.csv map every exported id back to data/processed/.
"""
from __future__ import annotations

import ipaddress
import json
import math
import re
import secrets
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.io_utils import read_csv, write_csv  # noqa: E402
from common.paths import INTERIM_DIR, LOG_DIR, OUTPUT_DIR, PROCESSED_DIR, SRC_DIR  # noqa: E402
from common.sim_comments import CommentWriter, drink_features  # noqa: E402

CFG_PATH = SRC_DIR / "config" / "simulation.json"
DEMO_PATH = SRC_DIR / "config" / "demo_accounts.json"
SIM_DIR = INTERIM_DIR / "sim"
CSV_DIR = OUTPUT_DIR / "csv"
TZ = timezone(timedelta(hours=8))
DAY = 86400.0
CATEGORY_ORDER = ["純茶", "奶類", "果茶", "調飲", "其他"]
# one independent random stream per component: changing one component never shifts the others
STREAMS = ["stores", "owners", "store_times", "users", "popularity", "menu", "views", "ratings", "comments",
           "favorites", "ip"]

REGION_CHAR = {"北": "北部", "中": "中部", "南": "南部", "東": "東部"}
LIMIT_RE = re.compile(r"((?:[北中南東](?:部|區)[、&＆和及與/]?)+)限定")       # 北部限定 / 中部、南部限定 / 南區&北區限定
SEASON_RE = re.compile(r"限定\s*(\d{1,2})\s*[-~～至到]\s*(\d{1,2})\s*月")      # 限定3-11月供應
SIGNATURE_RE = re.compile(r"招牌|人氣|推薦|TOP|熱賣|必喝|經典|首選", re.I)
PEARL_RE = re.compile(r"珍珠|波霸|粉圓")

ADJ = ["happy", "sweet", "lazy", "sunny", "tiny", "fuzzy", "cozy", "brave", "chill", "lucky", "silly", "quiet",
       "icy", "warm", "mellow", "crispy", "bubbly", "sleepy", "fresh", "golden", "little", "super", "pink", "blue",
       "green", "midnight", "rainy", "windy", "salty", "shy", "wild", "calm", "jolly", "fancy", "merry", "cool",
       "hungry", "busy", "smiley", "fluffy"]
NOUN = ["boba", "oolong", "matcha", "latte", "mango", "lemon", "panda", "kitty", "otter", "tiger", "cloud", "pearl",
        "jelly", "pudding", "taro", "peach", "grape", "honey", "mochi", "bean", "leaf", "owl", "fox", "bear", "duck",
        "bunny", "shiba", "corgi", "penguin", "koala", "dumpling", "bao", "toast", "cookie", "waffle", "donut",
        "straw", "tapioca", "lychee", "guava", "papaya", "kiwi", "plum", "melon", "yuzu", "jasmine", "sesame",
        "almond", "cocoa", "cream"]


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, msg: str) -> None:
        print(msg)
        self.lines.append(msg)


def ts(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def iso(x: float) -> str:
    return datetime.fromtimestamp(int(x), TZ).isoformat()


def bool_s(x) -> str:
    return "true" if x else "false"


def apportion(weights: dict, total: int, caps: dict | None = None) -> dict:
    """Largest-remainder split of `total` in proportion to `weights`, optionally capped per key."""
    out = {k: 0 for k in weights}
    s = float(sum(weights.values()))
    if total <= 0 or s <= 0:
        return out
    raw = {k: total * v / s for k, v in weights.items()}
    for k, x in raw.items():
        out[k] = int(math.floor(x)) if caps is None else min(caps[k], int(math.floor(x)))
    rest = total - sum(out.values())
    while rest > 0:
        grew = False
        for k in sorted(raw, key=lambda k: (raw[k] - out[k], weights[k]), reverse=True):
            if rest > 0 and (caps is None or out[k] < caps[k]):
                out[k] += 1
                rest -= 1
                grew = True
        if not grew:
            break
    return out


def weighted_pick(rng: np.random.Generator, w: np.ndarray, m: int) -> np.ndarray:
    """m distinct indices drawn with probability proportional to w (Efraimidis-Spirakis)."""
    if m <= 0:
        return np.array([], dtype=int)
    keys = np.log(rng.random(len(w))) / w
    return np.argpartition(-keys, m - 1)[:m]


def seconds_of_day(rng: np.random.Generator, n: int, mix: list) -> np.ndarray:
    w = np.array([m[0] for m in mix], float)
    comp = rng.choice(len(mix), size=n, p=w / w.sum())
    a = np.array([m[1] for m in mix])[comp]
    b = np.array([m[2] for m in mix])[comp]
    return np.minimum((a + rng.random(n) * (b - a)) * 3600.0, DAY - 1)


class TimeSampler:
    """Timestamps between per-row bounds [lo, hi]: the day is drawn with weights month x weekend (x exp(day /
    growth_days) when given: sign-ups), the time of day from an hour mixture (e.g. lunch 11:30-13:30, afternoon
    tea 14:30-17:00). Ratings / favourites use no growth term: the growing user base already makes them grow."""

    def __init__(self, start: float, end: float, tw: dict, growth_days: float | None = None) -> None:
        d0 = datetime.fromtimestamp(start, TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        self.day0 = d0.timestamp()
        self.n = int((end - self.day0) // DAY) + 1
        dates = [(d0 + timedelta(days=i)).date() for i in range(self.n)]
        w = np.exp(np.arange(self.n) / growth_days) if growth_days else np.ones(self.n)
        w *= np.array([tw["month"][d.month - 1] * (tw["weekend"] if d.weekday() >= 5 else 1.0) for d in dates])
        self.cdf = np.concatenate([[0.0], np.cumsum(w)])
        self.cdf /= self.cdf[-1]

    def sample(self, rng: np.random.Generator, lo, hi, mix: list) -> np.ndarray:
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        dlo = np.clip(((lo - self.day0) // DAY).astype(int), 0, self.n - 1)
        dhi = np.clip(((hi - self.day0) // DAY).astype(int), 0, self.n - 1)
        u = self.cdf[dlo] + rng.random(len(lo)) * (self.cdf[dhi + 1] - self.cdf[dlo])
        day = np.clip(np.searchsorted(self.cdf, u, side="right") - 1, dlo, dhi)
        t = self.day0 + day * DAY + seconds_of_day(rng, len(lo), mix)
        # a time of day before lo / after hi is only possible on the first / last allowed day: move it one day
        # (keeps the hour pattern); a window shorter than that gets a uniform time inside it
        t = np.where(t < lo, t + DAY, t)
        t = np.where(t > hi, t - DAY, t)
        bad = (t < lo) | (t > hi)
        t[bad] = lo[bad] + rng.random(bad.sum()) * (hi[bad] - lo[bad])
        return np.floor(t)


def product_limits(note: str) -> tuple[frozenset | None, bool]:
    """(regions the drink is sold in or None for everywhere, True when it is off-season in December)."""
    regions = None
    m = LIMIT_RE.search(note or "")
    if m:
        regions = frozenset(REGION_CHAR[ch] for ch in re.findall(r"([北中南東])(?:部|區)", m.group(1)))
    off = False
    m = SEASON_RE.search(note or "")
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        months = set(range(a, b + 1)) if a <= b else set(range(a, 13)) | set(range(1, b + 1))
        off = 12 not in months
    return regions, off


def make_handles(rng: np.random.Generator, n: int, taken: set) -> list[str]:
    out, seen = [], set(taken)
    while len(out) < n:
        a = ADJ[int(rng.integers(len(ADJ)))]
        b, c = NOUN[int(rng.integers(len(NOUN)))], NOUN[int(rng.integers(len(NOUN)))]
        form = rng.random()
        if form < 0.35:
            h = f"{a}_{b}{int(rng.integers(100)):02d}"
        elif form < 0.60:
            h = f"{b}{int(rng.integers(1980, 2009)) if rng.random() < 0.5 else int(rng.integers(100, 10000))}"
        elif form < 0.80:
            h = f"{a}{b}"
        else:
            h = f"{b}_{c}{int(rng.integers(100)):02d}" if b != c else f"{b}{int(rng.integers(1000, 10000))}"
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


def bcrypt_material(ucfg: dict, demo: list[dict], log: Log) -> tuple[list[str], dict]:
    """A pool of distinct $2b$ hashes for simulated users (random passwords, discarded) and one hash per demo
    account. Cached so reruns reuse the same salts; a demo hash is redone only when its password changed."""
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    path = SIM_DIR / "bcrypt_cache.json"
    cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    rounds, size = ucfg["bcrypt_rounds"], ucfg["hash_pool_size"]

    def hash_pw(pw: str) -> str:
        return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=rounds, prefix=b"2b")).decode()

    pool = cache.get("pool", [])
    if cache.get("rounds") != rounds or len(pool) != size:
        pool = [hash_pw(secrets.token_urlsafe(12)) for _ in range(size)]
        log(f"bcrypt: generated a new pool of {size} hashes (rounds={rounds})")
    demo_hash = {}
    for acc in demo:
        old = cache.get("demo", {}).get(acc["user_id"])
        if (cache.get("rounds") == rounds and old
                and bcrypt.checkpw(acc["password"].encode(), old.encode())):
            demo_hash[acc["user_id"]] = old
        else:
            demo_hash[acc["user_id"]] = hash_pw(acc["password"])
            log(f"bcrypt: hashed demo account {acc['user_id']}")
    path.write_text(json.dumps({"rounds": rounds, "pool": pool, "demo": demo_hash}, indent=1), encoding="utf-8")
    return pool, demo_hash


# ----------------------------------------------------------------------------------------------- stores
def export_scope(t: dict, log: Log) -> dict:
    """Keeps only brands with both stores and drinks (SPEC 二.1) and renumbers product_id 1..N in source order.
    Returns {excluded brand: reason}."""
    n_st = Counter(r["brand_name"] for r in t["stores"])
    n_dr = Counter(r["brand_name"] for r in t["products"])
    excluded = {}
    for r in t["brands"]:
        b = r["brand_name"]
        if not (n_st[b] and n_dr[b]):
            excluded[b] = (f"{n_st[b]} stores but no drinks" if n_st[b] else
                           f"{n_dr[b]} drinks but no stores" if n_dr[b] else "no stores and no drinks")
            log(f"brand left out of the hand-off package: {b} ({excluded[b]})")
    t["brands"] = [r for r in t["brands"] if r["brand_name"] not in excluded]
    t["stores"] = sorted((r for r in t["stores"] if r["brand_name"] not in excluded), key=lambda r: int(r["store_id"]))
    src = sorted((r for r in t["products"] if r["brand_name"] not in excluded), key=lambda r: int(r["product_id"]))
    new_id = {r["product_id"]: str(n) for n, r in enumerate(src, 1)}
    t["products"] = [dict(r, product_id=new_id[r["product_id"]], source_product_id=r["product_id"]) for r in src]
    t["product_categories"] = [dict(r, product_id=new_id[r["product_id"]]) for r in t["product_categories"]
                               if r["product_id"] in new_id]
    return excluded


def assign_owners(stores: list[dict], demo_owners: list[dict], cfg: dict, rng):
    """Demo owners get fixed stores; every other store goes to an owner of 1-3 stores of the same brand and
    city (franchise-like). Returns owner groups [(owner_id, [store ordinals])] and the demo CLOSED stores."""
    taken, groups, demo_closed = set(), [], set()
    for acc in demo_owners:
        spec = acc["stores"]
        cands = [o for o, s in enumerate(stores) if s["brand_name"] == spec["brand"]
                 and s["city_name"] == spec["city"] and not s["page_status"] and o not in taken]
        if len(cands) < spec["count"]:
            raise SystemExit(f"{acc['user_id']}: only {len(cands)} sampled {spec['brand']} stores in {spec['city']}")
        chosen = cands[: spec["count"]]
        taken.update(chosen)
        demo_closed.update(chosen[len(chosen) - spec.get("closed", 0):] if spec.get("closed") else [])
        groups.append((acc["user_id"], chosen))
    sizes = cfg["stores"]["owner_group_sizes"]
    k_vals = [int(k) for k in sizes]
    k_p = np.array(list(sizes.values()), float)
    by_bc = defaultdict(list)
    for o, s in enumerate(stores):
        if o not in taken:
            by_bc[(s["brand_name"], s["city_name"])].append(o)
    anon = []
    for lst in by_bc.values():
        perm = [int(x) for x in rng.permutation(lst)]
        i = 0
        while i < len(perm):
            k = k_vals[int(rng.choice(len(k_vals), p=k_p / k_p.sum()))]
            anon.append(sorted(perm[i:i + k]))
            i += k
    anon.sort(key=lambda g: g[0])
    groups += [(f"owner_{n:04d}", g) for n, g in enumerate(anon, 1)]
    return groups, demo_closed


def store_times(stores, closed: set, fixed_floor: dict, cfg: dict, rng, launch: float, snapshot: float):
    """created_at (platform onboarding wave, then steady growth), updated_at >= created_at, and the moment a
    CLOSED store closed (its updated_at; nothing can be rated or favourited there afterwards)."""
    sc = cfg["stores"]
    onboard_end = ts(sc["onboarding_end"])
    n = len(stores)
    created, updated, end = np.zeros(n), np.zeros(n), np.full(n, snapshot)
    for o in range(n):
        if o in fixed_floor:                     # demo owner's stores: opened right after the account
            c = fixed_floor[o] + DAY * (1 + rng.random() * 20)
        elif rng.random() < sc["onboarding_share"]:
            c = launch + 3 * DAY + rng.random() * (onboard_end - launch - 3 * DAY)
        else:
            c = onboard_end + rng.random() * (snapshot - 30 * DAY - onboard_end)
        c = math.floor(c)
        if o in closed:
            lo = max(c + 30 * DAY, snapshot - sc["closed_within_days"] * DAY)
            u = max(c + 3600, math.floor(lo + rng.random() * max(0.0, snapshot - 3600 - lo)))
            updated[o] = end[o] = u
        elif rng.random() < sc["never_updated_share"]:
            updated[o] = c
        else:
            updated[o] = math.floor(c + rng.random() * (snapshot - c))
        created[o] = c
    return created, updated, end


# -------------------------------------------------------------------------------------------- popularity
def product_popularity(prods: list[dict], by_brand: dict, cfg: dict, rng):
    """Zipf weight, quality (mean score on 1-10) and 'dud' flag per drink, ranked inside its brand."""
    pc, rc = cfg["popularity"], cfg["ratings"]
    n_all = len(prods)
    weight, quality, dud = np.zeros(n_all), np.zeros(n_all), np.zeros(n_all, bool)
    for idx in by_brand.values():
        n = len(idx)
        score = np.empty(n)
        for j, i in enumerate(idx):
            p, s = prods[i], 1.0
            if SIGNATURE_RE.search(p["note"]) or SIGNATURE_RE.search(p["name"]):
                s *= 3.0
            if PEARL_RE.search(p["name"]):
                s *= 1.6
            s *= 1.3 if "奶類" in p["cats"] else 1.0
            s *= 1.15 if "果茶" in p["cats"] else 1.0
            s *= 0.6 if "其他" in p["cats"] else 1.0
            if p["regions"] or p["seasonal_off"] or "限定" in p["note"] or "限定" in p["name"]:
                s *= 0.7
            s *= 1.3 - 0.6 * (j / max(1, n - 1))   # earlier on the official menu = more prominent
            score[j] = s * rng.lognormal(0.0, 0.5)
        rank = np.empty(n, int)
        rank[np.argsort(-score, kind="stable")] = np.arange(1, n + 1)
        pct = (rank - 1) / max(1, n - 1)
        q = rc["quality_base"] + rc["quality_span"] * (1 - pct) ** 2 + rng.normal(0, 0.35, n)
        n_dud = max(1 if n >= 12 else 0, int(round(rc["dud_share"] * n)))
        cand = np.flatnonzero(pct >= 0.4)
        ia = np.array(idx)
        if n_dud and len(cand):
            pick = rng.choice(cand, size=min(n_dud, len(cand)), replace=False)
            q[pick] = rc["dud_mean"] + rng.normal(0, 0.5, len(pick))
            dud[ia[pick]] = True
        weight[ia] = 1.0 / rank ** pc["product_zipf_s"]
        quality[ia] = q
    return weight, quality, dud


def store_popularity(stores, closed: set, real: dict, region_of: dict, cfg: dict, rng) -> np.ndarray:
    pc = cfg["popularity"]
    med = float(np.median(list(real.values())))
    heat = np.empty(len(stores))
    for o, s in enumerate(stores):
        city = s["city_name"]
        heat[o] = ((real[s["brand_name"]] / med) ** pc["brand_heat_exponent"]
                   * pc["city_heat"].get(city, pc["region_heat"][region_of[city]])
                   * rng.lognormal(0.0, pc["store_noise_sigma"])
                   * (pc["closed_heat_factor"] if o in closed else 1.0))
    rank = np.empty(len(stores), int)
    rank[np.argsort(-heat, kind="stable")] = np.arange(1, len(stores) + 1)
    return 1.0 / (rank + pc["store_zipf_offset"]) ** pc["store_zipf_s"]


# ------------------------------------------------------------------------------------------ store menus
def build_menus(stores, closed: set, prods, by_brand, pweight, region_of: dict, cfg: dict, rng):
    """Each store lists 85-100% of its brand's drinks (popular ones are kept more often, region-limited ones
    only where they are sold); price = default (large cup) +5 for part of Taipei / New Taipei stores, -5 for
    part of central / southern stores; CLOSED stores and off-season drinks are unavailable."""
    sc = cfg["store_products"]
    lo_f, hi_f = sc["listing_range"]
    sp_o, sp_i, price, avail = [], [], [], []
    offsets, fractions = Counter(), []
    for o, s in enumerate(stores):
        idx = by_brand.get(s["brand_name"], [])
        if not idx:
            continue
        region = region_of[s["city_name"]]
        elig = [i for i in idx if prods[i]["regions"] is None or region in prods[i]["regions"]]
        n = len(idx)
        k = int(round(rng.uniform(lo_f, hi_f) * n))
        k = min(len(elig), max(math.ceil(lo_f * n - 1e-9), k))
        w = pweight[elig] ** 0.5
        pick = sorted((int(elig[j]) for j in rng.choice(len(elig), size=k, replace=False, p=w / w.sum())),
                      key=lambda i: prods[i]["pid"])
        if s["city_name"] in sc["plus5_cities"] and rng.random() < sc["plus5_share"]:
            off = 5
        elif region in sc["minus5_regions"] and rng.random() < sc["minus5_share"]:
            off = -5
        else:
            off = 0
        offsets[off] += 1
        fractions.append(k / n)
        for i in pick:
            sp_o.append(o)
            sp_i.append(i)
            price.append(prods[i]["price"] + off)
            avail.append(o not in closed and not prods[i]["seasonal_off"]
                         and rng.random() < sc["open_available_ratio"])
    return (np.array(sp_o), np.array(sp_i), np.array(price), np.array(avail, bool), offsets,
            np.array(fractions))


class PairSampler:
    """Draws store_products rows for one user: a store (home city with probability home_share, otherwise
    anywhere; both by Zipf store weight), then a drink of that store's menu by Zipf drink weight. Rows whose
    store did not exist / had closed in the user's time window are redrawn; a user never gets a row twice."""

    def __init__(self, sp_o, sp_i, pweight, sweight, store_city, home_share, store_lo, store_hi) -> None:
        self.C = np.empty(len(sp_o))
        starts = np.flatnonzero(np.r_[True, sp_o[1:] != sp_o[:-1]])
        ends = np.r_[starts[1:], len(sp_o)]
        has = np.zeros(len(sweight), bool)
        for a, b in zip(starts, ends):
            w = pweight[sp_i[a:b]]
            c = np.cumsum(w) / w.sum()
            c[-1] = 1.0
            self.C[a:b] = sp_o[a] + c          # store o's rows occupy (o, o + 1]
            has[sp_o[a]] = True
        ords = np.flatnonzero(has)
        self.glob = (ords, sweight[ords] / sweight[ords].sum())
        self.city = {}
        for city in sorted({store_city[o] for o in ords}):
            oc = np.array([o for o in ords if store_city[o] == city])
            self.city[city] = (oc, sweight[oc] / sweight[oc].sum())
        self.home_share, self.store_lo, self.store_hi = home_share, store_lo, store_hi

    def sample(self, rng, k: int, home: str | None, lo_user: float, hi_user: float, exclude=()) -> list[int]:
        chosen, seen, need = [], set(exclude), k
        for _ in range(12):
            if need <= 0:
                break
            m = 2 * need + 4
            if home in self.city:
                nh = int(rng.binomial(m, self.home_share))
                o = rng.permutation(np.concatenate([rng.choice(self.city[home][0], nh, p=self.city[home][1]),
                                                    rng.choice(self.glob[0], m - nh, p=self.glob[1])]))
            else:
                o = rng.choice(self.glob[0], m, p=self.glob[1])
            rows = np.searchsorted(self.C, o + rng.random(m), side="right")
            ok = (np.minimum(hi_user, self.store_hi[o]) - np.maximum(lo_user, self.store_lo[o])) > 3600
            for r, good in zip(rows.tolist(), ok.tolist()):
                if good and r not in seen:
                    seen.add(r)
                    chosen.append(r)
                    need -= 1
                    if need == 0:
                        break
        return chosen


# ------------------------------------------------------------------------------------------------ main
def main() -> int:
    log = Log()
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["accounts"]
    rngs = dict(zip(STREAMS, (np.random.default_rng(s) for s in np.random.SeedSequence(cfg["seed"]).spawn(len(STREAMS)))))
    launch, snapshot = ts(cfg["platform_launch"]), ts(cfg["snapshot"])
    region_of = {c: r for r, cs in cfg["regions"].items() for c in cs}
    log(f"simulate_data.py  seed={cfg['seed']}  snapshot={cfg['snapshot']}  launch={cfg['platform_launch']}")

    # ---- real tables
    t = {n: read_csv(PROCESSED_DIR / f"{n}.csv") for n in ("cities", "districts", "brands", "categories", "products",
                                                          "product_categories", "products_detail", "stores")}
    if {r["category_name"] for r in t["categories"]} != set(CATEGORY_ORDER):
        raise SystemExit(f"data/processed/categories.csv must be exactly {CATEGORY_ORDER}")
    missing = sorted({r["city_name"] for r in t["cities"]} - set(region_of))
    if missing:
        raise SystemExit(f"cities without a region in simulation.json: {missing}")
    n_src = {k: len(t[k]) for k in ("brands", "stores", "products")}
    excluded = export_scope(t, log)
    log(f"export scope: {len(t['brands'])} brands, {len(t['stores'])} stores, {len(t['products'])} drinks "
        f"(data/processed/ has {n_src['brands']}, {n_src['stores']}, {n_src['products']})")
    cats = defaultdict(list)
    for r in t["product_categories"]:
        cats[r["product_id"]].append(r["category_name"])
    detail = {r["product_id"]: r for r in t["products_detail"]}
    prods, by_brand = [], defaultdict(list)
    for r in t["products"]:
        note = detail.get(r["source_product_id"], {}).get("note", "")
        regions, off = product_limits(note)
        p = {"pid": int(r["product_id"]), "brand": r["brand_name"], "name": r["product_name"],
             "price": int(r["default_price"]), "cats": cats[r["product_id"]], "note": note,
             "regions": regions, "seasonal_off": off}
        p["features"] = drink_features(p["name"], p["cats"])
        by_brand[p["brand"]].append(len(prods))
        prods.append(p)
    n_prod = Counter(p["brand"] for p in prods)
    limited = [(p["brand"], p["name"], sorted(p["regions"]) if p["regions"] else "all", p["seasonal_off"])
               for p in prods if p["regions"] or p["seasonal_off"]]
    log(f"products: {len(prods)} real drinks; {len(limited)} region-limited / off-season in December")

    # ---- stores, owners, status, timestamps
    stores = t["stores"]                      # every real store of the exported brands (SPEC: no upper limit)
    S = len(stores)
    real = Counter(s["brand_name"] for s in stores)
    for b, n in real.most_common():
        log(f"    {b:<14} stores {n:>4}   drinks {n_prod[b]:>4}")
    demo_owners = [a for a in demo if a["role"] == "store_owner"]
    groups, demo_closed = assign_owners(stores, demo_owners, cfg, rngs["owners"])
    demo_store_owner = {o: uid for uid, g in groups if uid.startswith("demo_") for o in g}
    rng = rngs["stores"]
    closed = {o for o, s in enumerate(stores) if s["page_status"]} | demo_closed
    n_closed = int(round(cfg["stores"]["closed_ratio"] * S))
    pool = [o for o in range(S) if o not in closed and o not in demo_store_owner]
    closed |= {int(o) for o in rng.choice(pool, size=max(0, n_closed - len(closed)), replace=False)}
    demo_created = {a["user_id"]: ts(a["created_at"]) for a in demo}
    s_created, s_updated, s_end = store_times(stores, closed, {o: demo_created[u] for o, u in demo_store_owner.items()},
                                              cfg, rngs["store_times"], launch, snapshot)
    owner_of = {o: uid for uid, g in groups for o in g}
    log(f"stores: {S} kept, {len(closed)} CLOSED ({len(closed) / S:.1%}; {sum(1 for s in stores if s['page_status'])}"
        f" from 整修/裝修 notices), {len(groups)} owners "
        f"(store counts {dict(sorted(Counter(len(g) for _, g in groups).items()))})")

    # ---- users
    rng = rngs["users"]
    ucfg = cfg["users"]
    pool_hash, demo_hash = bcrypt_material(ucfg, demo, log)
    tw = cfg["time_weights"]
    signup_ts = TimeSampler(launch - 30 * DAY, snapshot, tw, tw["signup_growth_days"])
    tsamp = TimeSampler(launch - 30 * DAY, snapshot, tw)
    users = []
    for a in demo:
        users.append({"user_id": a["user_id"], "role": a["role"], "created": demo_created[a["user_id"]],
                      "hash": demo_hash[a["user_id"]], "email": f"{a['user_id']}@example.com", "failed": 0,
                      "locked": None, "demo": True, "home": a.get("home_city"),
                      "fixed_r": a.get("ratings", 0), "fixed_f": a.get("favorites", 0)})
    for uid, g in groups:
        if uid.startswith("demo_"):
            continue
        first = min(s_created[o] for o in g)
        created = max(launch - 14 * DAY, first - 3600 - rng.random() * 21 * DAY)
        users.append({"user_id": uid, "role": "store_owner", "created": math.floor(created), "demo": False})
    n_normal = ucfg["normal_users"]           # store owners follow from the stores; normal users are fixed
    n_new = n_normal - sum(1 for a in demo if a["role"] == "normal_user")
    handles = make_handles(rng, n_new, {u["user_id"] for u in users})
    created = signup_ts.sample(rng, np.full(n_new, launch), np.full(n_new, snapshot - DAY), ucfg["signup_hour_mix"])
    # home city: where the (menu-carrying) stores are, weighted by city popularity
    pcfg = cfg["popularity"]
    city_w = Counter()
    for o, s in enumerate(stores):
        if by_brand.get(s["brand_name"]):
            city = s["city_name"]
            city_w[city] += pcfg["city_heat"].get(city, pcfg["region_heat"][region_of[city]])
    home_cities = sorted(city_w)
    hp = np.array([city_w[c] for c in home_cities], float)
    homes = rng.choice(len(home_cities), size=n_new, p=hp / hp.sum())
    for h, c, hc in zip(handles, created, homes):
        users.append({"user_id": h, "role": "normal_user", "created": float(c), "demo": False,
                      "home": home_cities[int(hc)]})
    domains = list(ucfg["email_domains"])
    dp = np.array(list(ucfg["email_domains"].values()), float)
    nondemo = [u for u in users if not u["demo"]]
    for u in nondemo:
        u["hash"] = pool_hash[int(rng.integers(len(pool_hash)))]
        u["email"] = (f"{u['user_id']}@{domains[int(rng.choice(len(domains), p=dp / dp.sum()))]}"
                      if rng.random() < ucfg["email_ratio"] else None)
        u["failed"], u["locked"] = 0, None
    for j in rng.choice(len(nondemo), size=int(round(ucfg["locked_ratio"] * len(nondemo))), replace=False):
        u = nondemo[int(j)]
        u["failed"] = int(rng.choice([5, 6, 7, 8, 9], p=[0.4, 0.25, 0.15, 0.12, 0.08]))
        last_fail = max(u["created"] + 600, snapshot - 14 * DAY + rng.random() * (14 * DAY - 600))
        u["locked"] = math.floor(last_fail + 60 * int(rng.choice([15, 30, 60])))
    uidx = {u["user_id"]: i for i, u in enumerate(users)}
    log(f"users: {len(users)} = {sum(u['role'] == 'store_owner' for u in users)} store_owner + "
        f"{sum(u['role'] == 'normal_user' for u in users)} normal_user (5 demo accounts; expected normal {n_normal})")

    # ---- popularity, menus, views
    pweight, quality, dud = product_popularity(prods, by_brand, cfg, rngs["popularity"])
    sweight = store_popularity(stores, closed, real, region_of, cfg, rngs["popularity"])
    sp_o, sp_i, sp_price, sp_avail, offsets, fractions = build_menus(stores, closed, prods, by_brand, pweight,
                                                                     region_of, cfg, rngs["menu"])
    log(f"store_products: {len(sp_o)} rows; listing {fractions.min():.0%}-{fractions.max():.0%} of the brand menu "
        f"(mean {fractions.mean():.1%}); store price offsets {dict(sorted(offsets.items()))}; "
        f"available {sp_avail.mean():.1%}")
    vc = cfg["views"]
    rng = rngs["views"]
    views = vc["mean_per_store"] * S * sweight / sweight.sum() * rng.lognormal(0, vc["noise_sigma"], S)
    views[sorted(closed)] *= vc["closed_factor"]
    views = np.maximum(0, np.rint(views)).astype(int)
    log(f"store_monthly_views: median {int(np.median(views))}, p90 {int(np.percentile(views, 90))}, "
        f"max {views.max()}, CLOSED median {int(np.median(views[sorted(closed)]))}")

    # ---- ratings
    rc, ac = cfg["ratings"], cfg["activity"]
    rng = rngs["ratings"]
    win_start = ts(rc["window_start"])
    store_city = [s["city_name"] for s in stores]
    sampler = PairSampler(sp_o, sp_i, pweight, sweight, store_city, ac["home_city_share"], s_created, s_end)
    normal = [i for i, u in enumerate(users) if u["role"] == "normal_user"]
    sim = [i for i in normal if not users[i]["demo"]]
    act = rng.lognormal(0, ac["sigma"], len(sim))
    u_created = np.array([users[i]["created"] for i in sim])
    lam = act * np.clip((snapshot - np.maximum(u_created, win_start)) / (snapshot - win_start), 0, 1)
    demo_r = sum(users[i].get("fixed_r", 0) for i in normal if users[i]["demo"])
    lam *= (rc["target"] - demo_r) / lam.sum()
    k_r = dict(zip(sim, np.minimum(rng.poisson(lam), ac["max_ratings_per_user"]).tolist()))
    k_r.update({i: users[i]["fixed_r"] for i in normal if users[i]["demo"]})
    r_user, r_row = [], []
    for i in normal:
        u = users[i]
        rows = sampler.sample(rng, k_r[i], u["home"], max(win_start, u["created"]), snapshot)
        r_user += [i] * len(rows)
        r_row += rows
    r_user, r_row = np.array(r_user), np.array(r_row)
    ro, ri = sp_o[r_row], sp_i[r_row]
    n_r = len(r_row)
    store_eff = rng.normal(0, rc["store_sd"], S)
    user_bias = rng.normal(0, rc["user_sd"], len(users))
    score = np.clip(np.rint(quality[ri] + store_eff[ro] + user_bias[r_user] + rng.normal(0, rc["noise_sd"], n_r)),
                    1, 10).astype(int)
    all_created = np.array([u["created"] for u in users])
    r_lo = np.maximum(np.maximum(win_start, all_created[r_user]), s_created[ro])
    r_hi = np.minimum(snapshot, s_end[ro])
    r_time = tsamp.sample(rng, r_lo, r_hi, rc["hour_mix"])
    has_c = np.zeros(n_r, bool)
    has_c[weighted_pick(rng, 1 + 0.6 * ((score <= 4) | (score >= 9)), int(round(rc["comment_ratio"] * n_r)))] = True
    edited = np.zeros(n_r, bool)
    edited[weighted_pick(rng, 1 + 1.0 * has_c, int(round(rc["edited_ratio"] * n_r)))] = True
    deleted = np.zeros(n_r, bool)
    deleted[weighted_pick(rng, 1 + 1.5 * (score <= 4), int(round(rc["deleted_ratio"] * n_r)))] = True
    writer = CommentWriter(rngs["comments"])
    comments = [writer.write(prods[i]["name"], prods[i]["features"], int(sc)) if c else None
                for i, sc, c in zip(ri.tolist(), score.tolist(), has_c.tolist())]
    log(f"product_ratings: {n_r} rows, mean score {score.mean():.2f}, "
        f"8-10 {np.mean(score >= 8):.1%}, 1-4 {np.mean(score <= 4):.1%}, comment {has_c.mean():.1%}, "
        f"edited {edited.mean():.1%}, deleted {deleted.mean():.1%}")

    # ---- favourites (part of them are drinks the user rated 8+)
    fc = cfg["favorites"]
    rng = rngs["favorites"]
    lam_f = (act ** 0.8 * rng.lognormal(0, 0.5, len(sim))
             * np.clip((snapshot - u_created) / (snapshot - launch), 0, 1))
    demo_f = sum(users[i].get("fixed_f", 0) for i in normal if users[i]["demo"])
    lam_f *= (fc["target"] - demo_f) / lam_f.sum()
    k_f = dict(zip(sim, np.minimum(rng.poisson(lam_f), ac["max_favorites_per_user"]).tolist()))
    k_f.update({i: users[i]["fixed_f"] for i in normal if users[i]["demo"]})
    high = defaultdict(list)
    for j in np.flatnonzero((score >= 8) & ~deleted).tolist():
        high[int(r_user[j])].append((int(r_row[j]), float(r_time[j])))
    f_user, f_row, f_time = [], [], []
    s_user, s_row = [], []                    # favourites that still need a timestamp
    for i in normal:
        u, k = users[i], k_f[i]
        if k <= 0:
            continue
        hi_list = high.get(i, [])
        k1 = min(len(hi_list), int(round(fc["from_high_ratings_share"] * k)))
        first = [hi_list[int(j)] for j in rng.choice(len(hi_list), size=k1, replace=False)] if k1 else []
        for row, rt in first:
            f_user.append(i)
            f_row.append(row)
            f_time.append(math.floor(min(rt + rng.random() * 20 * DAY, s_end[sp_o[row]], snapshot)))
        rest = sampler.sample(rng, k - k1, u["home"], max(launch, u["created"]), snapshot,
                              exclude=[row for row, _ in first])
        s_user += [i] * len(rest)
        s_row += rest
    s_user, s_row = np.array(s_user, int), np.array(s_row, int)
    so = sp_o[s_row]
    s_time = tsamp.sample(rng, np.maximum(np.maximum(launch, all_created[s_user]), s_created[so]),
                          np.minimum(snapshot, s_end[so]), fc["hour_mix"])
    f_user = np.concatenate([np.array(f_user, int), s_user])
    f_row = np.concatenate([np.array(f_row, int), s_row])
    f_time = np.concatenate([np.array(f_time, float), s_time])
    log(f"user_favorites: {len(f_row)} rows ({len(f_row) - len(s_row)} from the user's own 8+ ratings)")

    # ---- ip_rate_limits (reserved documentation / benchmark ranges only)
    ic = cfg["ip_rate_limits"]
    rng = rngs["ip"]
    quotas = apportion(ic["ranges"], ic["total"])
    ips = []
    for net_s, q in quotas.items():
        net, got = ipaddress.ip_network(net_s), set()
        while len(got) < q:
            ip = str(net.network_address + int(rng.integers(1, net.num_addresses - 1)))
            if not ip.endswith((".0", ".255")):
                got.add(ip)
        ips += sorted(got, key=lambda x: ipaddress.ip_address(x))
    ips = [ips[int(j)] for j in rng.permutation(len(ips))]
    n_ban = int(round(ic["banned_share"] * len(ips)))
    ban_m = [int(k) for k in ic["ban_minutes"]]
    ban_p = np.array(list(ic["ban_minutes"].values()), float)
    ip_rows = []
    for j, ip in enumerate(ips):
        last = math.floor(snapshot - 60 - rng.random() * (ic["window_days"] * DAY - 60))
        if j < n_ban:
            failed = int(rng.integers(20, 81)) if rng.random() < 0.1 else 4 + int(rng.geometric(0.35))
            banned = iso(last + 60 * ban_m[int(rng.choice(len(ban_m), p=ban_p / ban_p.sum()))])
        else:
            failed, banned = int(rng.choice([1, 2, 3, 4], p=[0.42, 0.27, 0.18, 0.13])), None
        ip_rows.append({"ip_address": ip, "failed_attempts": failed, "banned_until": banned, "_t": last,
                        "last_attempt_at": iso(last)})
    ip_rows.sort(key=lambda r: (r["_t"], r["ip_address"]))
    log(f"ip_rate_limits: {len(ip_rows)} rows ({n_ban} banned) from {', '.join(ic['ranges'])}")

    # ---- write the hand-off CSVs
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    out = {}
    out["01_cities"] = write_csv(CSV_DIR / "01_cities.csv", t["cities"], ["city_name"])
    out["02_districts"] = write_csv(CSV_DIR / "02_districts.csv", t["districts"], ["city_name", "district_name"])
    out["03_brands"] = write_csv(CSV_DIR / "03_brands.csv", t["brands"], ["brand_name"])
    out["04_categories"] = write_csv(CSV_DIR / "04_categories.csv", [{"category_name": c} for c in CATEGORY_ORDER],
                                     ["category_name"])
    order = [i for i, u in enumerate(users) if u["demo"]] + sorted(
        (i for i, u in enumerate(users) if not u["demo"]), key=lambda i: (users[i]["created"], users[i]["user_id"]))
    out["05_users"] = write_csv(CSV_DIR / "05_users.csv", (
        {"user_id": users[i]["user_id"], "password_hashed": users[i]["hash"], "bind_email": users[i]["email"],
         "role": users[i]["role"], "failed_login_attempts": users[i]["failed"],
         "locked_until": iso(users[i]["locked"]) if users[i]["locked"] else None,
         "created_at": iso(users[i]["created"])} for i in order),
        ["user_id", "password_hashed", "bind_email", "role", "failed_login_attempts", "locked_until", "created_at"])
    out["06_stores"] = write_csv(CSV_DIR / "06_stores.csv", (
        {"store_id": o + 1, "owner_id": owner_of[o], "brand_name": s["brand_name"], "city_name": s["city_name"],
         "district_name": s["district_name"], "store_name": s["store_name"],
         "operating_status": "CLOSED" if o in closed else "OPEN", "created_at": iso(s_created[o]),
         "updated_at": iso(s_updated[o])} for o, s in enumerate(stores)),
        ["store_id", "owner_id", "brand_name", "city_name", "district_name", "store_name", "operating_status",
         "created_at", "updated_at"])
    out["07_products"] = write_csv(CSV_DIR / "07_products.csv", t["products"],
                                   ["product_id", "brand_name", "product_name", "default_price"])
    out["08_product_categories"] = write_csv(CSV_DIR / "08_product_categories.csv", t["product_categories"],
                                             ["product_id", "category_name"])
    out["09_store_products"] = write_csv(CSV_DIR / "09_store_products.csv", (
        {"store_id": int(o) + 1, "product_id": prods[int(i)]["pid"], "sell_price": int(p), "is_available": bool_s(a)}
        for o, i, p, a in zip(sp_o, sp_i, sp_price, sp_avail)),
        ["store_id", "product_id", "sell_price", "is_available"])
    out["10_store_monthly_views"] = write_csv(CSV_DIR / "10_store_monthly_views.csv", (
        {"store_id": o + 1, "year_month": cfg["year_month"], "view_count": int(views[o])} for o in range(S)),
        ["store_id", "year_month", "view_count"])
    fo = np.lexsort((f_row, f_user, f_time))
    out["11_user_favorites"] = write_csv(CSV_DIR / "11_user_favorites.csv", (
        {"user_id": users[int(f_user[j])]["user_id"], "store_id": int(sp_o[f_row[j]]) + 1,
         "product_id": prods[int(sp_i[f_row[j]])]["pid"], "created_at": iso(f_time[j])} for j in fo),
        ["user_id", "store_id", "product_id", "created_at"])
    ro_ = np.lexsort((r_row, r_user, r_time))
    out["12_product_ratings"] = write_csv(CSV_DIR / "12_product_ratings.csv", (
        {"user_id": users[int(r_user[j])]["user_id"], "store_id": int(ro[j]) + 1, "product_id": prods[int(ri[j])]["pid"],
         "score": int(score[j]), "updated_at": iso(r_time[j]), "comment": comments[j],
         "is_edited": bool_s(edited[j]), "is_deleted": bool_s(deleted[j])} for j in ro_),
        ["user_id", "store_id", "product_id", "score", "updated_at", "comment", "is_edited", "is_deleted"])
    out["13_ip_rate_limits"] = write_csv(CSV_DIR / "13_ip_rate_limits.csv", ip_rows,
                                         ["ip_address", "failed_attempts", "banned_until", "last_attempt_at"])
    for name, n in out.items():
        log(f"wrote output/csv/{name}.csv  {n:>7,} rows")

    # ---- traceability + statistics for DATA_REPORT.md
    SIM_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(SIM_DIR / "product_map.csv", (
        {"product_id": r["product_id"], "source_product_id": r["source_product_id"], "brand_name": r["brand_name"],
         "product_name": r["product_name"]} for r in t["products"]),
        ["product_id", "source_product_id", "brand_name", "product_name"])
    write_csv(SIM_DIR / "store_map.csv", (
        {"store_id": o + 1, "source_store_id": s["store_id"], "brand_name": s["brand_name"], "city_name": s["city_name"],
         "district_name": s["district_name"], "store_name": s["store_name"], "address": s["address"],
         "page_status": s["page_status"], "operating_status": "CLOSED" if o in closed else "OPEN",
         "owner_id": owner_of[o], "source_url": s["source_url"]} for o, s in enumerate(stores)),
        ["store_id", "source_store_id", "brand_name", "city_name", "district_name", "store_name", "address",
         "page_status", "operating_status", "owner_id", "source_url"])
    r_hour = (r_time - tsamp.day0) % DAY / 3600
    fav_prod = Counter(sp_i[f_row].tolist())
    top_prod = sum(n for _, n in fav_prod.most_common(max(1, len(prods) // 10)))
    rat_store = np.bincount(ro, minlength=S)
    stats = {
        "row_counts": out,
        "export_scope": {"source": n_src, "exported": {"brands": len(t["brands"]), "stores": S,
                                                       "products": len(prods)},
                         "excluded_brands": excluded},
        "stores": {"total": S, "per_brand": {b: {"stores": real[b], "products": n_prod[b]} for b in real},
                   "closed": len(closed), "closed_from_page_notice": sum(1 for s in stores if s["page_status"]),
                   "by_city": dict(Counter(s["city_name"] for s in stores).most_common()),
                   "owners": len(groups),
                   "stores_per_owner": dict(sorted(Counter(len(g) for _, g in groups).items()))},
        "users": {"total": len(users), "store_owner": sum(u["role"] == "store_owner" for u in users),
                  "normal_user": sum(u["role"] == "normal_user" for u in users),
                  "demo_accounts": [a["user_id"] for a in demo],
                  "email_share": round(sum(bool(u["email"]) for u in users) / len(users), 4),
                  "locked": sum(1 for u in users if u["locked"]), "bcrypt_pool": len(pool_hash)},
        "store_products": {"rows": len(sp_o), "listing_share_min": round(float(fractions.min()), 4),
                           "listing_share_mean": round(float(fractions.mean()), 4),
                           "store_price_offsets": {str(k): v for k, v in sorted(offsets.items())},
                           "available_share": round(float(sp_avail.mean()), 4),
                           "region_limited_or_off_season": [list(map(str, x)) for x in limited]},
        "views": {"median": int(np.median(views)), "p90": int(np.percentile(views, 90)), "max": int(views.max()),
                  "closed_median": int(np.median(views[sorted(closed)])), "total": int(views.sum())},
        "ratings": {"rows": n_r, "score_hist": {str(k): int(v) for k, v in sorted(Counter(score.tolist()).items())},
                    "mean": round(float(score.mean()), 3), "comment_share": round(float(has_c.mean()), 4),
                    "edited_share": round(float(edited.mean()), 4), "deleted_share": round(float(deleted.mean()), 4),
                    "lunch_or_afternoon_share": round(float(np.mean(((r_hour >= 11.5) & (r_hour < 13.5))
                                                                    | ((r_hour >= 14.5) & (r_hour < 17)))), 4),
                    "top10pct_stores_share": round(float(np.sort(rat_store)[::-1][: max(1, S // 10)].sum() / n_r), 4),
                    "duds": int(dud.sum())},
        "favorites": {"rows": int(len(f_row)), "from_own_high_ratings": int(len(f_row) - len(s_row)),
                      "top10pct_products_share": round(top_prod / max(1, len(f_row)), 4)},
        "ip_rate_limits": {"rows": len(ip_rows), "banned": n_ban},
        "config": cfg,
    }
    (SIM_DIR / "simulation_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "simulation.log").write_text("\n".join(log.lines) + "\n", encoding="utf-8")
    print("\nbuilding the hand-off documents (src/build_handoff.py) ...")
    import build_handoff  # noqa: E402  -- imported here because it imports helpers from this module
    rc = build_handoff.main()
    print("\nnext: python src/validate_data.py")
    return rc


if __name__ == "__main__":
    sys.exit(main())
