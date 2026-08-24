"""Merge the site-wide pictogram sweep with the curated brand fix-list.

The sweep finds *every* page carrying an OLD pictogram (broad, site-wide). The
curated fix-list (``fix_list_export.csv``) is the hand-reviewed, traffic-ranked,
prioritised set eng is already working. This crosswalk answers the obvious
question: of the pages the sweep flagged, which are **already tracked** (show
their priority + CP Visits), and which are **net-new** pictogram offenders to
add — ranked by traffic, with a suggested priority so they're actionable?

Run after both the sweep and ``fixlist.py`` exist:

    python -m crosswalk        # or: python -m crosswalk.sweep_merge
"""

from __future__ import annotations

import csv
import webbrowser
from pathlib import Path

from . import brand
from .brand import esc as _esc
from .crosswalk_export import (
    build_export_payload,
    export_button_html,
    export_scripts_html,
)
from .excluded import EXCLUDED_URLS, is_excluded
from .new_library import BRAND_PORTAL_URL as _BRAND
from .paths import FIXLIST_CSV, REPORTS_DIR
from .pictograms import canonical_url
from .sweep_report import (
    asset_table_html,
    load_records,
    pages_with_pictograms,
    rollup,
    scan_breakdown,
    stat_cards_html,
)
from .traffic import (
    DEFAULT_CP_VISITS_CSV,
    _to_int,
    format_int,
    load_cp_visits,
    page_id_from_url,
    traffic_tier,
)

OUT = REPORTS_DIR / "crosswalk.html"


def load_curated(path: Path = FIXLIST_CSV) -> dict[str, dict]:
    """Return ``{canonical_url: row}`` from the curated fix-list CSV (best-effort)."""
    out: dict[str, dict] = {}
    p = Path(path)
    if not p.exists():
        return out
    with p.open(newline="", encoding="utf-8-sig") as fp:
        for row in csv.DictReader(fp):
            url = canonical_url(row.get("url", ""))
            if url:
                out[url] = row
    return out


def suggested_priority(visits: int, occurrences: int) -> str:
    """Actionable priority for a net-new page, mirroring the fix-list's traffic tiers.

    Traffic leads; a heavy pictogram load (many old assets on one page) bumps
    priority when CP Visits data isn't available for that page.
    """
    if visits >= 100_000:
        return "P0"
    if visits >= 25_000 or occurrences >= 12:
        return "P1"
    if visits > 0 or occurrences >= 5:
        return "P2"
    return "P3"


def app_priority(occurrences: int) -> str:
    """Priority for a member/app page that CATP structurally can't measure.

    Pages like ``/account`` and ``/buy-it-again`` are seen by nearly every
    logged-in member, so a traffic-blind "0 visits" must never bury them. Floor
    at P1 for member visibility; bump to P0 only for a heavy pictogram load.
    """
    return "P0" if occurrences >= 12 else "P1"


_PRIORITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _net_new_sort_key(r: dict) -> tuple:
    """Order net-new rows by priority, then traffic — keeping untracked app pages
    grouped with their P1 peers, but *after* same-tier pages with proven traffic
    (we can't claim an unmeasured page outranks one with real visits) and never
    sunk to the bottom of the whole list on a blind 0."""
    return (
        _PRIORITY_RANK.get(r["priority"], 9),
        bool(r.get("untracked")),
        -r["visits"],
        -r["occurrences"],
        r["url"],
    )


