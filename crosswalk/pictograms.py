"""Detect OLD Sam's Club pictograms/illustrations that need rebrand replacement.

Pictograms are the small vector/raster illustrations that decorate body content —
store/club spots, membership perks, benefit tiles, empty-state art. Unlike page
*chrome* (header logo, nav), they are authored artwork served straight off the
image CDN, so a page can be fully rebranded up top while still shipping a legacy
pictogram below the fold.

The rebrand swapped the legacy palette:

    OLD:  Sam's blue  #0060AC / #0062AD   +  legacy spark yellow #FFC220
    NEW:  Club Blue   #0A6CFE / #0053E2

so an OLD pictogram *literally still wears the old paint*. That makes detection
deterministic — no ML, no perceptual guessing:

  * **SVG**  → parse the actual ``fill`` / ``stroke`` / ``stop-color`` values.
  * **raster** (PNG/JPG) → sample dominant opaque colours via PIL.

Both feed one shared verdict function that scores the legacy-vs-new palette and
also flags the legacy *outlined split-diamond* spark motif (``fill="none"`` +
stroke) that the solid new spark replaced.

The brand colour *anchors* (legacy vs current blue families + legacy spark) and
the tiny colour-match helpers live here rather than in a separate ``palette``
module: this file is the *only* thing in the repo that classifies pixels, so
colocating the palette keeps the logic honest (one place to tune tolerances,
one place to add a colour) and cuts an import hop.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from io import BytesIO

from PIL import Image

# ── brand-colour anchors ─────────────────────────────────────────────────────
# Legacy blues seen on pre-rebrand Sam's Club assets. Explicit list; broad
# "any blue" matching gets noisy fast.
LEGACY_BLUE_TARGETS: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("legacy_content_blue", (0, 96, 172)),  # #0060AC — old recipe/content tiles
    ("legacy_sams_blue", (0, 96, 160)),  # #0060A0 — old Sam's assets
    ("legacy_deep_blue", (0, 84, 165)),  # #0054A5 — deep content blue
    ("legacy_link_blue", (0, 0, 238)),  # default/legacy unstyled links
)
# The current Club-Blue family.
CURRENT_BLUE_TARGETS: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("club_blue", (10, 108, 254)),  # #0A6CFE
    ("walmart_blue", (0, 83, 226)),  # #0053E2
    ("site_dark_primary", (9, 94, 226)),  # current footer/header token
)
# Legacy spark yellow (#FFC220) — still hangs around on legacy pictograms.
OLD_SPARK: tuple[int, int, int] = (255, 194, 32)


# ── colour-match helpers (tiny, deterministic, no numpy) ─────────────────────
def _near(rgb: tuple[int, int, int], target: tuple[int, int, int], tol: int) -> bool:
    return all(abs(a - b) <= tol for a, b in zip(rgb, target, strict=True))


def _closest_target(
    rgb: tuple[int, int, int],
    targets: tuple[tuple[str, tuple[int, int, int]], ...],
    tol: int,
) -> str:
    """Return the closest target name within ``tol`` per channel, else ``""``."""
    best: tuple[float, str] | None = None
    for name, target in targets:
        if _near(rgb, target, tol):
            dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(rgb, target, strict=True)))
            if best is None or dist < best[0]:
                best = (dist, name)
    return best[1] if best else ""


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % rgb


# Match tolerances. SVG hex is near-exact (small drift only). Raster needs a
# touch more slack for JPEG compression + anti-aliasing haloes.
SVG_TOL = 24
RASTER_TOL = 26

# A raster palette family must cover at least this fraction of the *opaque*
# pixels to count as "present" (filters incidental anti-alias speckle).
RASTER_MIN_FRACTION = 0.02

# Flat brand pictograms use a tiny palette; photos (product/lifestyle tiles that
# also live under /dfw/) sprawl across many. At/below this many *distinct* coarse
# colours an asset is a flat illustration; above it, a photograph. Calibrated on
# real Sam's assets: genuine pictograms 80-105 distinct, photos 250-900+.
FLAT_MAX_DISTINCT = 160

# Product/assortment image trees (photographs) — never brand pictograms. A blue
# product package (Bath Tissue, Ranch) trips a raw legacy-blue check, so the
# site sweep excludes these outright and keeps only the DAM illustration tree.
_PRODUCT_URL_MARKERS = ("/asr/", "scene7.samsclub.com", "/is/image/samsclub/")
_ILLUSTRATION_URL_MARKER = "/dfw/"  # Widen DAM editorial/illustration tree

# System-state illustrations live in the same /dfw/ DAM tree but are UI states,
# not brand *benefit* pictograms: an empty /browse/ category renders the
# "no-search-results" SVG, which would otherwise flag ~every empty category page.
# Filename keywords only (all contain non-hex letters, so they can't collide with
# the hex DAM UUIDs in the path).
_SYSTEM_ILLUSTRATION_MARKERS = (
    "no-search-results",
    "no-results",
    "noresults",
    "empty-state",
    "emptystate",
    "not-found",
    "page-not-found",
    "error-state",
    "error-page",
)


def is_illustration_url(url: str) -> bool:
    """True if the URL is a brand illustration/pictogram (not a product photo).

    Pictograms live under the DAM ``/dfw/`` tree (both the samsclub 5a870ffe and
    walmart 63fd9f59 studios); product shots live under ``/asr/`` or scene7.
    System-state graphics (empty-search / error illustrations) are excluded —
    they're UI states, not brand pictograms.
    """
    u = url.lower()
    if any(m in u for m in _PRODUCT_URL_MARKERS):
        return False
    if any(m in u for m in _SYSTEM_ILLUSTRATION_MARKERS):
        return False
    return _ILLUSTRATION_URL_MARKER in u


def canonical_url(url: str) -> str:
    """Normalise a page URL so www/non-www + case + query/# collapse to one key.

    ``https://samsclub.com/cp/Pickup/1?x=2#y`` -> ``https://www.samsclub.com/cp/pickup/1``
    """
    u = url.split("#")[0].split("?")[0].strip()
    u = re.sub(r"^https?://", "", u).rstrip("/")
    host, _, path = u.partition("/")
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return f"https://www.{host}/{path.lower()}" if path else f"https://www.{host}"


# Colour tokens we treat as background/neutral when sampling raster pixels.
_NEUTRAL_TOL = 18

# Known-stale pictogram asset IDs. Substring-matched (case-insensitive) against
# an image URL so the LIVE scanner can flag a known offender the instant it sees
# it on any page — without re-fetching/re-analysing. This is a fast-path allowlist,
# NOT the source of truth: when an asset can actually be fetched, the palette
# verdict wins. Keep this list to PALETTE-CONFIRMED old assets only.
KNOWN_OLD_PICTOGRAM_HINTS: tuple[str, ...] = (
    "985e5a9e-02b7-448f-8a28-374c52754ce5",  # sams-store-img.svg — confirmed old (blue+spark)
)

# Confirmed FALSE POSITIVES — owner-reviewed, 2026-07-28. These DAM assets are
# photographic category/hero/product tiles (printer supplies, pet food, cleaning,
# bottled water, sports drinks, Sealy mattress + sports-fan pages, cough-cold-flu,
# a blue college sweatshirt, a patriotic paper plate) that happen to sample as
# legacy-blue and slipped past the flat/product-marker filters. They are NOT
# brand pictograms, so they are removed from the sweep reports. Substring-matched
# (case-insensitive) against the asset id/URL, exactly like the allowlist above.
# Auditable single source of truth: add/remove an id here and re-run the rollup —
# the reports self-heal (no re-scan needed) because rollup() filters defensively.
FALSE_POSITIVE_ASSET_IDS: frozenset[str] = frozenset(
    {
        "e91f0ab2-fc5a-4396-9a2c-a4858cfde5d7",
        "bea047c8-121e-4c68-bfd5-66555f679014",
        "059a37ed-f64a-4f1c-8ac8-6ba564d03b3a",
        "c4fb55cc-d7d1-466a-b2be-81f550b49015",
        "a3c9959e-7d77-48d1-8b83-a063adbf9dd5",
        "ae1366c4-2762-4a15-973b-ad3214b05b90",
        "bc4ccbcc-c71e-4f38-a790-5a7276f327cb",
        "be307d94-787a-4bed-aefc-ea7cdf6c0bd9",
        "f18a2b8f-d6e3-45c2-b9be-3a4d4357fdf2",
        "faee399e-1121-482c-bb98-9aea56cda857",
        "8d304b57-f18c-444c-9d29-27dce2740b93",
        "a904bb99-15ab-49bd-88ea-097912b9dae9",
        "53f242c0-82dc-4484-ae51-078a58c3798b",  # blue Kentucky sweatshirt (Back-to-College promo)
        "5620f673-8f88-4343-8f1c-760272b85c63",  # patriotic July-4th paper plate
    }
)

# Regex for a colour value in an SVG attribute OR inline/style-block CSS:
#   fill="#0062AD"   stroke:#fff   stop-color: #0060ac
_SVG_COLOR_RE = re.compile(
    r"(?:fill|stroke|stop-color|flood-color|lighting-color|(?<![-\w])color)"
    r"\s*[:=]\s*[\"']?\s*(#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?)",
)


def _hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    """Parse ``#rgb`` or ``#rrggbb`` to an (r, g, b) tuple."""
    h = value.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return None


