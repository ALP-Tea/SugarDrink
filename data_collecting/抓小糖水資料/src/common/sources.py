"""Source policy applied when building data/processed/ from the scraped files.

A brand's scraped data is left out (by default) when one of its source hosts
  * has a robots.txt group that names an Anthropic AI agent (ClaudeBot, anthropic-ai, Claude-Web,
    Claude-User, Claude-SearchBot) with a full "Disallow: /". Our crawler's own user agent passes the
    "*" group of those files, but the crawl is operated by an AI assistant, so the operator's
    explicit wish to keep Anthropic agents out is honoured. Set "include_ai_restricted": true in
    src/config/source_policy.json to use the (already cached) data anyway.
  * is listed under "manual_exclude" in the same file.
"""
from __future__ import annotations

import json
from functools import lru_cache
from urllib.parse import urlparse

from .paths import RAW_DIR, SRC_DIR

AI_AGENT_TOKENS = ("claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")
POLICY_FILE = SRC_DIR / "config" / "source_policy.json"


@lru_cache(maxsize=1)
def policy() -> dict:
    if POLICY_FILE.exists():
        return json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    return {"include_ai_restricted": False, "manual_exclude": {}}


@lru_cache(maxsize=None)
def ai_blocked_agents(host: str) -> tuple[str, ...]:
    """Anthropic agent tokens that the cached robots.txt of `host` fully disallows."""
    found: set[str] = set()
    for f in sorted((RAW_DIR / "_robots" / host).glob("robots.txt__*.txt")):
        agents: list[str] = []
        in_rules = False
        for raw in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            key, val = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:  # a new group starts
                    agents, in_rules = [], False
                agents.append(val.lower())
            elif key in ("disallow", "allow", "crawl-delay", "content-signal"):
                in_rules = True
                if key == "disallow" and val == "/":
                    found.update(a for a in agents if a in AI_AGENT_TOKENS)
    return tuple(sorted(found))


def brand_hosts(summary: dict) -> set[str]:
    urls = [summary.get("homepage", "")] + summary.get("menu_sources", []) + summary.get("store_sources", [])
    return {urlparse(u).netloc for u in urls if u}


def exclusion_reason(summary: dict) -> str:
    """Why this brand's scraped data is not used ('' = used)."""
    pol = policy()
    manual = pol.get("manual_exclude", {})
    if summary.get("brand_name") in manual:
        return manual[summary["brand_name"]]
    if pol.get("include_ai_restricted"):
        return ""
    for host in sorted(brand_hosts(summary)):
        agents = ai_blocked_agents(host)
        if agents:
            return (f"{host} 的 robots.txt 明確禁止 Anthropic AI 代理（{', '.join(agents)}）；本專案爬蟲雖符合 "
                    f"User-agent: * 規則，但由 AI 助理操作，預設不採用（可在 src/config/source_policy.json 開啟）")
    return ""