def crosswalk(
    sweep_pages: dict[str, dict], curated: dict[str, dict], visits: dict[str, dict]
) -> dict:
    """Split sweep pictogram-pages into tracked / excluded / net-new, with traffic.

    Pure/testable. ``sweep_pages`` is :func:`pages_with_pictograms` output. Pages
    the owner deliberately excluded (:func:`is_excluded`) are surfaced in their
    own bucket — never promoted as "net-new to add" — so a known no-action page
    (e.g. one being turned off) can't sneak back onto the work queue.

    Pages with **no CATP page_id** (member/app surfaces like ``/account`` or
    ``/buy-it-again``) stay in ``net_new`` but carry an ``untracked`` flag: CATP
    tracks only ``/cp/`` content pages, so their CP Visits render *n/a*
    (unmeasured), not *0*. They're floored at P1 (member visibility) and sorted
    by priority so a traffic-blind 0 can't bury them below a tiny /cp/ page.
    """
    tracked, net_new, excluded = [], [], []
    for url, pg in sweep_pages.items():
        base = {"url": url, "asset_count": pg["asset_count"], "occurrences": pg["occurrences"]}
        cur = curated.get(url)
        if cur:
            v = _to_int(cur.get("cp_visits_90d"))
            tracked.append(
                {
                    **base,
                    "priority": cur.get("priority", "") or "?",
                    "family": cur.get("likely_template_family", ""),
                    "visits": v,
                    "tier": traffic_tier(v),
                }
            )
            continue
        page_id = page_id_from_url(url)
        if not page_id:
            # No CATP page_id — a member/app surface CATP can't see. Not "zero
            # traffic", it's untracked: render n/a, floor at member-visibility.
            net_new.append(
                {
                    **base,
                    "priority": app_priority(pg["occurrences"]),
                    "family": "",
                    "visits": 0,
                    "tier": "App page — not in CATP",
                    "untracked": True,
                }
            )
            continue
        v = _to_int((visits.get(page_id) or {}).get("cp_visits_90d"))
        if is_excluded(url):
            # Outside eng's fix-list (owner marked out-of-scope), but the sweep
            # still finds live legacy art. Give a suggested priority so it can be
            # escalated to the owning cross-functional partner to fix. Kept OUT of
            # net_new on purpose — different owner/backlog, never auto-"add this".
            excluded.append(
                {
                    **base,
                    "priority": suggested_priority(v, pg["occurrences"]),
                    "family": "",
                    "visits": v,
                    "tier": traffic_tier(v),
                }
            )
        else:
            net_new.append(
                {
                    **base,
                    "priority": suggested_priority(v, pg["occurrences"]),
                    "family": "",
                    "visits": v,
                    "tier": traffic_tier(v),
                }
            )
    net_new.sort(key=_net_new_sort_key)
    tracked.sort(key=lambda r: (-r["visits"], r["url"]))
    excluded.sort(key=lambda r: (-r["visits"], r["url"]))
    return {
        "tracked": tracked,
        "net_new": net_new,
        "excluded": excluded,
        "net_new_visits": sum(r["visits"] for r in net_new),
        "tracked_visits": sum(r["visits"] for r in tracked),
        "excluded_visits": sum(r["visits"] for r in excluded),
    }


# ── rendering ────────────────────────────────────────────────────────────────
# White text on each background must clear WCAG 2.2 AA 4.5:1 (small text):
# P0 #b91c1c 6.5:1, P1 #b45309 5.0:1, P2 #4b5563 ~6.3:1, P3 #6b7280 4.83:1.
_PRIORITY_BG = {"P0": "#b91c1c", "P1": "#b45309", "P2": "#4b5563", "P3": "#6b7280"}


def _priority_pill(priority: str, suggested: bool) -> str:
    bg = _PRIORITY_BG.get(priority, "#6b7280")
    tip = "suggested from traffic" if suggested else "from curated fix-list"
    return (
        f'<span title="{tip}" style="background:{bg}" class="rounded px-2 py-0.5 '
        f'text-xs font-bold text-white">{_esc(priority)}</span>'
        + ('<span class="ml-1 text-[10px] text-gray-600">sugg.</span>' if suggested else "")
    )