def extract_svg_colors(svg_text: str) -> list[tuple[tuple[int, int, int], int]]:
    """Return [(rgb, occurrences)] for every colour used in fill/stroke/stops."""
    counts: Counter[tuple[int, int, int]] = Counter()
    for match in _SVG_COLOR_RE.findall(svg_text):
        rgb = _hex_to_rgb(match)
        if rgb is not None:
            counts[rgb] += 1
    return counts.most_common()


def detect_outlined_diamond(svg_text: str) -> bool:
    """Heuristic: does the SVG draw an OUTLINED (stroked, unfilled) mark?

    The legacy split-diamond spark is drawn as strokes with no fill; the new
    spark is a solid filled shape. A root ``<svg fill="none">`` alone is normal,
    so we require an actual stroke on a shape element.
    """
    lowered = svg_text.lower()
    if "stroke" not in lowered:
        return False
    # A stroked path/polygon/line that is not filled = outlined mark.
    shape_stroke = re.search(
        r"<(?:path|polygon|polyline|line|rect|circle)\b[^>]*\bstroke\s*[:=]",
        lowered,
    )
    return bool(shape_stroke)


def _verdict(
    *,
    has_old_blue: bool,
    has_new_blue: bool,
    has_spark: bool,
    old_detail: str = "",
) -> dict:
    """Turn palette-presence booleans into a verdict. Shared by SVG + raster."""
    reasons: list[str] = []
    if has_old_blue and has_new_blue:
        verdict = "MIXED — review"
        confidence = "medium"
        reasons.append("Uses BOTH legacy blue and Club Blue — likely a partial update")
    elif has_old_blue:
        verdict = "OLD pictogram"
        confidence = "high" if has_spark else "medium"
        reasons.append(f"Uses legacy blue palette{old_detail} and no Club Blue")
        if has_spark:
            reasons.append("Also uses legacy spark yellow #FFC220")
    elif has_new_blue and has_spark:
        verdict = "MIXED — review"
        confidence = "medium"
        reasons.append("Uses Club Blue but still carries legacy spark yellow #FFC220")
    elif has_new_blue:
        verdict = "looks new"
        confidence = "medium"
        reasons.append("Uses Club Blue palette, no legacy blue")
    elif has_spark:
        verdict = "OLD suspect"
        confidence = "low"
        reasons.append("Uses legacy spark yellow #FFC220 but no clear Club Blue")
    else:
        verdict = "UNKNOWN — no brand palette"
        confidence = "none"
        reasons.append("No legacy or Club Blue palette colours detected; classify manually")
    return {
        "verdict": verdict,
        "confidence": confidence,
        "reasons": reasons,
        "is_old": verdict in ("OLD pictogram", "OLD suspect"),
        "has_old_blue": has_old_blue,
        "has_new_blue": has_new_blue,
        "has_spark": has_spark,
    }


