"""Text normalisation helpers (Traditional-Chinese menu / address text)."""
from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = re.compile(r"[​-‏ - ⁠﻿]")
_WS = re.compile(r"\s+")


def tai(s: str) -> str:
    """Project rule: always write 台, never 臺 (city / district / address)."""
    return s.replace("臺", "台") if s else s


def halfwidth(s: str) -> str:
    """Full-width ASCII (０-９, Ａ-Ｚ, （）, ＄) -> half-width; other CJK left untouched."""
    if not s:
        return s
    out = []
    for ch in s:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def clean_text(s: str | None) -> str:
    """Strip zero-width chars, NBSP and collapse whitespace."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFC", str(s)).replace("\xa0", " ")
    s = _ZERO_WIDTH.sub("", s)
    return _WS.sub(" ", s).strip()


def clean_address(s: str | None) -> str:
    """Address canonical form: half-width digits, 臺->台, no spaces, no leading zip code."""
    s = tai(halfwidth(clean_text(s)))
    s = s.replace("巿", "市")  # U+5DFF is a frequent typo for 市 (U+5E02) on store pages
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"^\(?\d{3,6}\)?", "", s)  # leading 3/5/6-digit postal code
    if s.startswith("台灣省"):
        s = s[3:]
    elif s.startswith("台灣") and len(s) > 5 and s[4] in "市縣":  # 台灣台中市... but not 台灣大道...
        s = s[2:]
    return s
