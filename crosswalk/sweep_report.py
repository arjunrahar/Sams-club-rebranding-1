"""Roll up the site-wide sweep into a by-asset fix report.

Reads the sweep checkpoint (one JSON record per scanned page) and aggregates by
distinct pictogram asset, so partners see "this old asset appears on N pages"
and can fix the shared template once instead of chasing every page.
"""

from __future__ import annotations

import json
import webbrowser
from collections import Counter, defaultdict
from pathlib import Path

from . import brand
from .brand import esc as _esc
from .new_library import BRAND_PORTAL_URL as _BRAND
from .paths import CHECKPOINT, REPORTS_DIR
from .pictograms import (
    canonical_url,
    is_false_positive_asset,
    is_illustration_url,
    matches_known_old,
)

# Kept as ``SWEEP_DIR`` for the report writers that import it; it's the output
# directory now (inputs live under ``data/`` via :mod:`crosswalk.paths`).
SWEEP_DIR = REPORTS_DIR
OUT = REPORTS_DIR / "index.html"


def load_records(path: Path = CHECKPOINT) -> list[dict]:
    if not path.exists():
        return []
    recs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            recs.append(json.loads(line))
        except ValueError:
            continue
    return recs


def rollup(records: list[dict]) -> list[dict]:
    """Group every old-pictogram row by asset id. Returns sorted list (most pages first)."""
    by_asset: dict[str, dict] = defaultdict(
        lambda: {
            "asset_url": "",
            "asset_id": "",
            "kind": "",
            "verdict": "",
            "suggested_new": "",
            "pages": set(),
        }
    )
    for rec in records:
        for row in rec.get("rows", []):
            asset_url = row.get("asset_url", "")
            aid = row.get("asset_id") or asset_url
            # Human-confirmed known-old assets (the KNOWN_OLD allowlist) are ALWAYS
            # kept: they've been palette-verified, so they bypass the heuristic
            # filters below — which exist to reject *unconfirmed* photos. This is
            # how a multi-colour legacy logo (e.g. sams-store-img.svg on /account,
            # is_flat=False) still counts as a finding.
            known = (
                bool(row.get("known_old_asset"))
                or matches_known_old(aid)
                or matches_known_old(asset_url)
            )
            if not known:
                # Defensive: only DAM illustrations, never product photos (a checkpoint
                # from an older strict rule may still contain /asr/ product images).
                if not is_illustration_url(asset_url):
                    continue
                if not row.get("is_flat", True):  # drop photographic /dfw/ tiles
                    continue
                # Only roll up genuinely OLD art. The scanner also records MIXED /
                # current-brand (new-blue) rows for context; those are NOT legacy and
                # must not count as findings (e.g. the current-brand SVG that sits on
                # ~every /ip/ product page). Missing key -> keep (old checkpoints).
                if not row.get("is_old", True):
                    continue
                # Owner-confirmed false positives (category/hero tiles that sample as
                # legacy-blue) are dropped here so BOTH reports self-heal without a
                # re-scan. Check id and URL since older checkpoints vary.
                if is_false_positive_asset(aid) or is_false_positive_asset(asset_url):
                    continue
            agg = by_asset[aid]
            agg["asset_url"] = asset_url
            agg["asset_id"] = aid
            agg["kind"] = row.get("asset_kind", "")
            agg["verdict"] = row.get("verdict", "") or agg["verdict"]
            agg["suggested_new"] = row.get("suggested_new", "") or agg["suggested_new"]
            agg["pages"].add(canonical_url(rec.get("url", "")))
    out = []
    for agg in by_asset.values():
        agg["page_count"] = len(agg["pages"])
        agg["pages"] = sorted(agg["pages"])
        out.append(agg)
    out.sort(key=lambda a: (-a["page_count"], a["asset_id"]))
    return out


def summarize(records: list[dict]) -> dict:
    # Collapse www/non-www + case dupes to one logical page (best status wins).
    by_page: dict[str, dict] = {}
    for r in records:
        key = canonical_url(r.get("url", ""))
        prev = by_page.get(key)
        if prev is None or (prev.get("status") != "ok" and r.get("status") == "ok"):
            by_page[key] = r
    pages = list(by_page.values())
    # Asset stats come from the rollup so they always agree with the table.
    assets = rollup(records)
    pages_with_old = {p for a in assets for p in a["pages"]}
    return {
        "pages_scanned": len(pages),
        "pages_ok": sum(p.get("status") == "ok" for p in pages),
        "pages_notfound": sum(p.get("status") == "notfound" for p in pages),
        "pages_skipped": sum(p.get("status") == "skipped" for p in pages),
        "pages_error": sum(str(p.get("status", "")).startswith("error") for p in pages),
        "pages_with_old": len(pages_with_old),
        "distinct_assets": len(assets),
        "total_occurrences": sum(a["page_count"] for a in assets),
    }


