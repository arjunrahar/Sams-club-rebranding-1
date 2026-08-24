"""Tests for the crosswalk report: classifier, rollup, merge, and export."""

from crosswalk import sweep_merge as MG
from crosswalk import sweep_report as SR
from crosswalk.pictograms import canonical_url, classify_raster, is_illustration_url


def _png(colors_fn) -> bytes:
    """Render a 64x64 PNG whose pixel colours come from colors_fn(x, y)."""
    from io import BytesIO

    from PIL import Image

    img = Image.new("RGB", (64, 64))
    img.putdata([colors_fn(i % 64, i // 64) for i in range(64 * 64)])
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ── flat-illustration vs photograph discriminator ─────────────────────────
def test_is_flat_true_for_two_colour_pictogram():
    # Blue mark on white — the shape of a real flat pictogram.
    data = _png(lambda x, y: (0, 96, 172) if x < 32 else (255, 255, 255))
    assert classify_raster(data)["is_flat"] is True


def test_is_flat_false_for_photographic_noise():
    # A busy gradient/noise field — like a product/lifestyle photo.
    data = _png(lambda x, y: ((x * 4) % 256, (y * 4) % 256, (x * y) % 256))
    assert classify_raster(data)["is_flat"] is False


# ── URL canonicalisation (www/non-www + case + query collapse) ──────────────
def test_canonical_url_collapses_variants():
    a = canonical_url("https://samsclub.com/cp/Pickup/30001769")
    b = canonical_url("https://www.samsclub.com/cp/pickup/30001769?x=1#y")
    c = canonical_url("http://WWW.samsclub.com/cp/pickup/30001769/")
    assert a == b == c == "https://www.samsclub.com/cp/pickup/30001769"


# ── URL gating: illustrations vs product photos ──────────────────────────────
def test_is_illustration_url_keeps_dam_tree():
    assert is_illustration_url("https://i5.samsclubimages.com/dfw/5a870ffe-ef89/k2-_abc.v1.jpg")
    assert is_illustration_url("https://i5.walmartimages.com/dfw/63fd9f59-bc51/x/v1/store.svg")


def test_is_illustration_url_rejects_product_photos():
    # /asr/ assortment tree + scene7 + /is/image/ are product shots, not pictograms.
    assert not is_illustration_url(
        "https://i5.samsclubimages.com/asr/30c00264-ff5d.a8f5.jpeg?odnHeight=290"
    )
    assert not is_illustration_url("https://scene7.samsclub.com/is/image/samsclub/0081738702565_S1")
    assert not is_illustration_url("https://example.com/photo.jpg")


def test_is_illustration_url_rejects_system_state_graphics():
    # Empty /browse/ categories render the "no search results" SVG (a UI state, not
    # a brand pictogram) — it must not flag ~every empty category page.
    assert not is_illustration_url(
        "https://i5.walmartimages.com/dfw/63fd9f59-30b7/322262d1/v1/no-search-results-sams-us.svg"
    )
    assert not is_illustration_url("https://i5.walmartimages.com/dfw/aa/bb/v1/page-not-found.svg")
    # ...but a genuine brand pictogram in the same DAM tree still passes.
    assert is_illustration_url("https://i5.walmartimages.com/dfw/aa/bb/v1/fuel-savings.svg")


# ── scan-scope breakdown across buckets ────────────────────────────────
def test_bucket_of_classifies_page_types():
    assert SR.bucket_of("https://www.samsclub.com/cp/x/1") == "/cp/"
    assert SR.bucket_of("https://www.samsclub.com/browse/x/1") == "/browse/"
    assert SR.bucket_of("https://www.samsclub.com/ip/x/1") == "/ip/"
    assert SR.bucket_of("https://www.samsclub.com/club/4956-tempe-az") == "/club/"
    assert SR.bucket_of("https://www.samsclub.com/c/kp/tires") == "/c/kp/"
    assert SR.bucket_of("https://www.samsclub.com/th/rye-whiskey") == "/th/"
    assert SR.bucket_of("https://www.samsclub.com/savings") == "hub"
    assert SR.bucket_of("https://www.samsclub.com/") == "hub"


def test_scan_breakdown_counts_unique_pages_per_bucket():
    records = [
        _rec("https://www.samsclub.com/cp/a/1", "ok", []),
        _rec("https://samsclub.com/cp/A/1", "ok", []),  # dup of above (www+case)
        _rec("https://www.samsclub.com/browse/g/2", "ok", []),
        _rec("https://www.samsclub.com/ip/p/3", "ok", []),
        _rec("https://www.samsclub.com/", "ok", []),  # hub
    ]
    total, parts = SR.scan_breakdown(records)
    assert total == 4  # dup collapsed
    assert parts == "1 /cp/, 1 /browse/, 1 /ip/, 1 hub"  # ordered, only non-zero


# ── rollup + summary (with product-photo noise that must be filtered) ─────────
def _rec(url, status, rows):
    return {"url": url, "status": status, "rows": rows}


def _row(asset_url, verdict="OLD pictogram", suggested=""):
    return {
        "asset_id": asset_url.split("/")[-1].split(".")[0],
        "asset_url": asset_url,
        "asset_kind": "jpg",
        "verdict": verdict,
        "suggested_new": suggested,
    }


def test_rollup_groups_by_asset_and_drops_products():
    dam = "https://i5.samsclubimages.com/dfw/5a870ffe-x/k2-_fuel.v1.jpg"
    asr = "https://i5.samsclubimages.com/asr/prod.hash.jpeg"  # product noise
    records = [
        _rec("https://samsclub.com/cp/a/1", "ok", [_row(dam), _row(asr)]),
        _rec("https://www.samsclub.com/cp/A/1", "ok", [_row(dam)]),  # same page, www+case
        _rec("https://www.samsclub.com/cp/b/2", "ok", [_row(dam)]),
        _rec("https://www.samsclub.com/cp/dead/3", "notfound", []),
    ]
    agg = SR.rollup(records)
    assert len(agg) == 1  # product photo dropped; one DAM asset
    assert agg[0]["page_count"] == 2  # /cp/a/1 (www+non-www) collapses to 1, + /cp/b/2
    s = SR.summarize(records)
    assert s["pages_scanned"] == 3  # a, b, dead (www/non-www a merged)
    assert s["pages_notfound"] == 1
    assert s["pages_with_old"] == 2


def test_rollup_drops_owner_confirmed_false_positives():
    # An owner-confirmed false-positive asset id must be filtered by rollup so the
    # reports self-heal without a re-scan (id embedded in the k2 filename).
    fp = "e91f0ab2-fc5a-4396-9a2c-a4858cfde5d7"
    good = "https://i5.samsclubimages.com/dfw/5a870ffe-x/k2-_fuel.v1.jpg"
    bad = f"https://i5.walmartimages.com/dfw/9fa19e5c-f0/k2-_{fp}.v1.jpg"
    records = [
        _rec("https://www.samsclub.com/cp/a/1", "ok", [_row(good), _row(bad)]),
        _rec("https://www.samsclub.com/browse/printers/2", "ok", [_row(bad)]),
    ]
    agg = SR.rollup(records)
    ids = {a["asset_id"] for a in agg}
    assert good.split("/")[-1].split(".")[0] in ids  # genuine asset kept
    assert not any(fp in a["asset_id"] or fp in a["asset_url"] for a in agg)  # FP gone


def test_rollup_excludes_current_brand_new_blue_assets():
    # Regression: rollup must count only genuinely-OLD art. A MIXED / current-brand
    # (new-blue) asset — e.g. the SVG that sits on ~every /ip/ product page — has
    # is_old=False and must NOT be reported as a finding (it inflated /ip/ to 98/100).
    dam_old = "https://i5.samsclubimages.com/dfw/aa/k2-_old-fuel.v1.svg"
    dam_new = "https://i5.samsclubimages.com/dfw/bb/k2-_new-brand.v1.svg"

    def row(url, is_old):
        return {
            "asset_id": url.split("/")[-1].split(".")[0],
            "asset_url": url,
            "asset_kind": "svg",
            "is_flat": True,
            "is_old": is_old,
            "verdict": "OLD pictogram" if is_old else "MIXED — review",
        }

    records = [
        _rec("https://www.samsclub.com/ip/prod/1", "ok", [row(dam_new, False)]),
        _rec("https://www.samsclub.com/ip/prod/2", "ok", [row(dam_new, False)]),
        _rec("https://www.samsclub.com/cp/a/1", "ok", [row(dam_old, True)]),
    ]
    agg = SR.rollup(records)
    ids = {a["asset_id"] for a in agg}
    assert any("old-fuel" in i for i in ids)  # genuine old asset kept
    assert not any("new-brand" in i for i in ids)  # current-brand new-blue asset dropped
    assert len(agg) == 1


def test_rollup_keeps_rows_missing_is_old_flag():
    # Back-compat: older checkpoints have no is_old key -> keep (never silently drop).
    dam = "https://i5.samsclubimages.com/dfw/aa/k2-_fuel.v1.jpg"
    records = [_rec("https://www.samsclub.com/cp/a/1", "ok", [_row(dam)])]
    assert len(SR.rollup(records)) == 1


# ── sweep × fix-list crosswalk (merge) ────────────────────────────────
def test_pages_with_pictograms_inverts_rollup():
    dam1 = "https://i5.samsclubimages.com/dfw/aa/k2-_fuel.v1.jpg"
    dam2 = "https://i5.samsclubimages.com/dfw/bb/k2-_wallet.v1.jpg"
    records = [
        _rec("https://www.samsclub.com/cp/a/1", "ok", [_row(dam1), _row(dam2)]),
        _rec("https://www.samsclub.com/cp/b/2", "ok", [_row(dam1)]),
    ]
    pv = SR.pages_with_pictograms(records)
    assert set(pv) == {"https://www.samsclub.com/cp/a/1", "https://www.samsclub.com/cp/b/2"}
    assert pv["https://www.samsclub.com/cp/a/1"]["asset_count"] == 2
    assert pv["https://www.samsclub.com/cp/b/2"]["asset_count"] == 1


def test_suggested_priority_mirrors_traffic_tiers():
    assert MG.suggested_priority(150_000, 1) == "P0"
    assert MG.suggested_priority(30_000, 1) == "P1"
    assert MG.suggested_priority(0, 12) == "P1"  # heavy pictogram load, no traffic data
    assert MG.suggested_priority(1_000, 1) == "P2"
    assert MG.suggested_priority(0, 6) == "P2"  # moderate occurrence count
    assert MG.suggested_priority(0, 1) == "P3"


def test_app_priority_floors_at_member_visibility():
    # Member/app pages CATP can't measure must never fall below P1, so a blind
    # "0 visits" can't bury a high-visibility surface like /account.
    assert MG.app_priority(1) == "P1"
    assert MG.app_priority(5) == "P1"
    assert MG.app_priority(12) == "P0"  # heavy pictogram load bumps to P0


def test_crosswalk_routes_pages_without_page_id_into_net_new_as_untracked():
    # /account and /buy-it-again have no /cp/<id> => not measurable in CATP.
    # They stay in net_new (one consolidated section) flagged untracked.
    sweep_pages = {
        "https://www.samsclub.com/account": {"asset_count": 5, "occurrences": 9, "assets": ["a"]},
        "https://www.samsclub.com/buy-it-again": {
            "asset_count": 1,
            "occurrences": 1,
            "assets": ["b"],
        },
        "https://www.samsclub.com/cp/real/123": {
            "asset_count": 1,
            "occurrences": 1,
            "assets": ["c"],
        },
    }
    cw = MG.crosswalk(sweep_pages, curated={}, visits={})
    assert "app_pages" not in cw  # consolidated — no separate bucket
    net_new_urls = {r["url"] for r in cw["net_new"]}
    assert net_new_urls == {
        "https://www.samsclub.com/account",
        "https://www.samsclub.com/buy-it-again",
        "https://www.samsclub.com/cp/real/123",
    }
    # app pages carry the untracked flag + member-visibility priority, visits 0
    account = next(r for r in cw["net_new"] if r["url"].endswith("/account"))
    assert account["untracked"] is True
    assert account["priority"] == "P1"
    assert account["visits"] == 0
    assert account["tier"] == "App page — not in CATP"


def test_net_new_sorts_by_priority_so_app_pages_not_buried():
    # A P1 app page (0 visits) must outrank a P2 /cp/ page that has real traffic,
    # so a traffic-blind 0 never sinks a high-visibility member surface — but it
    # sits *after* a same-tier P1 page that has proven traffic.
    sweep_pages = {
        "https://www.samsclub.com/account": {"asset_count": 1, "occurrences": 1, "assets": ["a"]},
        "https://www.samsclub.com/cp/small/2": {
            "asset_count": 1,
            "occurrences": 1,
            "assets": ["b"],
        },
        "https://www.samsclub.com/cp/big/3": {"asset_count": 1, "occurrences": 1, "assets": ["c"]},
        "https://www.samsclub.com/cp/mid/4": {"asset_count": 1, "occurrences": 1, "assets": ["d"]},
    }
    visits = {
        "2": {"cp_visits_90d": 1_000},  # P2
        "3": {"cp_visits_90d": 200_000},  # P0
        "4": {"cp_visits_90d": 30_000},
    }  # P1 (real traffic)
    order = [r["url"] for r in MG.crosswalk(sweep_pages, {}, visits)["net_new"]]
    assert order == [
        "https://www.samsclub.com/cp/big/3",  # P0 first
        "https://www.samsclub.com/cp/mid/4",  # P1 w/ proven traffic
        "https://www.samsclub.com/account",  # P1 app page (n/a) after it
        "https://www.samsclub.com/cp/small/2",  # P2 last
    ]


def test_crosswalk_splits_tracked_vs_net_new_and_enriches_traffic():
    sweep_pages = {
        "https://www.samsclub.com/cp/a/1": {
            "asset_count": 2,
            "occurrences": 2,
            "assets": ["x", "y"],
        },
        "https://www.samsclub.com/cp/b/2": {"asset_count": 1, "occurrences": 1, "assets": ["x"]},
    }
    curated = {
        "https://www.samsclub.com/cp/a/1": {
            "priority": "P0",
            "cp_visits_90d": "200000",
            "likely_template_family": "Fam",
        }
    }
    visits = {"2": {"cp_visits_90d": 30_000}}  # net-new page enriched by page-id lookup
    cw = MG.crosswalk(sweep_pages, curated, visits)
    assert [r["url"] for r in cw["tracked"]] == ["https://www.samsclub.com/cp/a/1"]
    assert cw["tracked"][0]["priority"] == "P0"
    assert len(cw["net_new"]) == 1
    nn = cw["net_new"][0]
    assert nn["url"].endswith("/cp/b/2")
    assert nn["visits"] == 30_000 and nn["priority"] == "P1"  # 30k -> P1 (suggested)
    assert cw["net_new_visits"] == 30_000


def test_crosswalk_routes_owner_excluded_pages_out_of_net_new():
    from crosswalk.excluded import EXCLUDED_URLS

    excluded_url = canonical_url(EXCLUDED_URLS[0])  # a real owner-excluded page
    sweep_pages = {
        excluded_url: {"asset_count": 1, "occurrences": 1, "assets": ["z"]},
        "https://www.samsclub.com/cp/brand-new/999": {
            "asset_count": 1,
            "occurrences": 1,
            "assets": ["z"],
        },
    }
    cw = MG.crosswalk(sweep_pages, curated={}, visits={})
    assert excluded_url in {r["url"] for r in cw["excluded"]}
    assert excluded_url not in {r["url"] for r in cw["net_new"]}  # never "add this"
    assert "https://www.samsclub.com/cp/brand-new/999" in {r["url"] for r in cw["net_new"]}


# ── Excel/CSV export payload ───────────────────────────────────────
def test_export_payload_has_one_sheet_per_bucket_plus_assets():
    from crosswalk import crosswalk_export as EX

    cw = {
        "net_new": [
            {
                "url": "https://www.samsclub.com/cp/x/1",
                "priority": "P0",
                "visits": 5000,
                "tier": "Medium",
                "asset_count": 2,
                "family": "",
            }
        ],
        "tracked": [
            {
                "url": "https://www.samsclub.com/cp/y/2",
                "priority": "P1",
                "visits": 10,
                "tier": "Low",
                "asset_count": 1,
                "family": "Promo",
            }
        ],
        "excluded": [],
    }
    assets = [
        {
            "verdict": "OLD pictogram",
            "asset_id": "aid1",
            "asset_url": "http://a/1.png",
            "suggested_new": "New_A",
            "page_count": 2,
            "pages": ["/cp/x/1", "/cp/y/2"],
        }
    ]
    payload = EX.build_export_payload(cw, assets)
    names = [s["name"] for s in payload["sheets"]]
    assert names == ["Net-new to add", "Already tracked", "XFN escalations", "By asset"]
    # header row order is stable across the three page sheets
    assert payload["sheets"][0]["columns"][0] == "Priority"
    assert payload["sheets"][0]["columns"][4] == "CP Visits (90d)"
    # net-new row carries its data, slug is derived from the url
    row = payload["sheets"][0]["rows"][0]
    assert row[2] == "/cp/x/1" and row[4] == 5000
    # by-asset sheet joins the page list
    assert payload["sheets"][3]["rows"][0][5] == "/cp/x/1; /cp/y/2"


def test_export_payload_untracked_app_page_exports_na_not_zero():
    from crosswalk import crosswalk_export as EX

    cw = {
        "net_new": [
            {
                "url": "https://www.samsclub.com/account",
                "priority": "P1",
                "visits": 0,
                "tier": "App page — not in CATP",
                "asset_count": 5,
                "family": "",
                "untracked": True,
            }
        ],
        "tracked": [],
        "excluded": [],
    }
    payload = EX.build_export_payload(cw, [])
    row = payload["sheets"][0]["rows"][0]
    assert row[4] == "n/a"  # CP Visits column, not 0
    assert row[1] == "suggested"  # priority basis for net-new


def test_export_button_and_scripts_split_and_escape_json():
    from crosswalk import crosswalk_export as EX

    # A page slug containing </script> must not break out of the data island.
    cw = {
        "net_new": [
            {
                "url": "https://www.samsclub.com/cp/</script>/9",
                "priority": "P2",
                "visits": 1,
                "tier": "Low",
                "asset_count": 1,
                "family": "",
            }
        ],
        "tracked": [],
        "excluded": [],
    }
    payload = EX.build_export_payload(cw, [])
    # the button is self-contained (no payload) so it can live in the hero
    button = EX.export_button_html()
    assert 'id="export-xlsx"' in button and "Export to Excel" in button
    assert 'id="export-msg"' in button  # aria-live status travels with the button
    # the data + logic are a separate, invisible chunk for the body
    scripts = EX.export_scripts_html(payload)
    assert 'type="application/json"' in scripts
    # the </script> from the slug was neutralised to <\/script> so it can't
    # close the data island early
    island = scripts.split('type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "</script>" not in island
    assert "<\\/script>" in island
