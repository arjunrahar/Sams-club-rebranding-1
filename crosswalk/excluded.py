"""Content pages explicitly excluded from the legacy-branding fix-list.

These `/cp/` pages are being turned off or are otherwise out of scope, so there
is no branding action to take on them. They are dropped from the fix-list count
and findings, with a transparency note in the report so nobody wonders why a
known page "disappeared."

Keeping the scope decision in one tracked module (instead of buried in a report
generator) makes it auditable and trivial to update when a page comes back into
scope: add/remove a line here and re-run `make brand-fixlist`.
"""

from __future__ import annotations

# Out-of-scope pages — owner request, 2026-07-12. One canonical URL per line.
EXCLUDED_URLS: tuple[str, ...] = (
    "https://www.samsclub.com/cp/easy/30001773",
    "https://www.samsclub.com/cp/lebanon-grand-opening/30010100",
    "https://www.samsclub.com/cp/remodel/30003200",
    "https://www.samsclub.com/cp/shop-your-way-offer-3/18370329",
    "https://www.samsclub.com/cp/baby-gift-sets/4700141",
    "https://www.samsclub.com/cp/birthday-celebrations/9800105",
    "https://www.samsclub.com/cp/new-year/30010600",
    "https://www.samsclub.com/cp/spring-refresh/5160101",
    "https://www.samsclub.com/cp/weddings/8183",
    "https://www.samsclub.com/cp/outdoor-living/1852",
    "https://www.samsclub.com/cp/apple/3450101",
    "https://www.samsclub.com/cp/books/15740371",
    "https://www.samsclub.com/cp/fragrances/1696",
    "https://www.samsclub.com/cp/generators/1611",
    "https://www.samsclub.com/cp/office-supplies/1706",
    "https://www.samsclub.com/cp/office-supplies/1711",
    "https://www.samsclub.com/cp/video-games/1196",
    "https://www.samsclub.com/cp/wedding-engagement-rings/6030119",
    "https://www.samsclub.com/cp/neuhardt-vermeil-jewelry-collection/15590121",
    "https://www.samsclub.com/cp/whats-for-dinner/15340292",
    "https://www.samsclub.com/cp/vitamins-supplements/1620",
    "https://www.samsclub.com/cp/frozen-foods/1514",
    "https://www.samsclub.com/cp/jim-beam-bourbon-honey-recipe/4950113",
    "https://www.samsclub.com/cp/mezcal-punch-recipe/8098",
    "https://www.samsclub.com/cp/pendletons-hail-mary-recipe/16260118",
    "https://www.samsclub.com/cp/very-berry-lemonade-recipe/1410113",
    "https://www.samsclub.com/cp/sams-club-rx-prescription-delivery/10270126",
    "https://www.samsclub.com/cp/healthy-vision-month/2116",
    "https://www.samsclub.com/cp/tbc-ignite/16230301",
)


def _normalize(url: str) -> str:
    """Canonicalize a URL for comparison: lowercase, no query/fragment/trailing slash."""
    u = (url or "").strip().lower()
    u = u.split("?", 1)[0].split("#", 1)[0]
    return u.rstrip("/")


_EXCLUDED_NORMALIZED: frozenset[str] = frozenset(_normalize(u) for u in EXCLUDED_URLS)


def is_excluded(url: str) -> bool:
    """True if `url` is an out-of-scope page that should not count as a fix."""
    return _normalize(url) in _EXCLUDED_NORMALIZED


def scope_note(excluded_flagged: int | None = None) -> str:
    """Plain-text transparency note about owner-excluded (out-of-scope) pages.

    Pass the number of excluded pages that were still flagged this scan to append
    a precise tail; pass nothing (e.g. from the compact report, which reads the
    already-filtered CSV) for just the core sentence.
    """
    total = len(EXCLUDED_URLS)
    core = (
        f"{total} /cp/ pages are excluded from this fix-list at the owner's request "
        "(being turned off or otherwise out of scope, so there is no branding action)."
    )
    if excluded_flagged is None:
        return core
    if excluded_flagged:
        return core + (
            f" {excluded_flagged} of them still showed legacy branding in this scan "
            "and have been removed from the count above."
        )
    return core + " None of them were flagged in this scan."