def _asset_row_html(a: dict) -> str:
    thumb = (
        f'<img src="{_esc(a["asset_url"])}" alt="" loading="lazy" '
        f'class="h-16 w-16 rounded border border-gray-200 bg-white object-contain">'
        if a["asset_url"].startswith("http")
        else ""
    )
    suggestion = ""
    if a["suggested_new"]:
        pills = "".join(
            f'<span class="rounded bg-green-50 px-1.5 py-0.5 font-mono text-[11px] '
            f'text-green-800">{_esc(s.strip())}</span> '
            for s in a["suggested_new"].split(",")
            if s.strip()
        )
        suggestion = f'<div class="mt-1 text-xs text-gray-700">Suggested: {pills}</div>'
    pages = "".join(
        f'<li><a href="{_esc(u)}" class="text-blue-700 underline" target="_blank" '
        f'rel="noopener noreferrer">{_esc(u.split("samsclub.com")[-1] or u)}</a></li>'
        for u in a["pages"]
    )
    return f"""
  <tr class="border-t border-gray-100 align-top">
    <td class="p-3">{thumb}</td>
    <td class="p-3">
      <div class="font-semibold text-gray-900">{_esc(a["verdict"])}</div>
      <div class="mt-1 break-all font-mono text-[11px] text-gray-500">{_esc(a["asset_id"])}</div>
      {suggestion}
    </td>
    <td class="p-3 text-center"><span class="rounded-full bg-red-100 px-2.5 py-1
      text-sm font-bold text-red-700">{a["page_count"]}</span></td>
    <td class="p-3"><ul class="list-disc space-y-0.5 pl-4 text-xs">{pages}</ul></td>
  </tr>"""


def stat_cards_html(cards: list[tuple]) -> str:
    """Render a grid of headline stat cards. Reused by the merged crosswalk."""
    return "".join(
        f'<div class="rounded-2xl border border-sams-blue/15 bg-white p-4 text-center '
        f'shadow-[0_10px_30px_rgba(17,24,39,0.06)]">'
        f'<div class="text-2xl font-extrabold {c}">{v}</div>'
        f'<div class="mt-1 text-xs text-sams-muted">{_esc(label)}</div></div>'
        for label, v, c in cards
    )


def asset_table_html(assets: list[dict], caption: str = "") -> str:
    """Render the by-asset fix table (thumbnail, id, # pages, page list)."""
    rows_html = "".join(_asset_row_html(a) for a in assets) or (
        '<tr><td colspan="4" class="p-6 text-center text-gray-500">'
        "No old pictograms found on scanned pages. </td></tr>"
    )
    cap = f'<caption class="sr-only">{_esc(caption)}</caption>' if caption else ""
    return f"""<table class="w-full min-w-[44rem] text-left text-sm">
      {cap}<thead class="bg-sams-blue/5 text-xs uppercase tracking-wide text-sams-muted">
        <tr><th scope="col" class="p-3">Preview</th>
        <th scope="col" class="p-3">Old asset &amp; fix</th>
        <th scope="col" class="p-3 text-center"># pages</th>
        <th scope="col" class="p-3">Appears on</th></tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>"""


# Ordered URL buckets for the "what did we scan" breakdown line. First match wins.
_BUCKETS = ("/account", "/cp/", "/browse/", "/ip/", "/club/", "/c/kp/", "/th/")


def bucket_of(url: str) -> str:
    """Coarse page-type label for a URL (``/cp/``, …, else ``hub`` for top-level)."""
    path = canonical_url(url).split("samsclub.com", 1)[-1] or "/"
    for pre in _BUCKETS:
        if path.startswith(pre):
            return pre
    return "hub"  # homepage + single-segment routes (/savings, /join, …)