def classify_svg(svg_text: str) -> dict:
    """Classify an SVG pictogram by its declared colours + mark shape."""
    colors = extract_svg_colors(svg_text)
    old_names: Counter[str] = Counter()
    has_old = has_new = has_spark = False
    for rgb, weight in colors:
        if _closest_target(rgb, LEGACY_BLUE_TARGETS, SVG_TOL):
            has_old = True
            old_names[_closest_target(rgb, LEGACY_BLUE_TARGETS, SVG_TOL)] += weight
        if _closest_target(rgb, CURRENT_BLUE_TARGETS, SVG_TOL):
            has_new = True
        if _near(rgb, OLD_SPARK, SVG_TOL):
            has_spark = True

    detail = ""
    if old_names:
        detail = " (" + ", ".join(n for n, _ in old_names.most_common(3)) + ")"
    result = _verdict(
        has_old_blue=has_old, has_new_blue=has_new, has_spark=has_spark, old_detail=detail
    )
    result["kind"] = "svg"
    result["colors_found"] = [{"hex": _hex(rgb), "count": n} for rgb, n in colors[:16]]
    if detect_outlined_diamond(svg_text):
        result["outlined_mark"] = True
        result["reasons"].append(
            "Contains an outlined/stroked mark (possible legacy split-diamond spark)"
        )
        if result["verdict"] == "UNKNOWN — no brand palette":
            result["verdict"] = "OLD suspect"
            result["confidence"] = "low"
            result["is_old"] = True
    return result


def _is_neutral(r: int, g: int, b: int) -> bool:
    """True for near-white/near-black/grey pixels (background, not brand paint)."""
    if abs(r - g) <= _NEUTRAL_TOL and abs(g - b) <= _NEUTRAL_TOL and abs(r - b) <= _NEUTRAL_TOL:
        return True
    return False


