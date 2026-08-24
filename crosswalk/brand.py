"""Sam's Club report branding — one source of truth for the HTML chrome.

Applies the Sam's Club May-2026 brand kit (tokens, SamsSans font, blue hero) to
the flat-HTML pictogram reports so the sweep + crosswalk look on-brand and stay
*portable*: everything they need is inlined, so a single file renders correctly
after it's published to Puppy Pages.

The SamsSans OTFs are base64-inlined so the report needs no external font files
once published. Fonts are read from the brand-kit path first, then the repo's
vendored ``NEW-fonts/`` as a fallback; if neither exists we degrade gracefully
to the Aptos/system stack (tokens + layout still apply, just not the typeface).

Source of truth for the palette: ``~/.wibey/brand/sams-club-may-2026/
sams-club-report.css`` (extracted from ``Sam's Club - Template - May 2026.pptx``,
theme1.xml, WCAG 2.2 AA checked for report use).
"""

from __future__ import annotations

import base64
import html
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .paths import FONTS_DIR


def esc(value: object) -> str:
    """HTML-escape any value (``None`` → empty string). Central helper used by
    every report module so we never accidentally embed raw user/data text."""
    return html.escape(str(value if value is not None else ""))


# ── palette ──────────────────────────────────────────────────────────────────
# Verbatim from the brand kit. These become Tailwind colours (``bg-sams-blue``,
# ``text-sams-green``, …) via the config injected in :func:`head`.
TOKENS: dict[str, str] = {
    "blue": "#0A6CFE",
    "blue-deep": "#0057D8",
    "green": "#00AB43",
    "cream": "#F4F2E7",
    "sky": "#A5DFFE",
    "yellow": "#FFC71F",
    "red": "#EB0015",
    "neutral": "#B9B3AA",
    "ink": "#111827",
    "muted": "#4B5563",
}

# ── fonts (base64-inlined for a self-contained, publishable file) ─────────────
# Optional: drop the SamsSans .otf files into the repo's ``fonts/`` dir for
# pixel-perfect on-brand type. Absent -> we degrade gracefully to a system stack
# (Aptos/Inter/system-ui), so the report still renders fine without the fonts.
_FONT_DIRS: tuple[Path, ...] = (
    FONTS_DIR,
    Path.home() / ".wibey/brand/sams-club-may-2026/fonts",
)
# weight -> OTF stem. Two weights keep the inlined payload lean (~0.5 MB):
# Regular carries 400/500 body text; Semibold carries 600/700/800 headings.
_FONT_WEIGHTS: dict[int, str] = {
    400: "SamsSansText-Regular",
    700: "SamsSansText-Semibold",
}

_FONT_STACK = "'SamsSans', Aptos, Inter, system-ui, -apple-system, sans-serif"


def _find_font(stem: str) -> Path | None:
    for directory in _FONT_DIRS:
        candidate = directory / f"{stem}.otf"
        if candidate.exists():
            return candidate
    return None


@lru_cache(maxsize=1)
def _font_face_css() -> str:
    """Return ``@font-face`` rules with each OTF base64-inlined (best-effort)."""
    faces: list[str] = []
    for weight, stem in _FONT_WEIGHTS.items():
        path = _find_font(stem)
        if path is None:
            continue
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        faces.append(
            "@font-face{font-family:'SamsSans';font-style:normal;"
            f"font-weight:{weight};font-display:swap;"
            f"src:url(data:font/otf;base64,{b64}) format('opentype')}}"
        )
    return "".join(faces)


def _tailwind_colors() -> str:
    """Render the ``sams`` colour object for the Tailwind config."""
    return ",".join(f"'{name}':'{hex_}'" for name, hex_ in TOKENS.items())


# A tiny Sam's spark as an inline SVG favicon (data URI) so the report never
# 404s on /favicon.ico when served or published.
_FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E"
    "%3Cpath fill='%230A6CFE' d='M12 1l2.6 6.4L21 9l-5 4.3L17.6 20 12 16.4 "
    "6.4 20 8 13.3 3 9l6.4-1.6z'/%3E%3C/svg%3E"
)


