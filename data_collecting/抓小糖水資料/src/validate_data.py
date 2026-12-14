"""Project validator required by CLAUDE.md: `python src/validate_data.py` must report 100% PASS.

Source of truth (user's rule, 2026-12-13): the live Supabase database, exported to docx/message.txt
(NOT NULL + CHECK constraints), docx/FK.txt (foreign keys) and docx/supabase_schema.sql (its pg_dump without the
data: column order and types, UNIQUE keys, indexes, RLS, grants). docx/SPEC.md adds column lists, keys,
business rules and simulation targets. One exception, from CLAUDE.md: stores.operating_status is only
'OPEN' or 'CLOSED' -- the DB still accepts 'BREAK', which the app will drop, so it must never be generated.

Stage 1  data/processed/   real tables collected by the crawlers (check_processed.py)
Stage 2  output/csv/       the 13-table hand-off package
  [format] file exists, UTF-8 without BOM, no 臺, header == SPEC column list, no ragged rows / stray spaces
  [db]     every NOT NULL / CHECK constraint in docx/message.txt (incl. the column position encoded in the
           constraint name), every foreign key in docx/FK.txt (composite keys rebuilt from its cross product),
           primary keys, column types (int2/int4/int8, bool, timestamptz, bpchar), and from
           docx/supabase_schema.sql: column order, varchar(n) lengths, NOT NULL, every UNIQUE key, and that the
           CHECK / FK lists above are exactly the live ones
  [rule]   CLAUDE.md rules: OPEN/CLOSED only, '2026-12', the 5 categories, bcrypt $2b$, owner is a store_owner,
           store/product brand match, positive integer large-cup prices
  [spec]   SPEC.md domains and simulation targets: export scope (every real store / drink of the brands that
           have both, nothing else -- compared with data/processed/), minimum row counts (SPEC sets no upper
           limit), shares, distributions, time windows, demo logins
  [handoff] SPEC section 三 2-4, as the user changed it on 2026-12-14 (build a new Supabase database by pasting):
           output/sql/import_supabase.sql (step 1, SQL Editor: every schema object of docx/supabase_schema.sql,
           categories via INSERT ... ON CONFLICT DO NOTHING), output/sql/import_csv.psql (step 2 with psql: \\copy
           of every other CSV in FK order), output/sql/finish_import.sql (step 3, SQL Editor: identity back to
           GENERATED ALWAYS, the SPEC sequence resets, a result check), output/README_FOR_TEAMMATE.md (the steps,
           every demo login) and output/DATA_REPORT.md exist and match the CSVs (src/build_handoff.py writes them)
Exit code 0 only when every check passes. `--csv-dir DIR` validates another copy of the 13 CSVs (default
output/csv/), e.g. a package a teammate edited by hand; the [handoff] checks then do not run.
"""
from __future__ import annotations

import csv
import hashlib
import io
import ipaddress
import json
import math
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import bcrypt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import pgdump  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "csv"
DOCX = ROOT / "docx"
SCHEMA_DUMP = DOCX / "supabase_schema.sql"
DEMO_PATH = ROOT / "src" / "config" / "demo_accounts.json"
PROCESSED = ROOT / "data" / "processed"
CATEGORIES = {"純茶", "奶類", "果茶", "調飲", "其他"}
NORTH_PLUS = {"台北市", "新北市"}
CENTRAL_SOUTH = {"苗栗縣", "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣", "台南市", "高雄市", "屏東縣"}

SCHEMA = {  # SPEC section 一: file -> (columns in order, primary key)
    "01_cities": (["city_name"], ["city_name"]),
    "02_districts": (["city_name", "district_name"], ["city_name", "district_name"]),
    "03_brands": (["brand_name"], ["brand_name"]),
    "04_categories": (["category_name"], ["category_name"]),
    "05_users": (["user_id", "password_hashed", "bind_email", "role", "failed_login_attempts", "locked_until",
                  "created_at"], ["user_id"]),
    "06_stores": (["store_id", "owner_id", "brand_name", "city_name", "district_name", "store_name",
                   "operating_status", "created_at", "updated_at"], ["store_id"]),
    "07_products": (["product_id", "brand_name", "product_name", "default_price"], ["product_id"]),
    "08_product_categories": (["product_id", "category_name"], ["product_id", "category_name"]),
    "09_store_products": (["store_id", "product_id", "sell_price", "is_available"], ["store_id", "product_id"]),
    "10_store_monthly_views": (["store_id", "year_month", "view_count"], ["store_id", "year_month"]),
    "11_user_favorites": (["user_id", "store_id", "product_id", "created_at"], ["user_id", "store_id", "product_id"]),
    "12_product_ratings": (["user_id", "store_id", "product_id", "score", "updated_at", "comment", "is_edited",
                            "is_deleted"], ["user_id", "store_id", "product_id"]),
    "13_ip_rate_limits": (["ip_address", "failed_attempts", "banned_until", "last_attempt_at"], ["ip_address"]),
}
TABLE_FILE = {name[3:]: name for name in SCHEMA}
TYPES = {  # SPEC section 一 column types
    "05_users": {"failed_login_attempts": "int4", "locked_until": "timestamptz", "created_at": "timestamptz"},
    "06_stores": {"store_id": "int4", "created_at": "timestamptz", "updated_at": "timestamptz"},
    "07_products": {"product_id": "int8", "default_price": "int4"},
    "08_product_categories": {"product_id": "int8"},
    "09_store_products": {"store_id": "int4", "product_id": "int8", "sell_price": "int4", "is_available": "bool"},
    "10_store_monthly_views": {"store_id": "int4", "year_month": "bpchar", "view_count": "int4"},
    "11_user_favorites": {"store_id": "int4", "product_id": "int8", "created_at": "timestamptz"},
    "12_product_ratings": {"store_id": "int4", "product_id": "int8", "score": "int2", "updated_at": "timestamptz",
                           "is_edited": "bool", "is_deleted": "bool"},
    "13_ip_rate_limits": {"failed_attempts": "int4", "banned_until": "timestamptz", "last_attempt_at": "timestamptz"},
}
INT_RANGE = {"int2": (-2 ** 15, 2 ** 15 - 1), "int4": (-2 ** 31, 2 ** 31 - 1), "int8": (-2 ** 63, 2 ** 63 - 1)}
ROW_MIN = {  # SPEC section 二: lower limits only (the upper limits were lifted on 2026-12-13); "約 300" -> 250
    "06_stores": 800, "09_store_products": 25000, "11_user_favorites": 30000, "12_product_ratings": 80000,
    "13_ip_rate_limits": 250,
}
MIN_NORMAL_USERS = 8000
SPEC_SETVAL = [  # SPEC section 三.2, verbatim
    "SELECT setval(pg_get_serial_sequence('stores', 'store_id'), COALESCE((SELECT MAX(store_id) FROM stores), 1));",
    "SELECT setval(pg_get_serial_sequence('products', 'product_id'), "
    "COALESCE((SELECT MAX(product_id) FROM products), 1));",
]
SPEC_CATEGORY_INSERT = ("INSERT INTO categories (category_name) VALUES\n"
                        "  ('其他'), ('奶類'), ('果茶'), ('純茶'), ('調飲')\n"
                        "ON CONFLICT (category_name) DO NOTHING;")