def classify_raster(data: bytes) -> dict:
    """Classify a PNG/JPG pictogram by sampling its dominant opaque colours."""
    img = Image.open(BytesIO(data)).convert("RGBA")
    img.thumbnail((160, 160))
    if hasattr(img, "get_flattened_data"):
        pixels = list(img.get_flattened_data())
    else:
        pixels = list(img.getdata())

    opaque = 0
    old_blue = new_blue = spark = 0
    old_names: Counter[str] = Counter()
    buckets: Counter[tuple[int, int, int]] = Counter()  # coarse palette for flatness
    for r, g, b, a in pixels:
        if a < 40:
            continue
        opaque += 1
        buckets[(r >> 4, g >> 4, b >> 4)] += 1  # quantise to 16 levels/channel
        if _is_neutral(r, g, b):
            continue
        rgb = (r, g, b)
        legacy = _closest_target(rgb, LEGACY_BLUE_TARGETS, RASTER_TOL)
        if legacy:
            old_blue += 1
            old_names[legacy] += 1
        if _closest_target(rgb, CURRENT_BLUE_TARGETS, RASTER_TOL):
            new_blue += 1
        if _near(rgb, OLD_SPARK, RASTER_TOL):
            spark += 1

    floor = max(1, int(opaque * RASTER_MIN_FRACTION))
    detail = ""
    if old_names:
        detail = " (" + ", ".join(n for n, _ in old_names.most_common(3)) + ")"
    result = _verdict(
        has_old_blue=old_blue >= floor,
        has_new_blue=new_blue >= floor,
        has_spark=spark >= floor,
        old_detail=detail,
    )
    result["kind"] = "raster"
    result["opaque_pixels"] = opaque
    # Flatness: distinct coarse colours. Flat pictograms use a handful; photos
    # (which also live under /dfw/) sprawl across hundreds. Clean separation.
    distinct = len(buckets)
    result["distinct_colors"] = distinct
    result["is_flat"] = distinct <= FLAT_MAX_DISTINCT
    result["old_blue_pct"] = round(100.0 * old_blue / opaque, 2) if opaque else 0.0
    result["new_blue_pct"] = round(100.0 * new_blue / opaque, 2) if opaque else 0.0
    result["spark_pct"] = round(100.0 * spark / opaque, 2) if opaque else 0.0
    return result


def is_svg(name_or_url: str, data: bytes | None = None) -> bool:
    if name_or_url.lower().split("?")[0].endswith(".svg"):
        return True
    if data is not None:
        head = data[:256].lstrip().lower()
        return head.startswith(b"<?xml") or head.startswith(b"<svg")
    return False


def classify_asset(name_or_url: str, data: bytes) -> dict:
    """Classify any pictogram asset (dispatch by type). Adds asset-id hint."""
    if is_svg(name_or_url, data):
        try:
            result = classify_svg(data.decode("utf-8", errors="ignore"))
        except Exception as exc:  # noqa: BLE001
            result = {
                "verdict": "ERROR",
                "confidence": "none",
                "reasons": [str(exc)],
                "is_old": False,
                "kind": "svg",
            }
    else:
        try:
            result = classify_raster(data)
        except Exception as exc:  # noqa: BLE001
            result = {
                "verdict": "ERROR",
                "confidence": "none",
                "reasons": [str(exc)],
                "is_old": False,
                "kind": "raster",
            }
    if matches_known_old(name_or_url):
        result["known_old_asset"] = True
        # Palette wins when it is confident. The registry only rescues cases the
        # palette cannot judge (no brand colours, or a decode error).
        verdict = result.get("verdict", "")
        if verdict.startswith(("UNKNOWN", "ERROR")):
            result["reasons"].append("Matches a known-old pictogram asset ID")
            result["is_old"] = True
            result["verdict"] = "OLD (known asset id)"
        elif not result.get("is_old"):
            # Registry says old but palette looks new -> genuine conflict; surface it.
            result["reasons"].append(
                "Flagged old in registry but palette looks new; verify manually"
            )
    return result


def matches_known_old(url: str) -> bool:
    low = url.lower()
    return any(hint in low for hint in KNOWN_OLD_PICTOGRAM_HINTS)


def is_false_positive_asset(url_or_id: str) -> bool:
    """True if the asset is an owner-confirmed false positive to drop from reports.

    Matches either the raw asset id or any CDN URL that contains it (case-
    insensitive), so callers can pass whichever they have on hand.
    """
    low = (url_or_id or "").lower()
    return any(fp in low for fp in FALSE_POSITIVE_ASSET_IDS)


def asset_id(url: str) -> str:
    """Best-effort stable asset identifier from a CDN URL.

    Prefer a full UUID anywhere in the URL (the k2 filename UUID, or the path
    UUID on walmartimages URLs); fall back to the filename stem.
    """
    path = url.split("?")[0]
    m = re.search(
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
        path,
    )
    return m.group(1) if m else path.rsplit("/", 1)[-1]