# ── page chrome ──────────────────────────────────────────────────────────────
def head(title: str) -> str:
    """Full ``<head>`` — Tailwind CDN + ``sams-*`` colours + inlined SamsSans."""
    return f"""<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="icon" href="{_FAVICON}">
<script src="https://cdn.tailwindcss.com"></script>
<script>
tailwind.config = {{
  theme: {{ extend: {{
    colors: {{ sams: {{ {_tailwind_colors()} }} }},
    fontFamily: {{ sans: [{", ".join(repr(p) for p in _FONT_STACK.split(", "))}] }},
  }} }}
}};
</script>
<style>
{_font_face_css()}
html {{ font-family: {_FONT_STACK}; }}
body {{
  background:
    radial-gradient(circle at top right, rgba(165,223,254,.38), transparent 34rem),
    linear-gradient(180deg, {TOKENS["cream"]} 0%, #ffffff 32rem);
}}
</style>
</head>"""


def hero(
    eyebrow: str, title: str, lede_html: str, meta_html: str = "", action_html: str = ""
) -> str:
    """Sam's-blue hero banner. White text on ``#0A6CFE`` is AA (~4.58:1).

    ``eyebrow`` renders as an ink-on-yellow pill (AA-safe callout), links inside
    ``lede_html``/``meta_html`` should use ``text-white … underline`` for AA.
    ``action_html`` (optional) is an action control (e.g. an export button) that
    sits top-right, aligned with the eyebrow pill, and wraps below it on narrow
    screens; omit it and the banner is unchanged (kept so the sweep report,
    which shares this component, is unaffected).
    """
    meta = f'<p class="mt-3 text-sm text-white">{meta_html}</p>' if meta_html else ""
    action = f'<div class="shrink-0">{action_html}</div>' if action_html else ""
    return f"""
<header class="overflow-hidden rounded-3xl bg-gradient-to-br from-sams-blue to-sams-blue-deep
    px-6 py-8 text-white shadow-[0_18px_45px_rgba(10,108,254,0.28)] sm:px-10 sm:py-10">
  <div class="flex flex-wrap items-start justify-between gap-3">
    <div class="flex items-center gap-2">
      <svg viewBox="0 0 24 24" class="h-5 w-5" aria-hidden="true">
        <path fill="{TOKENS["yellow"]}" d="M12 1l2.6 6.4L21 9l-5 4.3L17.6 20 12 16.4 6.4 20 8 13.3 3 9l6.4-1.6z"/>
      </svg>
      <span class="rounded-full bg-sams-yellow px-2.5 py-0.5 text-xs font-bold uppercase
          tracking-wide text-sams-ink">{eyebrow}</span>
    </div>
    {action}
  </div>
  <h1 class="mt-4 text-3xl font-bold leading-tight sm:text-4xl">{title}</h1>
  <p class="mt-3 max-w-3xl text-base leading-relaxed text-white">{lede_html}</p>
  {meta}
</header>"""


def exec_callout(html: str, tone: str = "insight") -> str:
    """A left-accented executive-summary / insight band (top & bottom of report).

    ``tone``: ``insight`` (blue), ``success`` (green), ``warning`` (yellow).
    Body text stays ink so every tone clears AA on its tint.
    """
    accents = {
        "insight": ("bg-sams-blue/5", "border-sams-blue"),
        "success": ("bg-sams-green/10", "border-sams-green"),
        "warning": ("bg-sams-yellow/20", "border-sams-yellow"),
    }
    bg, border = accents.get(tone, accents["insight"])
    return (
        f'<section class="mt-6 rounded-2xl border-l-4 {border} {bg} '
        f'p-4 text-sm leading-relaxed text-sams-ink">{html}</section>'
    )


def section_title(title: str, sub: str = "", accent: str = "blue", anchor: str = "") -> str:
    """An ``<h2>`` with a coloured accent bar. ``accent`` is a ``sams`` token.

    Pass ``anchor`` to give the heading an ``id`` (and a little ``scroll-mt`` so
    it isn't jammed against the viewport top when reached from :func:`jump_nav`).
    """
    sub_html = f'<span class="text-sm font-normal text-sams-muted">{sub}</span>' if sub else ""
    ident = f' id="{anchor}"' if anchor else ""
    scroll = " scroll-mt-6" if anchor else ""
    return (
        f'<h2{ident} class="mt-10 flex flex-wrap items-baseline gap-x-2 gap-y-1{scroll} '
        f'text-lg font-bold text-sams-ink">'
        f'<span class="inline-block h-5 w-1.5 rounded bg-sams-{accent}" '
        f'aria-hidden="true"></span>{title} {sub_html}</h2>'
    )


