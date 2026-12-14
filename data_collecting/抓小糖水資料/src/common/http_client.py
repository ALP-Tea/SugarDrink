"""Polite, cache-first HTTP client shared by every crawler in this project.

Crawler etiquette enforced here (CLAUDE.md / docx/SPEC.md):
* cache-first: every response body *and* its status is stored under
  ``data/raw/<namespace>/<host>/`` before anything is parsed, and a cached
  request is never sent again unless ``refresh=True`` -- re-running a scraper
  never re-hits a website;
* a random 1.5-2.0 s pause between two real network requests (or longer when
  robots.txt asks for a Crawl-delay);
* a descriptive User-Agent, and robots.txt honoured with RFC 9309 semantics;
* images / media / fonts are never requested (facts only: names, prices,
  addresses).
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlsplit

import requests

try:  # use the OS certificate store: several small TW sites ship incomplete TLS chains
    import truststore

    truststore.inject_into_ssl()
except Exception:  # pragma: no cover - optional dependency
    pass

from .paths import LOG_DIR, RAW_DIR

BOT_TOKEN = "XiaoTangShuiCourseBot"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 "
    f"{BOT_TOKEN}/1.0 (university database-course static crawler; 1 request per 1.5-2s)"
)
MIN_DELAY, MAX_DELAY = 1.5, 2.0
TIMEOUT = 25
TZ_TAIPEI = timezone(timedelta(hours=8))

_MEDIA_RE = re.compile(
    r"\.(jpe?g|png|gif|webp|svg|ico|bmp|avif|heic|mp4|webm|mov|mp3|wav|woff2?|ttf|otf|eot)(\?|#|$)", re.I
)
_META_CHARSET_RE = re.compile(rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9_-]+)", re.I)
_CT_CHARSET_RE = re.compile(r"charset=([\w-]+)", re.I)

log = logging.getLogger("crawler")
if not log.handlers:
    log.setLevel(logging.INFO)
    _fh = logging.FileHandler(LOG_DIR / "crawl.log", encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_fh)
    _sh = logging.StreamHandler()
    _sh.setFormatter(logging.Formatter("[crawl] %(message)s"))
    log.addHandler(_sh)


def decode_body(body: bytes, content_type: str = "") -> str:
    """Decode HTML/XML/JSON bytes: HTTP charset -> <meta charset> -> UTF-8 -> CP950 (Big5)."""
    if not body:
        return ""
    if body.startswith(b"\xef\xbb\xbf"):
        return body[3:].decode("utf-8", errors="replace")
    candidates: list[str] = []
    m = _CT_CHARSET_RE.search(content_type or "")
    if m:
        candidates.append(m.group(1))
    m = _META_CHARSET_RE.search(body[:4096])
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))
    candidates += ["utf-8", "cp950"]
    for enc in candidates:
        enc = enc.lower()
        if enc in {"big5", "big-5", "x-x-big5", "big5-hkscs"}:
            enc = "cp950"
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


def _slug(text: str, maxlen: int = 60) -> str:
    s = re.sub(r"[^0-9A-Za-z一-鿿._-]+", "_", text).strip("_.")
    return (s[:maxlen] or "index").rstrip(".")


def _ext_for(content_type: str, url: str) -> str:
    ct = (content_type or "").lower()
    for key, ext in (("json", "json"), ("xml", "xml"), ("csv", "csv"), ("html", "html"),
                     ("javascript", "js"), ("pdf", "pdf"), ("text/plain", "txt")):
        if key in ct:
            return ext
    tail = urlsplit(url).path.rsplit(".", 1)
    if len(tail) == 2 and tail[1].lower() in {"json", "xml", "csv", "txt", "html", "htm"}:
        return tail[1].lower()
    return "bin"


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int  # HTTP status; 0 = network error; -1 = refused locally (robots / media)
    content_type: str
    body: bytes
    from_cache: bool
    path: Path | None
    error: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300 and bool(self.body)

    @property
    def text(self) -> str:
        return decode_body(self.body, self.content_type)


class PoliteFetcher:
    """Sequential, throttled, cache-first fetcher. One instance per scraper run."""

    _last_request_end = 0.0  # shared by all instances in this process

    def __init__(self, namespace: str = "misc", respect_robots: bool = True,
                 fallback_namespaces: tuple[str, ...] = ("probe",)):
        self.namespace = namespace
        self.respect_robots = respect_robots
        # pages already cached by an earlier stage (e.g. the probe) are reused, never re-requested
        self.fallback_namespaces = tuple(ns for ns in fallback_namespaces if ns != namespace)
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                      "application/json;q=0.8,*/*;q=0.5",
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.5",
        })
        self._robots: dict[str, robotparser.RobotFileParser] = {}
        self._crawl_delay: dict[str, float] = {}
        self.stats: Counter = Counter()

    # ------------------------------------------------------------------ cache
    @staticmethod
    def _stem(namespace: str, method: str, url: str, params, data) -> Path:
        parts = urlsplit(url)
        host = parts.netloc.lower().replace(":", "_") or "nohost"
        key = json.dumps(
            [method.upper(), url, sorted((params or {}).items()),
             sorted(data.items()) if isinstance(data, dict) else data],
            ensure_ascii=False, default=str,
        )
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
        name = _slug(parts.path.strip("/") + ("_" + parts.query if parts.query else ""))
        return RAW_DIR / namespace / host / f"{name}__{digest}"

    @staticmethod
    def _load_cached(stem: Path, url: str):
        meta_path = Path(str(stem) + ".meta.json")
        if not meta_path.exists():
            return None
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        body_path = stem.parent / meta["body_file"] if meta.get("body_file") else None
        body = body_path.read_bytes() if body_path and body_path.exists() else b""
        return FetchResult(url, meta.get("final_url", url), meta.get("status", 0),
                           meta.get("content_type", ""), body, True, body_path, meta.get("error", ""))

    # ----------------------------------------------------------------- robots
    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        rp = self._robots.get(base)
        if rp is None:
            res = self.fetch(base + "/robots.txt", namespace="_robots", check_robots=False)
            rp = robotparser.RobotFileParser()
            body = res.text if res.ok else ""
            looks_html = "<html" in body[:600].lower()
            if res.ok and not looks_html:
                rp.parse(body.splitlines())
                delay = rp.crawl_delay(BOT_TOKEN)
                if delay:
                    self._crawl_delay[base] = float(delay)
            elif 500 <= res.status < 600:
                rp.parse(["User-agent: *", "Disallow: /"])  # RFC 9309: server error => full disallow
            else:
                rp.parse([])
                rp.allow_all = True  # RFC 9309: 4xx / unreachable robots.txt => no restriction
            self._robots[base] = rp
        return rp.can_fetch(BOT_TOKEN, url)

    # ------------------------------------------------------------------ fetch
    def _throttle(self, url: str) -> None:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        wait = max(random.uniform(MIN_DELAY, MAX_DELAY), self._crawl_delay.get(base, 0.0))
        gap = time.monotonic() - PoliteFetcher._last_request_end
        if gap < wait:
            time.sleep(wait - gap)

    def fetch(self, url: str, *, params: dict | None = None, data=None, method: str = "GET",
              namespace: str | None = None, refresh: bool = False, retry_errors: bool = False,
              headers: dict | None = None, check_robots: bool = True) -> FetchResult:
        ns = namespace or self.namespace
        if _MEDIA_RE.search(urlsplit(url).path):
            self.stats["refused_media"] += 1
            return FetchResult(url, url, -1, "", b"", False, None, "media file refused by policy")

        stem = self._stem(ns, method, url, params, data)
        if not refresh:
            for cand_ns in (ns, *self.fallback_namespaces):
                cand_stem = stem if cand_ns == ns else self._stem(cand_ns, method, url, params, data)
                cached = self._load_cached(cand_stem, url)
                if cached is not None and not (retry_errors and cached.status <= 0):
                    self.stats["cache_hit"] += 1
                    return cached

        if check_robots and self.respect_robots and not self.allowed(url):
            self.stats["robots_disallowed"] += 1
            log.warning("ROBOTS-DISALLOWED %s", url)
            return FetchResult(url, url, -1, "", b"", False, None, "disallowed by robots.txt")

        self._throttle(url)
        status, ctype, body, final_url, error = 0, "", b"", url, ""
        t0 = time.monotonic()
        for attempt in (1, 2):
            try:
                resp = self.session.request(method, url, params=params, data=data, headers=headers,
                                            timeout=TIMEOUT, allow_redirects=True)
                status, ctype, body, final_url = (resp.status_code, resp.headers.get("Content-Type", ""),
                                                  resp.content, resp.url)
                error = ""
                break
            except requests.RequestException as exc:  # DNS / TLS / timeout
                error = f"{type(exc).__name__}: {str(exc)[:300]}"
                if attempt == 1 and not isinstance(exc, requests.exceptions.ConnectionError):
                    time.sleep(3.0)
                    continue
                break
        PoliteFetcher._last_request_end = time.monotonic()
        elapsed = PoliteFetcher._last_request_end - t0

        stem.parent.mkdir(parents=True, exist_ok=True)
        body_file = ""
        if body:
            body_file = f"{stem.name}.{_ext_for(ctype, final_url)}"
            (stem.parent / body_file).write_bytes(body)
        meta = {
            "url": url, "final_url": final_url, "method": method.upper(), "params": params,
            "data": data if isinstance(data, (dict, str, type(None))) else str(data),
            "status": status, "content_type": ctype, "bytes": len(body), "body_file": body_file,
            "error": error, "elapsed_s": round(elapsed, 2),
            "fetched_at": datetime.now(TZ_TAIPEI).isoformat(timespec="seconds"),
            "user_agent": USER_AGENT,
        }
        Path(str(stem) + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                                  encoding="utf-8")
        self.stats["network"] += 1
        self.stats[f"status_{status}"] += 1
        with (LOG_DIR / "crawl_requests.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({k: meta[k] for k in ("fetched_at", "method", "url", "status", "bytes",
                                                      "elapsed_s", "error")}, ensure_ascii=False) + "\n")
        log.info("%s %s -> %s (%d B, %.1fs)%s", method.upper(), url, status, len(body), elapsed,
                 f" ERR {error}" if error else "")
        path = stem.parent / body_file if body_file else None
        return FetchResult(url, final_url, status, ctype, body, False, path, error)