COUNT_ROW_RE = re.compile(r"^\|\s*`(?:csv/)?(\d\d_\w+)\.csv`\s*\|\s*(\w+)\s*\|\s*([\d,]+)\s*\|", re.M)
FINGERPRINT_RE = re.compile(r"資料指紋[^`\n]*`([0-9a-f]{16})`")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
INT_RE = re.compile(r"^-?\d+$")
BCRYPT_RE = re.compile(r"^\$2b\$10\$[./A-Za-z0-9]{53}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
CJK_RE = re.compile(r"[一-鿿]")


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[bool, str, str]] = []

    def check(self, sec: str, ok, msg: str, bad=None) -> None:
        if bad:
            msg += f" -- e.g. {list(bad)[:3]}"
        self.rows.append((bool(ok), sec, msg))


def csv_fingerprint(csv_dir: Path) -> str:
    """SHA-256 over the 13 CSVs (name + bytes, in FK order); the hand-off documents record it."""
    h = hashlib.sha256()
    for name in SCHEMA:
        p = csv_dir / f"{name}.csv"
        h.update(name.encode() + b"\0" + (p.read_bytes() if p.exists() else b"") + b"\0")
    return h.hexdigest()[:16]


def parse_ts(v: str) -> datetime | None:
    if not TS_RE.match(v or ""):
        return None
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        return None


def ordered(*vals: str) -> bool:
    """True when every value is a valid timestamp and they are in non-decreasing order."""
    parsed = [parse_ts(v or "") for v in vals]
    return all(x is not None for x in parsed) and all(a <= b for a, b in zip(parsed, parsed[1:]))


def share(n: int, d: int) -> float:
    return n / d if d else 0.0


# ------------------------------------------------------------------------------------------- [format]
def load(rep: Report) -> tuple[dict[str, list[dict]], bool]:
    t: dict[str, list[dict]] = {}
    headers_ok = True
    for name, (cols, _) in SCHEMA.items():
        path = OUT / f"{name}.csv"
        t[name] = []
        if not path.exists():
            rep.check("format", False, f"{name}.csv exists")
            continue
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            rep.check("format", False, f"{name}.csv decodes as UTF-8")
            continue
        reader = csv.DictReader(io.StringIO(text, newline=""))
        rows = list(reader)
        ragged = [i + 2 for i, r in enumerate(rows) if None in r or any(v is None for v in r.values())]
        spaces = [(i + 2, c) for i, r in enumerate(rows) for c in cols if (r.get(c) or "") != (r.get(c) or "").strip()]
        problems = []
        if raw.startswith(b"\xef\xbb\xbf"):
            problems.append("has a BOM")
        if "臺" in text:
            problems.append("contains 臺")
        if reader.fieldnames != cols:
            headers_ok = False
            problems.append(f"header {reader.fieldnames} != {cols}")
        if ragged:
            problems.append(f"ragged rows {ragged[:3]}")
        if spaces:
            problems.append(f"leading/trailing spaces {spaces[:3]}")
        if not rows:
            problems.append("no data rows")
        rep.check("format", not problems, f"{name}.csv: UTF-8 without BOM, no 臺, header == SPEC columns, "
                  f"{len(rows):,} well-formed rows" + (f" -- {'; '.join(problems)}" if problems else ""))
        t[name] = rows
    return t, headers_ok and all((OUT / f"{n}.csv").exists() for n in SCHEMA)


