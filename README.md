# Sam's Club — Pictogram Sweep × Fix-list Crosswalk

Generates the **"Pictogram sweep × fix-list crosswalk"** HTML report: it reconciles
the site-wide old-pictogram sweep against the curated, traffic-ranked fix-list and
tells you, at a glance:

- what's **already tracked** (on the eng fix-list) — with priority + CP Visits,
- what's **net-new** to add — ranked by priority, then traffic, and
- what to **escalate to cross-functional partners** — live legacy art outside eng's scope.

The report has an **Export to Excel** button (top-right of the banner) that produces a
multi-sheet `.xlsx` right in the browser.

> This is a focused, standalone extract of the crosswalk generator. It rebuilds the
> report from three committed **data snapshots** — no VPN, BigQuery, browser, or live
> site scan required.

---

## Quick start

```bash
git clone <this-repo-url> sams-pictogram-crosswalk
cd sams-pictogram-crosswalk

make install     # creates .venv + installs Pillow (the only runtime dep)
make open        # builds reports/crosswalk.html and opens it in your browser
```

That's it. `make open` writes **`reports/crosswalk.html`** — a single, self-contained
file you can email, or publish to Puppy Pages.

Prefer no auto-open (CI / headless)?

```bash
make report      # builds reports/crosswalk.html without opening it
# equivalently:
.venv/bin/python -m crosswalk --no-open
```

> **On the Walmart network?** `make install` already points pip at the internal
> artifactory index. If you're off-corp, drop the `INDEX := ...` line in the `Makefile`
> (or install `pillow` however you normally would).

---

## What's in here

```
crosswalk/            the report generator (pure Python + Pillow)
  __main__.py         `python -m crosswalk` -> build the crosswalk
  sweep_merge.py      reconciles sweep vs fix-list, builds the HTML  ← the core
  sweep_report.py     by-asset rollup + shared table/card renderers
  crosswalk_export.py the Export-to-Excel button + browser-side xlsx/csv logic
  brand.py            Sam's Club report chrome (colors, hero, layout, `esc`)
  traffic.py          CP Visits loader + traffic tiers
  pictograms.py       old-pictogram palette classifier (Pillow-backed)
  excluded.py         owner-confirmed out-of-scope pages
  new_library.py      the 77 approved NEW pictogram names + brand-portal URL
  paths.py            central path config (data/ inputs, reports/ outputs)

data/                 committed input snapshots (see below)
  checkpoint.jsonl    site-wide sweep results (one JSON record per page)
  fix_list_export.csv curated, prioritised fix-list
  cp_visits.csv       CP Visits (90d) traffic per page

reports/              generated HTML lands here (git-ignored)
tests/                pytest suite for the classifier, rollup, merge, and export
```

### The data snapshots

The report is only as fresh as `data/`. These three files are point-in-time snapshots
(the header line of the report shows the scan/traffic "as of" dates). To refresh them
you re-run the upstream sweep + BigQuery CP-Visits pull, which lives in the larger
brand-audit project — ask the maintainer. For **regenerating the report from the
current snapshots, you need nothing but this repo.**

To point at data or outputs elsewhere without editing code:

```bash
CROSSWALK_DATA_DIR=/path/to/data CROSSWALK_REPORTS_DIR=/tmp/out \
  .venv/bin/python -m crosswalk --no-open
```

### Fonts (optional, on-brand type)

The report uses the **SamsSans** brand font when available, and degrades gracefully to a
clean system font stack otherwise (that's what you get out of the box — it looks great).
For pixel-perfect on-brand type, drop the SamsSans `.otf` files into a `fonts/` directory
at the repo root:

```
fonts/SamsSansText-Regular.otf
fonts/SamsSansText-Semibold.otf
```

They're picked up automatically and base64-inlined into the HTML. The `.otf` binaries are
git-ignored on purpose — grab them from the Sam's Club brand portal; don't commit them.

---

## Development

```bash
make install-dev   # adds pytest + ruff
make test          # run the suite
make lint          # ruff lint
make format        # ruff auto-fix + format
```

---

## Notes

- **Accessibility:** the report targets WCAG 2.2 AA (contrast, focus rings, landmarks,
  `aria-live` status on the export).
- **Self-contained output:** `reports/crosswalk.html` inlines everything it needs (styles,
  data, logic) except Tailwind + SheetJS, which load from CDNs; the Excel export falls
  back to CSV if a CDN is unreachable.
- **First-party data only.** This tool reports on Sam's Club's own pages/assets.