def jump_nav(items: list[tuple[str, str]]) -> str:
    """A compact "in this report" section index of anchor links.

    ``items`` is ``[(anchor_id, label), ...]``. Renders as an ``<nav>`` landmark
    of pill links so a reader can skip straight to any section of a long report
    (WCAG 2.2 2.4.1 bypass-blocks / 2.4.5 multiple ways). Focus-visible rings
    keep keyboard navigation clear (2.4.7).
    """
    links = "".join(
        f'<a href="#{anchor}" class="rounded-full border border-sams-blue/20 '
        f"bg-white px-3 py-1 font-semibold text-sams-blue-deep transition "
        f"hover:bg-sams-blue/5 focus:outline-none focus-visible:ring-2 "
        f'focus-visible:ring-sams-blue focus-visible:ring-offset-1">{label}</a>'
        for anchor, label in items
    )
    return (
        '<nav aria-label="In this report" class="mt-6 flex flex-wrap items-center '
        'gap-2 text-xs"><span class="font-bold uppercase tracking-wide '
        f'text-sams-muted">In this report</span>{links}</nav>'
    )


def action_band(steps_html: str, intro_html: str = "") -> str:
    """A high-visibility "do this next" band: ink-on-yellow, AA-safe.

    The single most important thing a reader needs — the prioritised to-do list —
    rendered as a numbered list on the brand yellow callout tint so it reads as
    the page's clear call to action (dark text on yellow clears WCAG 2.2 AA).
    """
    intro = f'<p class="font-bold text-sams-ink">{intro_html}</p>' if intro_html else ""
    return (
        '<section aria-label="Recommended next steps" class="mt-6 rounded-2xl '
        "border-l-4 border-sams-yellow bg-sams-yellow/20 p-5 text-sm "
        f'leading-relaxed text-sams-ink">{intro}'
        '<ol class="mt-2 list-decimal space-y-1.5 pl-5 marker:font-bold '
        f'marker:text-sams-blue-deep">{steps_html}</ol></section>'
    )


def card_grid(cards_html: str, cols: str = "sm:grid-cols-3 lg:grid-cols-6") -> str:
    """Wrap pre-rendered stat cards in a responsive grid."""
    return f'<section class="mt-6 grid grid-cols-2 gap-3 {cols}">{cards_html}</section>'


def panel(inner_html: str, tint: str = "white") -> str:
    """A rounded, blue-tinted content panel (wraps tables).

    An inner ``overflow-x-auto`` lets wide data tables scroll horizontally on
    narrow screens instead of clipping columns (WCAG 2.2 1.4.10 permits 2-D
    scrolling for data tables), while the outer panel keeps its rounded corners.
    """
    bg = "bg-white" if tint == "white" else f"bg-sams-{tint}"
    return (
        f'<section class="mt-3 overflow-hidden rounded-2xl border '
        f'border-sams-blue/15 {bg} shadow-[0_10px_30px_rgba(17,24,39,0.06)]">'
        f'<div class="overflow-x-auto">{inner_html}</div></section>'
    )


def footer(note_html: str) -> str:
    """Branded footer: methodology note + generated-on stamp + brand chip."""
    stamp = datetime.now().strftime("%b %-d, %Y")
    return f"""
<footer class="mt-10 rounded-2xl border border-sams-blue/15 bg-white/70 px-5 py-4">
  <p class="text-xs leading-relaxed text-sams-muted">{note_html}</p>
  <div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t
      border-sams-blue/10 pt-3">
    <span class="inline-flex items-center gap-1.5 rounded-full bg-sams-blue/10
        px-3 py-1 text-xs font-bold text-sams-blue-deep">
      <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" aria-hidden="true">
        <path fill="currentColor" d="M12 1l2.6 6.4L21 9l-5 4.3L17.6 20 12 16.4 6.4 20 8 13.3 3 9l6.4-1.6z"/>
      </svg>Sam's Club · Brand Compliance</span>
    <span class="text-xs text-sams-muted">Generated {stamp}</span>
  </div>
</footer>"""


def page(title: str, hero_html: str, body_html: str, footer_html: str) -> str:
    """Assemble a full branded document with correct landmark structure.

    ``<header>`` (from :func:`hero`), ``<main>`` (report body) and ``<footer>``
    (from :func:`footer`) are siblings inside one centred wrapper, so assistive
    tech gets standard banner / main / contentinfo landmarks.
    """
    return f"""<!doctype html>
<html lang="en">{head(title)}
<body class="text-sams-ink">
<div class="mx-auto max-w-5xl px-5 py-8">
  {hero_html}
  <main>{body_html}
  </main>
  {footer_html}
</div>
</body></html>"""