def scan_breakdown(records: list[dict]) -> tuple[int, str]:
    """Return ``(total_unique_pages, "925 /cp/, 4,639 /browse/, …")`` across buckets.

    Generalises the old ``/cp/ + /browse/`` count so the report stays honest as
    new page types (``/ip/``, ``/club/``, ``/c/kp/``, ``/th/``, hubs) get swept.
    """
    seen: set[str] = set()
    counts: Counter[str] = Counter()
    for r in records:
        u = canonical_url(r.get("url", ""))
        if u in seen:
            continue
        seen.add(u)
        counts[bucket_of(u)] += 1
    order = [*_BUCKETS, "hub"]
    parts = ", ".join(f"{counts[b]:,} {b}" for b in order if counts[b])
    return len(seen), parts


def pages_with_pictograms(records: list[dict]) -> dict[str, dict]:
    """Invert the by-asset rollup into a per-page view for the fix-list merge.

    Returns ``{canonical_url: {"asset_count", "occurrences", "assets"}}`` — only
    pages that carry at least one confirmed old pictogram.
    """
    by_page: dict[str, dict] = defaultdict(
        lambda: {"asset_count": 0, "occurrences": 0, "assets": []}
    )
    for asset in rollup(records):
        for url in asset["pages"]:
            pg = by_page[url]
            pg["asset_count"] += 1
            pg["occurrences"] += 1
            pg["assets"].append(asset["asset_id"])
    return dict(by_page)


def write_sweep_html(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    assets = rollup(records)
    s = summarize(records)
    cards = [
        ("Pages scanned", f"{s['pages_scanned']:,}", "text-sams-ink"),
        ("Live (200)", f"{s['pages_ok']:,}", "text-green-700"),
        ("Stale 404s skipped", f"{s['pages_notfound']:,}", "text-gray-500"),
        ("Pages with OLD art", f"{s['pages_with_old']:,}", "text-red-700"),
        ("Distinct old assets", f"{len(assets):,}", "text-red-700"),
        ("Total occurrences", f"{s['total_occurrences']:,}", "text-amber-700"),
    ]
    brand_link = (
        f'<a href="{_esc(_BRAND)}" class="font-semibold text-white underline" '
        f'target="_blank" rel="noopener noreferrer">Sam&rsquo;s Club brand portal</a>'
    )
    lede = (
        "Pages discovered from the Sam&rsquo;s Club sitemap + homepage hubs, "
        "rendered logged-out and classified by palette. Grouped by asset so a "
        f"shared template can be fixed once. Replacement source of truth: {brand_link}."
    )
    top_insight = (
        f"<strong>Bottom line:</strong> {s['pages_with_old']:,} live pages still "
        f"carry legacy pictograms, but they trace to just <strong>{len(assets):,} "
        f"distinct assets</strong> &mdash; fix each shared asset once and every page "
        f"it appears on clears automatically."
    )
    method = (
        "Strict detection: only legacy-blue / known-old / mixed assets are "
        "reported. Product photos, system-state graphics, and owner-confirmed "
        "false positives are filtered. Suggestions are name-based hints "
        "&mdash; confirm the exact art in the brand portal."
    )
    body = f"""
  {brand.exec_callout(top_insight, "insight")}
  {brand.card_grid(stat_cards_html(cards))}
  {brand.section_title("Fix-once by asset", "one shared asset can sit on many pages", "red")}
  {
        brand.panel(
            asset_table_html(assets, "Every old pictogram asset and the pages it appears on")
        )
    }"""
    html = brand.page(
        "Sam's Club — Site-wide old-pictogram sweep",
        brand.hero("Brand Compliance", "Site-wide old-pictogram sweep", lede),
        body,
        brand.footer(method),
    )
    path.write_text(html, encoding="utf-8")


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Roll up the pictogram sweep into a report.")
    ap.add_argument("--no-open", action="store_true", help="don't open the report")
    args = ap.parse_args()

    records = load_records()
    if not records:
        print("No checkpoint yet. Add data/checkpoint.jsonl (see README).")
        return
    write_sweep_html(OUT, records)
    s = summarize(records)
    print(
        f"Rolled up {s['pages_scanned']} pages "
        f"({s['pages_ok']} live, {s['pages_notfound']} stale) -> {OUT}"
    )
    print(
        f"  pages with old art: {s['pages_with_old']}, total occurrences: {s['total_occurrences']}"
    )
    if not args.no_open:
        webbrowser.open(OUT.resolve().as_uri())


if __name__ == "__main__":
    main()