def _row_html(r: dict, suggested: bool) -> str:
    slug = r["url"].split("samsclub.com")[-1] or r["url"]
    fam = (
        f'<div class="text-[11px] text-gray-500">{_esc(r["family"])}</div>'
        if r.get("family")
        else ""
    )
    # App/member pages have no CATP page_id — show "n/a" (unmeasured), never a
    # misleading "0" that reads as "no traffic".
    if r.get("untracked"):
        visits_cell = (
            '<span title="CATP tracks only /cp/ content pages; this '
            'member/app page is not measurable here" '
            'class="text-gray-400">n/a</span>'
        )
    else:
        visits_cell = format_int(r["visits"])
    return f"""
  <tr class="border-t border-gray-100 align-top">
    <td class="p-3">{_priority_pill(r["priority"], suggested)}</td>
    <td class="p-3"><a href="{_esc(r["url"])}" class="text-blue-700 underline"
        target="_blank" rel="noopener noreferrer">{_esc(slug)}</a>{fam}</td>
    <td class="p-3 text-right font-mono">{visits_cell}</td>
    <td class="p-3 text-xs text-gray-600">{_esc(r["tier"])}</td>
    <td class="p-3 text-center font-mono">{r["asset_count"]}</td>
  </tr>"""


def _table(rows: list[dict], suggested: bool, empty: str, caption: str = "") -> str:
    body = "".join(_row_html(r, suggested) for r in rows) or (
        f'<tr><td colspan="5" class="p-6 text-center text-gray-500">{empty}</td></tr>'
    )
    head = "Suggested" if suggested else "Priority"
    cap = f'<caption class="sr-only">{_esc(caption)}</caption>' if caption else ""
    return f"""<table class="w-full min-w-[40rem] text-left text-sm">
    {cap}<thead class="bg-sams-blue/5 text-xs uppercase tracking-wide text-sams-muted">
      <tr><th scope="col" class="p-3">{head}</th><th scope="col" class="p-3">Page</th>
      <th scope="col" class="p-3 text-right">CP Visits (90d)</th>
      <th scope="col" class="p-3">Tier</th>
      <th scope="col" class="p-3 text-center">Old assets</th></tr>
    </thead><tbody>{body}</tbody></table>"""


