"""CP-page traffic helpers for the pictogram fix-list crosswalk.

Only what the crosswalk actually consumes: a ``{page_id -> {cp_visits_90d: N}}``
loader, a URL \u2192 page-id extractor, coarse traffic tiers for prioritisation, an
int coercer, and a human-friendly int formatter. Everything else the historical
audit tooling used (per-channel columns, findings attachment, summaries) was
dead weight in this repo and has been removed.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from .paths import CP_VISITS_CSV

# Historical alias \u2014 kept so callers can say ``from .traffic import DEFAULT_CP_VISITS_CSV``.
DEFAULT_CP_VISITS_CSV = CP_VISITS_CSV

_PAGE_ID_RE = re.compile(r"/(\d+)(?:[/?#]|$)")


def _to_int(value: object) -> int:
    """Coerce anything vaguely numeric to ``int`` (blank / junk \u2192 ``0``)."""
    try:
        return int(float(str(value or "0").replace(",", "")))
    except ValueError:
        return 0


def page_id_from_url(url: str) -> str:
    """Extract Sam's Club content/page id from a report URL (empty if none)."""
    match = _PAGE_ID_RE.search(url or "")
    return match.group(1) if match else ""


def load_cp_visits(path: str | Path | None) -> dict[str, dict[str, int]]:
    """Return ``{page_id: {"cp_visits_90d": int}}`` from the CATP CSV export.

    The full CATP dashboard has ~a dozen per-channel columns; the crosswalk only
    reads ``cp_visits_90d``, so we project just that. Missing/blank file \u2192 ``{}``.
    """
    if not path:
        return {}
    csv_path = Path(path)
    if not csv_path.exists():
        return {}
    out: dict[str, dict[str, int]] = {}
    with csv_path.open(newline="", encoding="utf-8-sig") as fp:
        for row in csv.DictReader(fp):
            page_id = str(row.get("page_id") or "").strip()
            if page_id:
                out[page_id] = {"cp_visits_90d": _to_int(row.get("cp_visits_90d"))}
    return out


def format_int(value: object) -> str:
    """Human-friendly integer formatting for report tables (``1,234``)."""
    return f"{_to_int(value):,}"


# Traffic tier thresholds \u2014 kept in sync with :func:`sweep_merge.suggested_priority`
# so the "Tier" column and the "Priority" column tell the same story.
_TIERS: tuple[tuple[int, str], ...] = (
    (100_000, "Very high"),
    (25_000, "High"),
    (5_000, "Medium"),
    (1, "Low"),
)


def traffic_tier(visits_90d: object) -> str:
    """Coarse impact tier for quick sorting/filtering by colleagues."""
    visits = _to_int(visits_90d)
    for threshold, label in _TIERS:
        if visits >= threshold:
            return label
    return "No recent visits"