# ----------------------------------------------------------------------------------------------- [db]
def db_constraints(rep: Report, t: dict) -> None:
    path = DOCX / "message.txt"
    if not path.exists():
        rep.check("db", False, "docx/message.txt (live DB NOT NULL / CHECK export) exists")
        return
    for c in json.loads(path.read_text(encoding="utf-8")):
        table, cname, clause = c["table_name"], c["constraint_name"], c["check_clause"]
        fname = TABLE_FILE.get(table)
        if fname is None:
            rep.check("db", False, f"DB table {table} has a CSV in the hand-off package")
            continue
        rows, cols = t[fname], SCHEMA[fname][0]
        m = re.fullmatch(r"(\w+) IS NOT NULL", clause)
        if m:
            col = m.group(1)
            pos = re.fullmatch(r"\d+_\d+_(\d+)_not_null", cname)
            at = int(pos.group(1)) if pos else None
            if col not in cols:
                rep.check("db", False, f"{table}.{col} NOT NULL: column missing from {fname}.csv")
                continue
            bad = [i + 2 for i, r in enumerate(rows) if not r.get(col)]
            placed = at is None or cols.index(col) + 1 == at
            rep.check("db", placed and not bad, f"{table}.{col} NOT NULL ({len(bad)} empty)"
                      + ("" if placed else f"; DB column #{at} but CSV column #{cols.index(col) + 1}"), bad)
            continue
        m = re.fullmatch(r"\(\((\w+)\)::text = ANY \(\(ARRAY\[(.+)\]\)::text\[\]\)\)", clause)
        if m:
            col, allowed = m.group(1), re.findall(r"'([^']*)'::character varying", m.group(2))
            bad = Counter(r[col] for r in rows if r.get(col) and r[col] not in allowed)
            rep.check("db", col in cols and not bad, f"{table}.{col} IN {allowed} [{cname}]", list(bad.items()))
            continue
        m = re.fullmatch(r"\(\((\w+) >= (-?\d+)\) AND \((\w+) <= (-?\d+)\)\)", clause) or \
            re.fullmatch(r"\((\w+) >= (-?\d+)\)", clause)
        if m:
            col, lo = m.group(1), int(m.group(2))
            hi = int(m.group(4)) if m.lastindex == 4 else None
            bad = [r[col] for r in rows if r.get(col) and not (INT_RE.match(r[col]) and lo <= int(r[col])
                                                               and (hi is None or int(r[col]) <= hi))]
            rep.check("db", col in cols and not bad, f"{table}.{col} {clause} [{cname}] ({len(bad)} bad)", bad)
            continue
        m = re.fullmatch(r"\(length\(TRIM\(BOTH FROM (\w+)\)\) >= (\d+)\)", clause)
        if m:
            col, n = m.group(1), int(m.group(2))
            bad = [r[col] for r in rows if r.get(col) and len(r[col].strip()) < n]
            rep.check("db", col in cols and not bad, f"{table}.{col} length(trim) >= {n} [{cname}]", bad)
            continue
        rep.check("db", False, f"{table}: CHECK constraint the validator cannot interpret: {clause}")


def db_foreign_keys(rep: Report, t: dict) -> None:
    path = DOCX / "FK.txt"
    if not path.exists():
        rep.check("db", False, "docx/FK.txt (live DB foreign key export) exists")
        return
    groups = defaultdict(list)
    for r in json.loads(path.read_text(encoding="utf-8")):
        groups[(r["table_name"], r["foreign_table_name"])].append((r["column_name"], r["foreign_column_name"]))
    for (table, ftable), pairs in groups.items():
        if table not in TABLE_FILE or ftable not in TABLE_FILE:
            rep.check("db", False, f"FK {table} -> {ftable}: both tables have a CSV")
            continue
        # the export lists a k-column composite key as its k x k cross product; the real pairs share names
        k, same = math.isqrt(len(pairs)), sorted({p for p in pairs if p[0] == p[1]})
        fks = [same] if k > 1 and k * k == len(pairs) and len(same) == k else [[p] for p in sorted(set(pairs))]
        child, parent = t[TABLE_FILE[table]], t[TABLE_FILE[ftable]]
        for fk in fks:
            ccols, pcols = [c for c, _ in fk], [f for _, f in fk]
            have = {tuple(r.get(c) for c in pcols) for r in parent}
            bad = [key for r in child if all(r.get(c) for c in ccols)
                   and (key := tuple(r[c] for c in ccols)) not in have]
            rep.check("db", not bad, f"FK {table}({', '.join(ccols)}) -> {ftable}({', '.join(pcols)}) "
                      f"({len(child):,} rows, {len(bad)} missing)", bad)


def db_keys_and_types(rep: Report, t: dict) -> None:
    for name, (_, pk) in SCHEMA.items():
        keys = Counter(tuple(r.get(c) for c in pk) for r in t[name])
        dup = [k for k, n in keys.items() if n > 1]
        rep.check("db", not dup, f"{name[3:]} primary key ({', '.join(pk)}) unique ({len(dup)} duplicates)", dup)
    for name, spec in TYPES.items():
        for col, typ in spec.items():
            bad = []
            for i, r in enumerate(t[name]):
                v = r.get(col) or ""
                if not v:
                    continue                      # NULL: covered by the NOT NULL checks
                if typ in INT_RANGE:
                    ok = bool(INT_RE.match(v)) and INT_RANGE[typ][0] <= int(v) <= INT_RANGE[typ][1]
                elif typ == "bool":
                    ok = v in ("true", "false")
                elif typ == "timestamptz":
                    ok = parse_ts(v) is not None
                else:                             # bpchar year_month
                    ok = bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v))
                if not ok:
                    bad.append((i + 2, v))
            label = {"timestamptz": "timestamptz (ISO-8601 with +08:00)", "bool": "bool (true / false)",
                     "bpchar": "bpchar 'YYYY-MM'"}.get(typ, typ)
            rep.check("db", not bad, f"{name[3:]}.{col} is {label}", bad)


