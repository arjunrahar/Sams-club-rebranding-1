"""Client-side Excel/CSV export for the pictogram crosswalk report.

Kept separate from :mod:`sweep_merge` (single responsibility) so the report
builder stays lean and the export payload is independently testable.

The crosswalk is a *flat, publishable* HTML file (Puppy Pages), so the export
must run entirely in the browser with no server. We embed the table data as a
JSON island and, on click, build a real multi-sheet ``.xlsx`` via SheetJS
(loaded lazily from a CDN). If the CDN is unreachable (offline / locked-down
network), we fall back to a single combined ``.csv`` — Excel opens both — so the
button never dead-ends.
"""

from __future__ import annotations

import json

# Header row shared by the three page-level sheets. Order == column order.
_PAGE_COLUMNS = (
    "Priority",
    "Priority basis",
    "Page",
    "URL",
    "CP Visits (90d)",
    "Tier",
    "Old assets",
    "Template family",
)
_ASSET_COLUMNS = ("Verdict", "Asset ID", "Asset URL", "Suggested replacement", "# pages", "Pages")


def _slug(url: str) -> str:
    return url.split("samsclub.com")[-1] or url


def _page_row(r: dict, basis: str) -> list:
    """One page row as a flat list matching :data:`_PAGE_COLUMNS`.

    Untracked member/app pages (no CATP page_id) export ``"n/a"`` for CP Visits
    — never a misleading ``0`` — mirroring what the on-page table shows.
    """
    visits = "n/a" if r.get("untracked") else r.get("visits", 0)
    return [
        r.get("priority", ""),
        basis,
        _slug(r["url"]),
        r["url"],
        visits,
        r.get("tier", ""),
        r.get("asset_count", 0),
        r.get("family", ""),
    ]


def _asset_row(a: dict) -> list:
    return [
        a.get("verdict", ""),
        a.get("asset_id", ""),
        a.get("asset_url", ""),
        a.get("suggested_new", ""),
        a.get("page_count", 0),
        "; ".join(a.get("pages", [])),
    ]


def build_export_payload(cw: dict, assets: list[dict]) -> dict:
    """Pure/testable: shape the crosswalk into a sheet-per-bucket workbook dict.

    ``{"filename": str, "sheets": [{"name", "columns", "rows"}, ...]}`` — ready
    for SheetJS ``aoa_to_sheet`` (columns + rows) or a flat CSV join.
    """
    sheets = [
        {
            "name": "Net-new to add",
            "columns": list(_PAGE_COLUMNS),
            "rows": [_page_row(r, "suggested") for r in cw.get("net_new", [])],
        },
        {
            "name": "Already tracked",
            "columns": list(_PAGE_COLUMNS),
            "rows": [_page_row(r, "curated") for r in cw.get("tracked", [])],
        },
        {
            "name": "XFN escalations",
            "columns": list(_PAGE_COLUMNS),
            "rows": [_page_row(r, "suggested") for r in cw.get("excluded", [])],
        },
        {
            "name": "By asset",
            "columns": list(_ASSET_COLUMNS),
            "rows": [_asset_row(a) for a in assets],
        },
    ]
    return {"filename": "sams-pictogram-crosswalk", "sheets": sheets}


def _json_island(payload: dict) -> str:
    """Serialize the payload for safe inlining inside a ``<script>`` tag."""
    # Escaping ``</`` stops a stray ``</script>`` in the data from closing the
    # tag early; the JSON stays valid because it's inside a JS string context.
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


# The button lives in the blue hero banner, so it's a white pill with blue-deep
# text: #0057D8 on #FFFFFF is ~5.9:1 (clears WCAG 2.2 AA). The focus ring uses a
# white offset so the keyboard indicator (2.4.7 / 2.4.11) stays visible on blue.
_BUTTON = (
    '<button id="export-xlsx" type="button" '
    'class="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 '
    "text-sm font-bold text-sams-blue-deep shadow-[0_10px_30px_rgba(2,20,60,0.25)] "
    "transition hover:bg-sams-cream focus:outline-none focus-visible:ring-2 "
    "focus-visible:ring-white focus-visible:ring-offset-2 "
    'focus-visible:ring-offset-sams-blue disabled:opacity-70">'
    '<svg viewBox="0 0 24 24" class="h-4 w-4" aria-hidden="true" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
    '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>'
    "</svg>Export to Excel</button>"
)


def export_button_html() -> str:
    """The hero action control: the export button + an ``aria-live`` status line.

    Meant to be passed to :func:`brand.hero` as ``action_html`` so it sits in the
    banner. Pair it with :func:`export_scripts_html` (the data island + logic),
    which can live anywhere in the body.
    """
    return (
        '<div class="flex flex-col items-start gap-1 sm:items-end">'
        f"{_BUTTON}"
        '<span id="export-msg" role="status" aria-live="polite" '
        'class="text-xs text-white/90"></span>'
        "</div>"
    )


def export_scripts_html(payload: dict) -> str:
    """The invisible half of the export: JSON data island + export script.

    Kept separate from :func:`export_button_html` so the button can live in the
    hero while the (non-visual) data + logic sit in ``<main>``.
    """
    data = _json_island(payload)
    return (
        f'<script id="crosswalk-data" type="application/json">{data}</script>'
        f"<script>{_EXPORT_JS}</script>"
    )


# Vanilla JS: lazy-load SheetJS, build a real .xlsx; fall back to CSV on failure.
_EXPORT_JS = r"""
(function () {
  var SHEETJS = "https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js";
  var btn = document.getElementById("export-xlsx");
  var msg = document.getElementById("export-msg");
  if (!btn) return;
  var data = JSON.parse(document.getElementById("crosswalk-data").textContent);
  var stamp = new Date().toISOString().slice(0, 10);

  function say(t) { if (msg) msg.textContent = t; }

  function loadScript(src) {
    return new Promise(function (res, rej) {
      var s = document.createElement("script");
      s.src = src; s.onload = res; s.onerror = rej;
      document.head.appendChild(s);
    });
  }

  function csvCell(v) {
    var s = (v === null || v === undefined) ? "" : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function downloadCsv() {
    // One combined sheet: page rows tagged with their section (CSV is 1-sheet).
    var lines = [], pageCols = null;
    data.sheets.forEach(function (sh) {
      if (sh.name === "By asset") return;
      if (!pageCols) { pageCols = sh.columns; lines.push(["Section"].concat(pageCols).map(csvCell).join(",")); }
      sh.rows.forEach(function (row) { lines.push([sh.name].concat(row).map(csvCell).join(",")); });
    });
    var blob = new Blob(["\ufeff" + lines.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = data.filename + "-" + stamp + ".csv";
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(a.href);
    say("Excel add-in unavailable — exported a CSV (opens in Excel).");
  }

  function downloadXlsx() {
    var wb = XLSX.utils.book_new();
    data.sheets.forEach(function (sh) {
      var ws = XLSX.utils.aoa_to_sheet([sh.columns].concat(sh.rows));
      XLSX.utils.book_append_sheet(wb, ws, sh.name.slice(0, 31));
    });
    XLSX.writeFile(wb, data.filename + "-" + stamp + ".xlsx");
    say("Downloaded " + data.filename + "-" + stamp + ".xlsx");
  }

  btn.addEventListener("click", function () {
    btn.disabled = true; say("Preparing export\u2026");
    var go = window.XLSX ? Promise.resolve() : loadScript(SHEETJS);
    go.then(downloadXlsx).catch(downloadCsv).finally(function () { btn.disabled = false; });
  });
})();
"""