def build_html(records: list[dict], curated: dict[str, dict], visits: dict[str, dict]) -> str:
    sweep_pages = pages_with_pictograms(records)
    cw = crosswalk(sweep_pages, curated, visits)
    assets = rollup(records)
    total, parts = scan_breakdown(records)
    scope = f"Scanned {total:,} pages: {parts}."
    cards = [
        ("Pages w/ old pictograms", f"{len(sweep_pages):,}", "text-red-700"),
        ("Distinct old assets", f"{len(assets):,}", "text-sams-blue-deep"),
        ("Net-new to add", f"{len(cw['net_new']):,}", "text-amber-700"),
        ("Net-new CP Visits (90d)", format_int(cw["net_new_visits"]), "text-amber-700"),
        ("Escalate to XFN partners", f"{len(cw['excluded']):,}", "text-red-700"),
        ("Already in fix-list", f"{len(cw['tracked']):,}", "text-green-700"),
    ]

    brand_link = (
        f'<a href="{_esc(_BRAND)}" class="font-semibold text-white underline" '
        f'target="_blank" rel="noopener noreferrer">brand portal</a>'
    )
    lede = (
        "The site-wide sweep flags every page with an OLD pictogram; the curated "
        "<strong>fix-list</strong> is the traffic-ranked set eng is already "
        "working. This reconciles the two &mdash; what&rsquo;s tracked, "
        "what&rsquo;s net-new to add, and what to escalate to cross-functional "
        f"partners. Replacement art lives in the {brand_link}."
    )
    meta = (
        f"{_esc(scope)} Product photos, empty-state graphics, stale 404s, and "
        "owner-confirmed false positives are excluded."
    )

    top_insight = (
        "<strong>Where things stand:</strong> the sweep flagged "
        f"<strong>{len(sweep_pages):,}</strong> pages carrying legacy pictograms &mdash; but "
        f"they all trace to just <strong>{len(assets):,}</strong> distinct shared assets, "
        f"so the real fix is small. Of those pages, <strong>{len(cw['net_new']):,}</strong> are "
        f"net-new to add to the eng fix-list ({format_int(cw['net_new_visits'])} CP Visits/90d), "
        f"<strong>{len(cw['excluded']):,}</strong> need escalating to cross-functional partners "
        f"({format_int(cw['excluded_visits'])} CP Visits/90d), and {len(cw['tracked']):,} are "
        "already tracked."
    )
    action_steps = (
        f"<li><strong>Add the {len(cw['net_new']):,} net-new pages</strong> to the eng "
        'fix-list, working <a href="#net-new" class="font-semibold text-sams-blue-deep '
        f'underline">top-down by priority</a> ({format_int(cw["net_new_visits"])} CP '
        "Visits/90d at stake).</li>"
        f"<li><strong>Escalate the {len(cw['excluded']):,} out-of-scope pages</strong> to their "
        '<a href="#escalations" class="font-semibold text-sams-blue-deep underline">owning '
        "cross-functional partners</a> &mdash; they&rsquo;re live and member-facing.</li>"
        f"<li><strong>Fix each of the {len(assets):,} shared assets once</strong> from the "
        '<a href="#by-asset" class="font-semibold text-sams-blue-deep underline">brand '
        "portal</a> &mdash; every page it sits on clears at the same time.</li>"
    )
    nav_items = [
        ("net-new", "Net-new to add"),
        ("escalations", "XFN escalations"),
        ("tracked", "Already tracked"),
        ("by-asset", "By-asset detail"),
    ]
    bottom_insight = (
        "<strong>What &lsquo;done&rsquo; looks like:</strong> all "
        f"<strong>{len(assets):,}</strong> shared assets swapped for their Club-Blue "
        f"replacements, the {len(cw['net_new']):,} net-new pages cleared in priority order, and "
        f"the {len(cw['excluded']):,} escalations acknowledged by their owning teams. Because the "
        "assets are shared, each swap clears multiple pages at once &mdash; so progress "
        "compounds fast once the top-priority assets are done."
    )

    excl_note = (
        f"These {len(cw['excluded']):,} pages sit outside eng&rsquo;s fix-list "
        f"(marked out-of-scope on 2026-07-12, {len(EXCLUDED_URLS):,} /cp/ pages total), "
        f"but this scan found <strong>live legacy pictograms</strong> on them "
        f"({format_int(cw['excluded_visits'])} CP Visits/90d &mdash; still member-facing). "
        f"These are real finds: <strong>flag each to the owning cross-functional "
        f"partner to fix</strong>. Suggested priority is from traffic. They are kept "
        f"separate from the net-new eng queue on purpose &mdash; different owner, "
        f"different backlog."
    )
    app_note = (
        "<strong>Heads-up on the n/a rows:</strong> member/app pages (e.g. "
        "<code>/account</code>, <code>/buy-it-again</code>) carry live legacy "
        "pictograms but have <strong>no CATP page_id</strong> &mdash; CATP tracks only "
        "<code>/cp/</code> content pages, so their CP Visits read <strong>n/a "
        "(unmeasured), not zero</strong>. They&rsquo;re floored at <strong>P1</strong> "
        "(nearly every logged-in member sees them) so a blind 0 can&rsquo;t bury them. "
        "For hard numbers, pull from T360 or app analytics &mdash; outside CATP&rsquo;s scope."
    )
    method = (
        "Suggested priority mirrors the fix-list&rsquo;s traffic tiers: P0 &ge;100k "
        "CP Visits, P1 &ge;25k (or &ge;12 old assets on the page), P2 has visits or "
        "&ge;5 occurrences, else P3. Curated priority/traffic shown verbatim where the "
        "page is already tracked. CP Visits are pulled from the CATP export for every "
        "flagged page (net-new included, via cp_visits_query --from-sweep); the few "
        "genuine 0s are low-traffic or test pages and fall back to sorting by pictogram "
        "load. Member/app pages with no /cp/ page_id (e.g. /account, /buy-it-again) show "
        "CP Visits &lsquo;n/a&rsquo; &mdash; CATP structurally can&rsquo;t measure them, so "
        "they&rsquo;re floored at P1 for member visibility rather than sorted by a "
        "misleading 0. Strict detection: only flat, legacy-blue / known-old "
        "assets; owner-confirmed false positives are filtered."
    )

    payload = build_export_payload(cw, assets)

    def _section(title: str, sub: str, accent: str, anchor: str, *inner: str) -> str:
        """One report section = heading + accented inner blocks. Local so the
        title/anchor pair stays visually adjacent to the content it wraps."""
        return brand.section_title(title, sub, accent, anchor=anchor) + "\n" + "\n".join(inner)

    net_new_table = _table(
        cw["net_new"],
        True,
        "Nothing net-new &mdash; the fix-list already covers every sweep hit.",
        "Net-new pictogram offenders, ranked by priority then CP Visits",
    )
    excluded_table = _table(
        cw["excluded"],
        True,
        "No escalations this scan &mdash; no out-of-scope page carried legacy art.",
        "Out-of-scope pages with live legacy pictograms to escalate to cross-functional partners",
    )
    tracked_table = _table(
        cw["tracked"],
        False,
        "No overlap yet.",
        "Pages already tracked in the curated fix-list",
    )
    by_asset_table = asset_table_html(
        assets, "Every old pictogram asset and the pages it appears on"
    )

    body = "\n".join(
        [
            brand.exec_callout(top_insight, "insight"),
            brand.card_grid(stat_cards_html(cards)),
            brand.action_band(action_steps, "Do this next:"),
            brand.jump_nav(nav_items),
            _section(
                "1 &middot; Net-new pictogram offenders",
                "not in the fix-list &mdash; add these, by priority (app pages show CP Visits n/a)",
                "yellow",
                "net-new",
                brand.exec_callout(app_note, "insight"),
                brand.panel(net_new_table),
            ),
            _section(
                "2 &middot; Cross-functional escalations &mdash; legacy art still live",
                "outside eng&rsquo;s fix-list, but live &amp; member-facing &mdash; flag to the owning team to fix",
                "red",
                "escalations",
                brand.exec_callout(excl_note, "warning"),
                brand.panel(excluded_table),
            ),
            _section(
                "3 &middot; Already tracked",
                "in the fix-list &mdash; pictogram issue confirmed by the sweep, no action needed",
                "green",
                "tracked",
                brand.panel(tracked_table),
            ),
            _section(
                "Full by-asset detail",
                "fix a shared asset once, clear every page it&rsquo;s on",
                "blue",
                "by-asset",
                brand.panel(by_asset_table),
            ),
            brand.exec_callout(bottom_insight, "success"),
            export_scripts_html(payload),
        ]
    )
    return brand.page(
        "Sam's Club — Pictogram sweep × fix-list crosswalk",
        brand.hero(
            "Brand Compliance",
            "Pictogram sweep &times; fix-list crosswalk",
            lede,
            meta,
            action_html=export_button_html(),
        ),
        body,
        brand.footer(method),
    )


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Merge pictogram sweep with the fix-list.")
    ap.add_argument("--no-open", action="store_true", help="don't open the report")
    args = ap.parse_args()

    records = load_records()
    if not records:
        print("No sweep checkpoint yet. Add data/checkpoint.jsonl (see README).")
        return
    curated = load_curated()
    visits = load_cp_visits(DEFAULT_CP_VISITS_CSV)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build_html(records, curated, visits), encoding="utf-8")
    cw = crosswalk(pages_with_pictograms(records), curated, visits)
    print(f"Crosswalk -> {OUT}")
    print(
        f"  {len(cw['tracked'])} already tracked, {len(cw['net_new'])} net-new "
        f"({format_int(cw['net_new_visits'])} CP Visits/90d to add), "
        f"{len(cw['excluded'])} to escalate to XFN partners"
    )
    if not args.no_open:
        webbrowser.open(OUT.resolve().as_uri())


if __name__ == "__main__":
    main()