def db_live_schema(rep: Report, t: dict) -> None:
    """docx/supabase_schema.sql (pg_dump of the live DB): column order, lengths, NOT NULL, UNIQUE keys, and that the
    CHECK / FK constraints evaluated from docx/message.txt and docx/FK.txt are exactly the live ones."""
    if not SCHEMA_DUMP.exists():
        rep.check("db", False, "docx/supabase_schema.sql (pg_dump of the live database, data removed) exists")
        return
    entries = pgdump.parse(SCHEMA_DUMP.read_text(encoding="utf-8"))
    live = {tb: cols for tb, cols in pgdump.tables(entries).items()}
    rep.check("db", set(live) == set(TABLE_FILE), f"docx/supabase_schema.sql defines the 13 tables (got {len(live)})",
              sorted(set(live) ^ set(TABLE_FILE)))
    live = {tb: cols for tb, cols in live.items() if tb in TABLE_FILE}
    bad = [tb for tb, cols in live.items() if [c["name"] for c in cols] != SCHEMA[TABLE_FILE[tb]][0]]
    rep.check("db", not bad, "SPEC column lists (the CSV headers, see [format]) == column order of the live tables "
              "(docx/supabase_schema.sql)", bad)
    bad, n_len = [], 0
    for tb, cols in live.items():
        for c in cols:
            if c["length"]:
                n_len += 1
                bad += [(tb, c["name"], i + 2, len(r.get(c["name"]) or "")) for i, r in enumerate(t[TABLE_FILE[tb]])
                        if len(r.get(c["name"]) or "") > c["length"]]
    rep.check("db", not bad, f"values fit the live varchar(n) / character(n) lengths ({n_len} columns)", bad)
    bad = [(tb, c["name"]) for tb, cols in live.items() for c in cols
           if c["not_null"] and any(not r.get(c["name"]) for r in t[TABLE_FILE[tb]])]
    n_nn = sum(c["not_null"] for cols in live.values() for c in cols)
    rep.check("db", not bad, f"the {n_nn} NOT NULL columns of the live schema are never empty", bad)
    for tb, name, cols in pgdump.key_constraints(entries, "UNIQUE"):
        keys = Counter(tuple(r.get(c) for c in cols) for r in t.get(TABLE_FILE.get(tb, ""), [])
                       if all(r.get(c) for c in cols))      # UNIQUE lets several rows have NULL in the key
        dup = [k for k, n in keys.items() if n > 1]
        rep.check("db", not dup, f"{tb} UNIQUE ({', '.join(cols)}) [{name}] ({len(dup)} duplicates)", dup)
    msg = DOCX / "message.txt"
    exported = {c["constraint_name"] for c in (json.loads(msg.read_text(encoding="utf-8")) if msg.exists() else [])
                if not c["check_clause"].endswith("IS NOT NULL")}
    live_checks = {n for _, n in pgdump.check_constraints(entries)}
    rep.check("db", exported == live_checks, f"the {len(exported)} CHECK constraints evaluated from docx/message.txt "
              f"== the {len(live_checks)} of the live schema", sorted(exported ^ live_checks))
    fk = DOCX / "FK.txt"
    groups = defaultdict(list)          # rebuilt as in db_foreign_keys: a composite key is exported as k x k pairs
    for r in (json.loads(fk.read_text(encoding="utf-8")) if fk.exists() else []):
        groups[(r["table_name"], r["foreign_table_name"])].append((r["column_name"], r["foreign_column_name"]))
    exported = set()
    for (tb, ref), prs in groups.items():
        k, same = math.isqrt(len(prs)), sorted({p for p in prs if p[0] == p[1]})
        for key in ([same] if k > 1 and k * k == len(prs) and len(same) == k else [[p] for p in set(prs)]):
            exported.add((tb, tuple(sorted(c for c, _ in key)), ref, tuple(sorted(f for _, f in key))))
    live_fk = {(tb, tuple(sorted(cols)), ref, tuple(sorted(rcols))) for tb, _, cols, ref, rcols in pgdump.foreign_keys(entries)}
    rep.check("db", exported == live_fk, f"the {len(exported)} foreign keys checked from docx/FK.txt == the "
              f"{len(live_fk)} of the live schema", sorted(exported ^ live_fk))


# --------------------------------------------------------------------------------------------- [rule]
def rules(rep: Report, t: dict, ix: dict) -> None:
    users, stores, products = ix["users"], ix["stores"], ix["products"]
    bad = Counter(r["operating_status"] for r in t["06_stores"] if r["operating_status"] not in ("OPEN", "CLOSED"))
    rep.check("rule", not bad, "stores.operating_status only 'OPEN' / 'CLOSED' (BREAK never generated)",
              list(bad.items()))
    bad = [r["store_id"] for r in t["06_stores"] if users.get(r["owner_id"], {}).get("role") != "store_owner"]
    rep.check("rule", not bad, "stores.owner_id is a store_owner", bad)
    bad = [(r["store_id"], r["product_id"]) for r in t["09_store_products"]
           if stores.get(r["store_id"], {}).get("brand_name") != products.get(r["product_id"], {}).get("brand_name")]
    rep.check("rule", not bad, "store_products: brand of the store == brand of the product", bad)
    bad = Counter(r["year_month"] for r in t["10_store_monthly_views"] if r["year_month"] != "2026-12")
    rep.check("rule", not bad, "store_monthly_views.year_month == '2026-12'", list(bad.items()))
    got = [r["category_name"] for r in t["04_categories"]]
    rep.check("rule", set(got) == CATEGORIES and len(got) == 5, f"categories == {{純茶, 奶類, 果茶, 調飲, 其他}} (got {got})")
    bad = [r for r in t["08_product_categories"] if r["category_name"] not in CATEGORIES]
    rep.check("rule", not bad, "product_categories.category_name in the 5 fixed values", bad)
    for name, col in (("07_products", "default_price"), ("09_store_products", "sell_price")):
        bad = [r[col] for r in t[name] if not (INT_RE.match(r[col]) and int(r[col]) > 0)]
        rep.check("rule", not bad, f"{name[3:]}.{col} positive integer (large cup)", bad)
    hashes = Counter(r["password_hashed"] for r in t["05_users"])
    bad = [h for h in hashes if not h.startswith("$2b$")]
    broken = []
    for h in hashes:
        try:
            bcrypt.checkpw(b"validate-data", h.encode())
        except ValueError:
            broken.append(h)
    rep.check("rule", not bad and not broken, f"users.password_hashed: all $2b$ and parse as bcrypt "
              f"({len(hashes)} distinct hashes checked)", bad + broken)


