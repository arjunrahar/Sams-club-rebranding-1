"""Central path configuration for the crosswalk report.

Every input/output path is anchored to the repo root (via this file's location),
NOT the current working directory — so ``python -m crosswalk`` works no matter
where you run it from. Override any location with an environment variable if you
keep data or outputs elsewhere.

    CROSSWALK_DATA_DIR      where the 3 input snapshots live (default: ./data)
    CROSSWALK_REPORTS_DIR   where generated HTML is written (default: ./reports)
"""

from __future__ import annotations

import os
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent  # .../crosswalk
REPO_ROOT = PKG_DIR.parent  # repo root

DATA_DIR = Path(os.environ.get("CROSSWALK_DATA_DIR", REPO_ROOT / "data"))
REPORTS_DIR = Path(os.environ.get("CROSSWALK_REPORTS_DIR", REPO_ROOT / "reports"))

# Input snapshots (committed under data/).
CHECKPOINT = DATA_DIR / "checkpoint.jsonl"  # site-wide sweep results
CP_VISITS_CSV = DATA_DIR / "cp_visits.csv"  # CP Visits traffic per page
FIXLIST_CSV = DATA_DIR / "fix_list_export.csv"  # curated, prioritised fix-list

# Optional: drop the proprietary SamsSans .otf files here to get pixel-perfect
# on-brand type. Absent -> the report degrades gracefully to a system font stack.
FONTS_DIR = REPO_ROOT / "fonts"
