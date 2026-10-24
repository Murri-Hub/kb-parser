"""Small text helpers shared by the document model, the readers and the index.

Nothing here knows about files or formats: these are pure functions on
strings, which makes them easy to test in isolation.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Optional

# Characters that are invisible and carry no meaning for search or counting.
_INVISIBLE_CHARS = dict.fromkeys(map(ord, "​⁠﻿­"), None)

# Control characters other than newline (tab, vertical tab and form feed are
# turned into spaces *before* this pattern is applied).
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f]")
_INLINE_SPACES = re.compile(r"[^\S\n]+")
_WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")

_MONTHS = {
    # Italian
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
    "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10,
    "novembre": 11, "dicembre": 12,
    "gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6,
    "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11, "dic": 12,
    # English
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
    "december": 12,
    "jan": 1, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "dec": 12,
}

_ISO_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DAY_FIRST_DATE = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})(?!\d)")
_TEXT_DATE = re.compile(r"(?<!\d)(\d{1,2})\s+([^\W\d_]+)\.?,?\s+(\d{4})(?!\d)")


def normalize_text(text: str) -> str:
    """Return ``text`` in a canonical, search-friendly form.

    The normalization is idempotent and conservative: it never changes the
    meaning of the text, only its invisible or irregular parts.

    * Unicode is composed to NFC (``e`` + combining accent becomes ``é``).
    * Every kind of line break becomes ``\\n``.
    * Zero-width characters, soft hyphens and BOMs are removed.
    * Control characters are removed; tabs and exotic spaces become one space.
    * Runs of spaces collapse and three or more blank lines become one.
    """
    text = unicodedata.normalize("NFC", text)
    for line_break in ("\r\n", "\r", " ", " ", "\x85"):
        text = text.replace(line_break, "\n")
    text = text.translate(_INVISIBLE_CHARS)
    text = text.replace("\t", " ").replace("\x0b", " ").replace("\x0c", " ")
    text = _CONTROL_CHARS.sub("", text)
    text = _INLINE_SPACES.sub(" ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def fold_text(text: str) -> str:
    """Lower-case ``text`` and strip accents, for accent-insensitive search."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.casefold().replace("’", "'")


def count_words(text: str) -> int:
    """Count words; ``dell'azienda`` and ``e-mail`` each count as one word."""
    return len(_WORD.findall(text))


def make_excerpt(text: str, max_chars: int = 200) -> str:
    """Return a short single-line preview of ``text``, cut on a word boundary."""
    flat = " ".join(text.split())
    if len(flat) <= max_chars:
        return flat
    cut = flat[:max_chars]
    last_space = cut.rfind(" ")
    if last_space > max_chars // 2:
        cut = cut[:last_space]
    return cut.rstrip(" ,;:.-") + "..."


def make_snippet(text: str, position: int, width: int = 80) -> str:
    """Return about ``width`` characters of ``text`` around ``position``."""
    start = max(0, position - width // 2)
    end = min(len(text), position + width // 2)
    snippet = " ".join(text[start:end].split())
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return f"{prefix}{snippet}{suffix}"


def _valid_iso(year: int, month: int, day: int) -> Optional[str]:
    """Return an ISO date string, or ``None`` if the date is not plausible."""
    if not 1900 <= year <= 2100:
        return None
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def parse_date(text: str) -> Optional[str]:
    """Find the first valid date in ``text`` and return it as ``YYYY-MM-DD``.

    Recognized shapes: ``2024-03-12``, ``12/03/2024`` (day first, also with
    ``-`` or ``.``) and ``12 marzo 2024`` / ``12 March 2024``.  Impossible
    dates such as ``31/02/2024`` are ignored.  Returns ``None`` if nothing
    valid is found.
    """
    candidates = []
    for match in _ISO_DATE.finditer(text):
        year, month, day = (int(g) for g in match.groups())
        candidates.append((match.start(), _valid_iso(year, month, day)))
    for match in _DAY_FIRST_DATE.finditer(text):
        day, month, year = (int(g) for g in match.groups())
        candidates.append((match.start(), _valid_iso(year, month, day)))
    for match in _TEXT_DATE.finditer(text):
        day_text, month_name, year_text = match.groups()
        month = _MONTHS.get(fold_text(month_name))
        if month is not None:
            candidates.append(
                (match.start(), _valid_iso(int(year_text), month, int(day_text)))
            )
    valid = [(pos, iso) for pos, iso in candidates if iso]
    if not valid:
        return None
    return min(valid)[1]