# --------------------------------------------------------------------------------------------- [spec]
def spec(rep: Report, t: dict, ix: dict) -> None:
    users, stores, products = ix["users"], ix["stores"], ix["products"]
    for name, lo in ROW_MIN.items():
        n = len(t[name])
        rep.check("spec", n >= lo, f"{name[3:]}: {n:,} rows (SPEC: at least {lo:,}, no upper limit)")
    export_scope(rep, t)

    # users
    U = t["05_users"]
    roles = Counter(r["role"] for r in U)
    rep.check("spec", roles["store_owner"] > 0 and roles["normal_user"] >= MIN_NORMAL_USERS,
              f"users: {len(U):,} rows = {roles['normal_user']:,} normal_user (SPEC: at least {MIN_NORMAL_USERS:,}) + "
              f"{roles['store_owner']:,} store_owner")
    owned = Counter(r["owner_id"] for r in t["06_stores"])
    bad = [r["user_id"] for r in U if r["role"] == "store_owner" and not 1 <= owned[r["user_id"]] <= 3]
    rep.check("spec", not bad, f"every store_owner manages 1-3 stores ({dict(sorted(Counter(owned.values()).items()))})",
              bad)
    demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["accounts"] if DEMO_PATH.exists() else []
    ok_demo, bad = 0, []
    for a in demo:
        u = users.get(a["user_id"])
        if u and u["role"] == a["role"] and bcrypt.checkpw(a["password"].encode(), u["password_hashed"].encode()):
            ok_demo += 1
        else:
            bad.append(a["user_id"])
    rep.check("spec", len(demo) >= 5 and not bad and {a["role"] for a in demo} == {"normal_user", "store_owner"},
              f"{ok_demo} fixed demo accounts (both roles) log in with the passwords in src/config/demo_accounts.json",
              bad)
    demo_ids = {a["user_id"] for a in demo}
    pool = {r["password_hashed"] for r in U if r["user_id"] not in demo_ids}
    bad = [h for h in {r["password_hashed"] for r in U} if not BCRYPT_RE.match(h)]
    rep.check("spec", len(pool) == 50 and not bad,
              f"bcrypt: $2b$10$ hashes; simulated accounts share a pool of {len(pool)} distinct hashes (SPEC: 50)", bad)
    n_mail = sum(1 for r in U if r["bind_email"])
    bad = [r["bind_email"] for r in U if r["bind_email"] and not EMAIL_RE.match(r["bind_email"])]
    rep.check("spec", 0.82 <= share(n_mail, len(U)) <= 0.88 and not bad,
              f"users.bind_email filled for {share(n_mail, len(U)):.1%} (SPEC ~85%) and well-formed", bad)
    n_lock = sum(1 for r in U if r["locked_until"])
    bad = [r["user_id"] for r in U if (INT_RE.match(r["failed_login_attempts"] or "")
                                       and int(r["failed_login_attempts"]) > 0) != bool(r["locked_until"])
           or (r["locked_until"] and not ordered(r["created_at"], r["locked_until"]))]
    rep.check("spec", 0.01 <= share(n_lock, len(U)) <= 0.03 and not bad,
              f"{share(n_lock, len(U)):.1%} of users have failed_login_attempts > 0 with locked_until after "
              f"created_at (SPEC ~2%)", bad)

    # stores
    S = t["06_stores"]
    n_open = sum(r["operating_status"] == "OPEN" for r in S)
    rep.check("spec", 0.92 <= share(n_open, len(S)) <= 0.95, f"stores OPEN {share(n_open, len(S)):.1%} (SPEC 92-95%)")
    bad = [r["store_id"] for r in S if not ordered(r["created_at"], r["updated_at"])]
    rep.check("spec", not bad, "stores.updated_at >= created_at", bad)
    bad = [r["store_id"] for r in S if not ordered(users.get(r["owner_id"], {}).get("created_at"), r["created_at"])]
    rep.check("spec", not bad, "every store was created after its owner's account", bad)

    # products / categories
    bad = [r["product_id"] for r in t["07_products"]
           if not (INT_RE.match(r["default_price"]) and 20 <= int(r["default_price"]) <= 180)]
    rep.check("spec", not bad, "products.default_price within 20-180 (large cup)", bad)
    per = Counter(r["product_id"] for r in t["08_product_categories"])
    bad = [p for p in products if not 1 <= per.get(p, 0) <= 2]
    rep.check("spec", not bad, "every product has 1-2 categories", bad)

    # store_products
    SP = t["09_store_products"]
    brand_n = Counter(r["brand_name"] for r in t["07_products"])
    listed = Counter(r["store_id"] for r in SP)
    bad = [(sid, f"{listed[sid] / brand_n[s['brand_name']]:.0%}" if brand_n[s["brand_name"]] else "no drinks")
           for sid, s in stores.items()
           if not brand_n[s["brand_name"]] or not 0.85 <= listed[sid] / brand_n[s["brand_name"]] <= 1.0]
    rep.check("spec", not bad, "every store lists 85-100% of its brand's products (no store with an empty menu)", bad)
    diffs = [(int(r["sell_price"]) - int(products[r["product_id"]]["default_price"]), stores[r["store_id"]]["city_name"])
             for r in SP if r["store_id"] in stores and r["product_id"] in products
             and INT_RE.match(r["sell_price"]) and INT_RE.match(products[r["product_id"]]["default_price"])]
    n_eq = sum(1 for d, _ in diffs if d == 0)
    rep.check("spec", share(n_eq, len(SP)) >= 0.5,
              f"sell_price = default_price for {share(n_eq, len(SP)):.1%} (SPEC: most rows; regional prices elsewhere)")
    north = [d for d, c in diffs if c in NORTH_PLUS]
    south = [d for d, c in diffs if c in CENTRAL_SOUTH]
    rep.check("spec", north and south and statistics.mean(north) > 0 > statistics.mean(south),
              f"regional prices: Taipei / New Taipei mean {statistics.mean(north or [0]):+.2f}, central / south "
              f"mean {statistics.mean(south or [0]):+.2f} vs default_price")
    closed = {sid for sid, s in stores.items() if s["operating_status"] == "CLOSED"}
    bad = [(r["store_id"], r["product_id"]) for r in SP if r["store_id"] in closed and r["is_available"] == "true"]
    open_rows = [r for r in SP if r["store_id"] not in closed]
    avail = share(sum(r["is_available"] == "true" for r in open_rows), len(open_rows))
    rep.check("spec", not bad and 0.90 <= avail <= 0.96,
              f"is_available: {avail:.1%} true at OPEN stores (SPEC ~93%), false at every CLOSED store", bad)

    # store_monthly_views
    V = t["10_store_monthly_views"]
    vids = Counter(r["store_id"] for r in V)
    bad = sorted(set(stores) ^ set(vids)) + [k for k, n in vids.items() if n > 1]
    rep.check("spec", not bad, "store_monthly_views has exactly one row per store", bad)
    vc = {r["store_id"]: int(r["view_count"]) for r in V if INT_RE.match(r["view_count"])}
    med = statistics.median(vc.values()) if vc else 0
    med_closed = statistics.median([vc[s] for s in closed if s in vc] or [0])
    med_tp = statistics.median([vc[s] for s, r in stores.items() if r["city_name"] == "台北市" and s in vc] or [0])
    rep.check("spec", vc and max(vc.values()) >= 10 * med and med_closed < med < med_tp,
              f"view_count long tail: median {med:g}, max {max(vc.values() or [0])}, CLOSED median {med_closed:g}, "
              f"台北市 median {med_tp:g}")

    # favourites and ratings share the timing / ownership rules
    for name, tcol in (("11_user_favorites", "created_at"), ("12_product_ratings", "updated_at")):
        R = t[name]
        bad = [r["user_id"] for r in R if users.get(r["user_id"], {}).get("role") != "normal_user"]
        rep.check("spec", not bad, f"{name[3:]}: every user is a normal_user", bad)
        bad = []
        for r in R:
            s, u = stores.get(r["store_id"], {}), users.get(r["user_id"], {})
            if (not ordered(u.get("created_at"), r[tcol]) or not ordered(s.get("created_at"), r[tcol])
                    or (s.get("operating_status") == "CLOSED" and not ordered(r[tcol], s.get("updated_at")))):
                bad.append((r["user_id"], r["store_id"], r["product_id"], r[tcol]))
        rep.check("spec", not bad, f"{name[3:]}.{tcol} after the user and the store were created, and before a "
                  f"CLOSED store closed", bad)
    F = t["11_user_favorites"]
    fav_p = sorted(Counter(r["product_id"] for r in F).values(), reverse=True)
    top = share(sum(fav_p[: max(1, len(products) // 10)]), len(F))
    rep.check("spec", top >= 0.25, f"favourites long tail: top 10% of products hold {top:.1%} of favourites")

    R = t["12_product_ratings"]
    sc = Counter(int(r["score"]) for r in R if INT_RE.match(r["score"]))
    n = len(R)
    mean = share(sum(k * v for k, v in sc.items()), n)
    hi8, lo4 = share(sum(v for k, v in sc.items() if k >= 8), n), share(sum(v for k, v in sc.items() if k <= 4), n)
    rep.check("spec", 6.5 <= mean <= 8.5 and hi8 >= 0.45 and 0 < lo4 <= 0.15,
              f"score skewed (not uniform 1-10): mean {mean:.2f}, 8-10 {hi8:.1%}, 1-4 {lo4:.1%}; "
              f"histogram {dict(sorted(sc.items()))}")
    com = [r["comment"] for r in R if r["comment"]]
    bad = [c for c in com if "\n" in c or "\r" in c or len(c) > 200 or not CJK_RE.search(c)]
    rep.check("spec", 0.40 <= share(len(com), n) <= 0.50 and not bad,
              f"comment filled for {share(len(com), n):.1%} (SPEC 40-50%), Traditional Chinese one-liners "
              f"({len(set(com)):,} distinct)", bad)
    ed, de = share(sum(r["is_edited"] == "true" for r in R), n), share(sum(r["is_deleted"] == "true" for r in R), n)
    rep.check("spec", 0.10 <= ed <= 0.15, f"is_edited true for {ed:.1%} (SPEC 10-15%)")
    rep.check("spec", 0.02 <= de <= 0.05, f"is_deleted true for {de:.1%} (SPEC 2-5%)")
    times = [parse_ts(r["updated_at"]) for r in R]
    bad = [r["updated_at"] for r, x in zip(R, times) if x is None or x.year != 2026]
    times = [x for x in times if x is not None]
    rep.check("spec", not bad, "product_ratings.updated_at all in 2026", bad)
    mins = [x.hour * 60 + x.minute for x in times]
    peak = share(sum(1 for m in mins if 690 <= m < 810 or 870 <= m < 1020), n)
    rep.check("spec", peak >= 0.60, f"{peak:.1%} of ratings at 11:30-13:30 or 14:30-17:00")
    per_store = sorted(Counter(r["store_id"] for r in R).values(), reverse=True)
    top = share(sum(per_store[: max(1, len(stores) // 10)]), n)
    rep.check("spec", top >= 0.30, f"ratings long tail: top 10% of stores hold {top:.1%} of ratings")

    # ip_rate_limits
    bad, kinds = [], Counter()
    for r in t["13_ip_rate_limits"]:
        try:
            v4 = isinstance(ipaddress.ip_address(r["ip_address"]), ipaddress.IPv4Address)
        except ValueError:
            v4 = False
        f = int(r["failed_attempts"]) if INT_RE.match(r["failed_attempts"] or "") else -1
        if r["banned_until"]:
            kinds["banned"] += 1
            ok = f >= 5 and ordered(r["last_attempt_at"], r["banned_until"]) and r["banned_until"] != r["last_attempt_at"]
        else:
            kinds["not banned"] += 1
            ok = 1 <= f <= 4
        if not (v4 and ok):
            bad.append(r["ip_address"])
    rep.check("spec", not bad and len(kinds) == 2,
              f"ip_rate_limits: IPv4; not banned = 1-4 failures and NULL banned_until, banned = >= 5 failures and "
              f"banned_until after the last attempt ({dict(kinds)})", bad)


def export_scope(rep: Report, t: dict) -> None:
    """SPEC 二.1: the package holds every real store and drink of the brands that have both, and nothing else
    (no store-only brand such as 茶湯會, no drink-only brand such as 大苑子). Compared with data/processed/."""
    n_st = Counter(r["brand_name"] for r in t["06_stores"])
    n_dr = Counter(r["brand_name"] for r in t["07_products"])
    bad = [(b, f"{n_st[b]} stores", f"{n_dr[b]} drinks") for b in (r["brand_name"] for r in t["03_brands"])
           if not (n_st[b] and n_dr[b])]
    rep.check("spec", not bad, f"brands: all {len(t['03_brands'])} have both stores and drinks "
              f"(store-only / drink-only brands are not exported)", bad)
    try:
        src = {n: list(csv.DictReader(io.StringIO((PROCESSED / f"{n}.csv").read_text(encoding="utf-8"))))
               for n in ("brands", "stores", "products")}
    except OSError as exc:
        rep.check("spec", False, f"export scope: cannot read data/processed/ ({exc})")
        return
    s_st = Counter(r["brand_name"] for r in src["stores"])
    s_dr = Counter(r["brand_name"] for r in src["products"])
    keep = {r["brand_name"] for r in src["brands"] if s_st[r["brand_name"]] and s_dr[r["brand_name"]]}
    want = Counter((r["brand_name"], r["city_name"], r["district_name"], r["store_name"])
                   for r in src["stores"] if r["brand_name"] in keep)
    got = Counter((r["brand_name"], r["city_name"], r["district_name"], r["store_name"]) for r in t["06_stores"])
    rep.check("spec", want == got and {r["brand_name"] for r in t["03_brands"]} == keep,
              f"stores: all {sum(want.values()):,} real stores of the {len(keep)} brands with stores and drinks are "
              f"exported, nothing else ({len(src['stores']):,} in data/processed/)",
              list((want - got).elements())[:2] + list((got - want).elements())[:2])
    want = Counter((r["brand_name"], r["product_name"], r["default_price"]) for r in src["products"]
                   if r["brand_name"] in keep)
    got = Counter((r["brand_name"], r["product_name"], r["default_price"]) for r in t["07_products"])
    ids = sorted(int(r["product_id"]) for r in t["07_products"] if INT_RE.match(r["product_id"]))
    rep.check("spec", want == got and ids == list(range(1, len(ids) + 1)),
              f"products: all {sum(want.values()):,} real drinks of those brands are exported with their prices, "
              f"product_id 1..{len(ids)} ({len(src['products']):,} in data/processed/)",
              list((want - got).elements())[:2] + list((got - want).elements())[:2])


def handoff(rep: Report, t: dict) -> None:
    """SPEC 三 2-4 as the user changed it on 2026-12-14: the three SQL files that build a new Supabase database
    (step 1 and 3 pasted into the SQL Editor, step 2 = Table Editor CSV import or import_csv.psql),
    README_FOR_TEAMMATE.md and DATA_REPORT.md exist and agree with the CSVs and docx/supabase_schema.sql."""
    base = OUT.parent
    counts = {name: len(t[name]) for name in SCHEMA}
    fp = csv_fingerprint(OUT)
    paths = {"schema": base / "sql" / "import_supabase.sql", "csv": base / "sql" / "import_csv.psql",
             "finish": base / "sql" / "finish_import.sql", "readme": base / "README_FOR_TEAMMATE.md",
             "report": base / "DATA_REPORT.md"}
    docs = {}
    for key, path in paths.items():
        raw = path.read_bytes() if path.exists() else b""
        try:
            docs[key] = raw.decode("utf-8")
        except UnicodeDecodeError:
            docs[key] = ""
        m = FINGERPRINT_RE.search(docs[key])
        rep.check("handoff", docs[key] and not raw.startswith(b"\xef\xbb\xbf") and m and m.group(1) == fp,
                  f"{path.relative_to(base.parent).as_posix()} exists (UTF-8, no BOM) and was built from the current "
                  f"CSVs (fingerprint {m.group(1) if m else 'missing'} vs {fp}; rerun python src/build_handoff.py)")
    entries = pgdump.parse(SCHEMA_DUMP.read_text(encoding="utf-8")) if SCHEMA_DUMP.exists() else []
    norm = lambda x: " ".join(x.split())                                   # noqa: E731
    no_bodies = lambda x: re.sub(r"\$(\w*)\$.*?\$\1\$", "", x, flags=re.S)  # noqa: E731  (function bodies)
    for key in ("schema", "finish"):
        sql, k = docs[key], docs[key].find("SET client_encoding = 'UTF8';")
        rep.check("handoff", sql and k > -1 and sql[:k].isascii() and not re.search(r"(?m)^\s*\\", sql),
                  f"{paths[key].name}: pastes into the Supabase SQL Editor as is (no psql \\ commands) and sets "
                  f"client_encoding before any non-ASCII byte (psql on a zh-TW Windows console starts in BIG5)")
    flat = norm(docs["schema"])
    objects = [(f"{e['type']} {e['name']}", sql) for e in entries if (sql := pgdump.rewrite(e))]
    missing = [label for label, sql in objects if norm(sql) not in flat]
    if pgdump.needs_pg_trgm(entries) and "CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;" not in flat:
        missing.append("EXTENSION pg_trgm")
    rep.check("handoff", entries and not missing,
              f"import_supabase.sql: all {len(objects)} schema objects of docx/supabase_schema.sql (tables, identity, "
              f"keys, indexes, foreign keys, RLS, grants, functions) plus the pg_trgm extension", missing)
    m = re.search(r"INSERT INTO categories \(category_name\) VALUES(.*?)ON CONFLICT \(category_name\) DO NOTHING;",
                  docs["schema"], re.S)
    vals = re.findall(r"\('([^']*)'\)", m.group(1)) if m else []
    other = re.findall(r"(?im)^\s*(?:INSERT\s+INTO|COPY)\s+(?!categories\b)(\S+)", no_bodies(docs["schema"]))
    rep.check("handoff", set(vals) == CATEGORIES and len(vals) == 5 and not other,
              "import_supabase.sql: the 5 categories via INSERT ... ON CONFLICT (category_name) DO NOTHING, no other "
              "rows (the data comes from the CSVs)", other)
    csv_sql = docs["csv"]
    enc = csv_sql.find("\\encoding UTF8")
    copies = re.findall(r"^\\copy (\w+) \(([^)]*)\) FROM '([^']+)' WITH \(([^)]*)\)\s*$", csv_sql, re.M)
    want = [(n[3:], SCHEMA[n][0], f"csv/{n}.csv") for n in SCHEMA if n != "04_categories"]
    got = [(tb, [c.strip() for c in cols.split(",")], path) for tb, cols, path, _ in copies]
    bad = [g for g, w in zip(got, want) if g != w] + [w for w in want[len(got):]]
    bad += [o for *_, o in copies if not (re.search(r"FORMAT csv", o, re.I) and re.search(r"HEADER", o, re.I)
                                          and "NULL ''" in o)]
    bad += [path for *_, path, _ in copies if not (base / path).exists()]
    rep.check("handoff", enc > -1 and csv_sql[:enc].isascii() and not bad and len(got) == len(want),
              f"import_csv.psql: \\encoding UTF8 first, \\copy of the {len(want)} CSVs other than categories in FK "
              f"order, column lists == CSV headers, FORMAT csv + HEADER + NULL '', paths relative to output/", bad)
    fin = docs["finish"]
    steps = [f"ALTER TABLE public.{tb} ALTER COLUMN {col} SET GENERATED ALWAYS;"
             for tb, col, gen, _ in pgdump.identity_columns(entries) if gen == "ALWAYS"] + SPEC_SETVAL
    pos, verify = [fin.find(x) for x in steps], fin.find("WITH checks(")
    rep.check("handoff", entries and min(pos) > -1 and max(pos) < verify,
              "finish_import.sql: identity columns back to GENERATED ALWAYS (as in the live DB), the SPEC sequence "
              "resets, then the result check", [x for x, q in zip(steps, pos) if q < 0])
    exp = {tb: int(n) for _, tb, n, tb2 in
           re.findall(r"SELECT '(\d\d) (\w+) 筆數', '(\d+)', \(SELECT count\(\*\) FROM public\.(\w+)\)", fin)
           if tb == tb2}
    want_n = {n[3:]: c for n, c in counts.items()}
    rep.check("handoff", exp == want_n, "finish_import.sql: the result check expects the CSV row counts",
              [(k, exp.get(k), v) for k, v in want_n.items() if exp.get(k) != v])
    demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["accounts"] if DEMO_PATH.exists() else []
    lines = docs["readme"].splitlines()
    bad = [a["user_id"] for a in demo if not any(f"`{a['user_id']}`" in x and f"`{a['password']}`" in x and a["role"] in x
                                                 for x in lines)]
    flat = norm(docs["readme"])
    need = ["sql/import_supabase.sql", "sql/import_csv.psql", "sql/finish_import.sql", "SQL Editor",
            "Import data from CSV", "04_categories.csv", "psql"]
    rep.check("handoff", demo and not bad and all(norm(x) in flat for x in SPEC_SETVAL) and all(x in flat for x in need),
              f"README_FOR_TEAMMATE.md: the 3 steps (SQL Editor, Table Editor or psql CSV import, SQL Editor), skip "
              f"04_categories.csv, the sequence reset SQL, all {len(demo)} demo logins with role and plain-text "
              f"password", bad + [x for x in need if x not in flat])
    for key, label in (("readme", "README_FOR_TEAMMATE.md"), ("report", "DATA_REPORT.md")):
        got_n = {name: int(n.replace(",", "")) for name, _, n in COUNT_ROW_RE.findall(docs[key])}
        rep.check("handoff", got_n == counts, f"{label}: the row counts it lists for the 13 files == the CSVs",
                  [(k, got_n.get(k), v) for k, v in counts.items() if got_n.get(k) != v])
    heads = ["每張表的實際筆數", "真實資料來源", "清洗規則", "模擬", "資料驗證"]
    missing = [h for h in heads if not re.search(rf"^##[^\n]*{h}", docs["report"], re.M)]
    rep.check("handoff", not missing, "DATA_REPORT.md: sections for row counts, real sources, cleaning rules, "
              "simulation parameters and validation (SPEC 三.4)", missing)


def stage2(rep: Report) -> dict:
    t, headers_ok = load(rep)
    ix = {"users": {r["user_id"]: r for r in t["05_users"]}, "stores": {r["store_id"]: r for r in t["06_stores"]},
          "products": {r["product_id"]: r for r in t["07_products"]}}
    db_constraints(rep, t)
    db_foreign_keys(rep, t)
    db_keys_and_types(rep, t)
    db_live_schema(rep, t)
    if not headers_ok or not all(t[n] for n in SCHEMA):
        rep.check("rule", False, "[rule] and [spec] checks skipped: every CSV must exist with the SPEC header first")
        return t
    rules(rep, t, ix)
    spec(rep, t, ix)
    return t


def main() -> int:
    global OUT
    custom = "--csv-dir" in sys.argv
    if custom:
        OUT = Path(sys.argv[sys.argv.index("--csv-dir") + 1]).resolve()
    print("=== Stage 1: data/processed/ (real data)")
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("check_processed.py"))],
                       cwd=Path(__file__).parent, capture_output=True, text=True, encoding="utf-8")
    print(r.stdout.rstrip())
    stage1_ok = r.returncode == 0

    print(f"\n=== Stage 2: {OUT} (13-table hand-off package)")
    if not any((OUT / f"{n}.csv").exists() for n in SCHEMA):
        print("NOT GENERATED YET: output/csv/ has none of the 13 files -- run python src/simulate_data.py first;"
              " the hand-off package is not complete.")
        print(f"\nStage 1: {'100% PASS' if stage1_ok else 'FAIL'}; Stage 2: not generated")
        return 1
    rep = Report()
    try:
        t = stage2(rep)
        if not custom:
            handoff(rep, t)
    except Exception as exc:  # a crash must never look like a pass
        rep.check("format", False, f"validator crashed on malformed data: {type(exc).__name__}: {exc}")
    for ok, sec, msg in rep.rows:
        print(f"{'PASS' if ok else 'FAIL'} [{sec}] {msg}")
    n_fail = sum(not ok for ok, _, _ in rep.rows)
    by_sec = Counter(sec for _, sec, _ in rep.rows)
    fails = Counter(sec for ok, sec, _ in rep.rows if not ok)
    print("\n" + "  ".join(f"[{s}] {by_sec[s] - fails[s]}/{by_sec[s]}" for s in ("format", "db", "rule", "spec", "handoff")
                            if by_sec[s]))
    print(f"Stage 1: {'100% PASS' if stage1_ok else 'FAIL'}; Stage 2: {len(rep.rows) - n_fail}/{len(rep.rows)} "
          f"checks passed{' -- 100% PASS' if n_fail == 0 else ''}")
    return 0 if stage1_ok and n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
