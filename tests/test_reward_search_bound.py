"""Region bounding for reward scans (Pierre 2026-12-24).

Pierre: "if the background is the problem, why can't it only
capture the reward window and the inventory and forget about
the rest?" The capture stays one full-frame grab per press
(GGG boundary), and slot detection stays full-region (cheap;
it is how the grid is found) — but once one geometry's matches
chain into a confident grid, scan_reward_window derives a
search bound (reward_search_region: the winning cluster's
bounding box grown by one cell pitch) and later geometries
trial only slots inside it, plus the inventory panel's
detected slots (slot_in_search_bound keep-rects). Scenery
slots — the build9 log's ghost slots at (65,761), (88,712),
(138,751), (1990,361) around a Favours window at ~x845-1700,
and the directly-accepted Eventide Petals scenery match at
(525,318) — are never trialed again, instead of being matched
first and dropped afterwards. With no confident cluster the
scan is exactly the old unbounded one (fallback).

This is NOT the content-scoping rejected the same day (see
test_reward_unique_scope_guard.py): nothing inside the grid
changes — no emptiness/proximity gates — the bound only cuts
the area OUTSIDE the grid the first geometry already read.

Run:  python -m pytest tests/test_reward_search_bound.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import stash_scan as ss  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PITCH = 72.0  # Favours cell pitch at 1440p


def _slot(x, y, w, h, name="Item", total=1.0):
    return {"rect": (x, y, w, h), "name": name,
            "unit_value": total, "total": total, "count": 1,
            "score": 0.9}


def _centre(rect):
    return rect[0] + rect[2] / 2, rect[1] + rect[3] / 2


# Pierre's live build9 press-1 geometry (3440x1440, pitch 72):
# three grid items read by geometry 0, plus the scenery match.
_GRID = [_slot(844, 421, 145, 145, "Leer Cast"),
         _slot(890, 555, 66, 264, "Tangletongue"),
         _slot(982, 360, 145, 292, "Nightfall")]
_SCENERY = _slot(525, 318, 72, 72, "Eventide Petals")


def test_region_excludes_scenery_slot():
    # The scenery slot's rect sits 247px (3.4 cell pitches,
    # edge to edge) left of the grid — it must not chain into
    # the cluster, and its centre must fall outside the bound,
    # while every grid slot's centre falls inside.
    region = ss.reward_search_region(_GRID + [_SCENERY], PITCH)
    assert region is not None
    for s in _GRID:
        assert ss.slot_in_search_bound(s["rect"], region), s
    assert not ss.slot_in_search_bound(_SCENERY["rect"], region)


def test_edge_straddling_multicell_kept():
    # A 2-wide item whose body crosses the cluster bbox edge
    # but whose centre is within the +1 pitch growth is kept
    # (the centre rule, same as the stash-union grid test);
    # a slot centred two pitches past the growth is not.
    region = ss.reward_search_region(_GRID, PITCH)
    assert region is not None
    straddle = (700, 421, 145, 145)  # centre x=772.5, bound x0=772
    assert ss.slot_in_search_bound(straddle, region)
    far = (500, 421, 145, 145)       # centre x=572.5, ~2.8 pitches out
    assert not ss.slot_in_search_bound(far, region)
    # One full cell left of the cluster bbox (inside growth).
    cell = (844 - 72, 421, 72, 72)
    assert ss.slot_in_search_bound(cell, region)


def test_no_confident_cluster_no_region():
    # Fewer than 3 slots can never be a grid.
    assert ss.reward_search_region(_GRID[:2], PITCH) is None
    assert ss.reward_search_region([], PITCH) is None
    # Three slots scattered across the screen: no cluster
    # reaches 3, so no bound (fallback to the unbounded scan).
    far = [_slot(0, 0, 72, 72), _slot(1500, 0, 72, 72),
           _slot(3000, 0, 72, 72)]
    assert ss.reward_search_region(far, PITCH) is None
    # A 2+1 split: the biggest cluster has 2 — not a grid.
    split = [_slot(844, 421, 145, 145), _slot(990, 421, 145, 145),
             _slot(525, 318, 72, 72)]
    assert ss.reward_search_region(split, PITCH) is None
    # Degenerate pitch never bounds.
    assert ss.reward_search_region(_GRID, 0) is None


def test_bound_filter_keep_rects_and_none():
    region = ss.reward_search_region(_GRID, PITCH)
    # No bound at all: everything is trialed (the fallback).
    assert ss.slot_in_search_bound((0, 0, 10, 10), None)
    # A slot centred inside a keep-rect survives outside the
    # bound (the inventory panel rides alongside).
    inv = [(2550, 786, 846, 352)]
    assert ss.slot_in_search_bound((2600, 800, 70, 70), region,
                                   keep_rects=inv)
    # Outside bound and keep-rects: not trialed.
    assert not ss.slot_in_search_bound((100, 100, 70, 70), region,
                                       keep_rects=inv)


def _templates():
    manifest = ss._load_manifest()
    return ss.load_templates_with_meta(manifest)


def test_scenery_slot_never_trialed_in_scan():
    # The Empty Roar fixture frame (Pierre's build8 window at
    # native 3440x1440): a fallback geometry used to trial —
    # and accept — the Favours window's hourglass-lock header
    # button at (1574,289) as "Perfect Essence of Opulence",
    # ~6 cell pitches right of the grid (x 858-1137). With the
    # bound derived from geometry 0's grid, no later geometry
    # may trial a slot anywhere near it, and it must not be
    # in the result; the grid's own items are unchanged.
    names, matrix, coarse, metas = _templates()
    img = Image.open(FIXTURES / "empty_roar_favours.jpg") \
        .convert("RGB")
    trialed = []
    orig = ss.scan_slots

    def rec(im, slots, *a, **kw):
        trialed.append([tuple(s) for s in slots])
        return orig(im, slots, *a, **kw)

    ss.scan_slots = rec
    try:
        res = ss.scan_reward_window(
            img, names, matrix, lambda n: 1.0, coarse=coarse,
            template_meta=metas, time_budget=60.0, hard_cap=120.0)
    finally:
        ss.scan_slots = orig
    assert len(trialed) >= 2, "need at least two geometries"
    hx, hy = 1574 + 35, 289 + 34  # the button's centre
    # Sanity: geometry 0 DID see slots near the button (the
    # scene really exercises out-of-bound detection).
    assert any(abs(s[0] + s[2] / 2 - hx) < 120
               and abs(s[1] + s[3] / 2 - hy) < 120
               for s in trialed[0]), \
        "geometry 0 should detect slots near the header button"
    # Geometries >= 1: nothing trialed near the button.
    for gi, slots in enumerate(trialed[1:], start=1):
        assert not any(abs(s[0] + s[2] / 2 - hx) < 120
                       and abs(s[1] + s[3] / 2 - hy) < 120
                       for s in slots), \
            f"geometry {gi} trialed a slot near the header button"
    found = {m["name"] for m in res["matches"]}
    assert "Perfect Essence of Opulence" not in found
    # The grid's asserted items survive; the shaft promotion
    # the container veto exists for stays out.
    assert {"Necromantle", "Redflare Conduit",
            "Wake of Destruction"} <= found
    assert "Belmund's Bane" not in found


def test_sparse_window_fallback_still_prices():
    # A window too sparse to form a cluster (<3 matched) gets
    # no bound and scans exactly as before: paint the omen
    # fixture down to a single multi-cell unique (the scope
    # guard's erasure approach) — it must still be priced.
    names, matrix, coarse, metas = _templates()
    img = Image.open(FIXTURES / "omen_favours_clean.png") \
        .convert("RGB")
    res1 = ss.scan_reward_window(
        img, names, matrix, lambda n: 1.0, coarse=coarse,
        template_meta=metas, time_budget=60.0, hard_cap=120.0)
    assert res1["unrecognized_rects"]
    ex, ey, ew, eh = res1["unrecognized_rects"][0]
    navy = img.getpixel((ex + ew // 2, ey + eh // 2))
    scene = img.copy()
    d = ImageDraw.Draw(scene)
    for s in res1["slots"]:
        if s["name"] == "Gloamgown":
            continue
        x, y, w, h = s["rect"]
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=navy)
    res = ss.scan_reward_window(
        scene, names, matrix, lambda n: 1.0, coarse=coarse,
        template_meta=metas, time_budget=60.0, hard_cap=120.0)
    found = {m["name"] for m in res["matches"]}
    assert "Gloamgown" in found, \
        f"lone unique lost under the bound fallback: {sorted(found)}"


def test_inventory_slots_survive_bound():
    # The inventory panel is priced alongside reward windows:
    # its detected slots pass the bound filter as keep-rects
    # even though they sit far right of any reward grid, and
    # the inventory pipeline itself (which never receives a
    # bound) still prices the panel on a real capture.
    names, matrix, coarse, metas = _templates()
    img = Image.open(FIXTURES / "stash_currency_3440.jpg") \
        .convert("RGB")
    inv = ss.detect_inventory_slots(img)
    assert len(inv) == 60, "fixture frame carries a full panel"
    region = ss.reward_search_region(_GRID, PITCH)
    assert region is not None
    for rect in inv:
        assert ss.slot_in_search_bound(rect, region, keep_rects=inv)
    res = ss.scan_inventory(img, names, matrix, lambda n: 1.0,
                            coarse=coarse, template_meta=metas)
    found = {m["name"] for m in res["matches"]}
    assert "Gemcutter's Prism" in found, \
        f"inventory pipeline changed: {sorted(found)}"


def _grid_cells(x0, y0, cols, rows, pitch=PITCH):
    """A full detected reward grid: every cell, occupied or
    not (detection reads the navy components whole — it is
    matching that is the per-press lottery, not detection)."""
    return [(x0 + pitch * c, y0 + pitch * r, pitch, pitch)
            for r in range(rows) for c in range(cols)]


# Pierre's live press 3 (2026-12-25, v0.1.5): geometry 0
# read only the window's top rows; the three matched rects
# below reproduce his bound exactly in shape (matched bbox
# y 423-771 -> matched-only bound y 351-843).
_TOP_MATCHED = [_slot(844, 423, 145, 145, "Lochtonial Caress"),
                _slot(851, 640, 131, 131, "Lochtonial Caress"),
                _slot(786, 555, 72, 72, "Omen of Bartering")]
_FULL_GRID = _grid_cells(772, 351, 8, 11)  # y 351-1143


def test_grid_region_covers_full_grid_below_top_matches():
    # The missed unique (Grip of Winter's rect, y 846) sat
    # 3px past the matched-only bound and could never be
    # trialed by later geometries. The detected grid covers
    # it, so the grid-extent bound must too.
    missed = (847, 846, 145, 145)
    old = ss.reward_search_region(_TOP_MATCHED, PITCH)
    assert old is not None
    assert not ss.slot_in_search_bound(missed, old)  # the bug
    region = ss.reward_grid_region(_TOP_MATCHED, _FULL_GRID,
                                   PITCH)
    assert region is not None
    assert ss.slot_in_search_bound(missed, region)
    # The whole grid is inside (bound = extent + 1 pitch).
    assert region[0] <= 772 and region[1] <= 351
    assert region[2] >= 772 + 8 * PITCH
    assert region[3] >= 351 + 11 * PITCH
    # Superset of the matched-only bound: everything it
    # kept, the grid region keeps.
    for s in _TOP_MATCHED:
        assert ss.slot_in_search_bound(s["rect"], region)


def test_grid_region_keeps_header_chrome_out():
    # Header chrome still drops with the grid extent: the
    # Opulence match on Pierre's press sat at (1562, 287),
    # ~6 pitches right of the grid and above its top —
    # centred outside the matched seed on both axes, its
    # own detected slot starts no chain, and the centre
    # test still drops the match. A slot directly above
    # the grid but a full chain-gap over its top row (the
    # header band) stays out the same way, even when it
    # was detected.
    detected = _FULL_GRID + [(1562, 287, 72, 72),
                             (916, 130, 72, 72)]
    region = ss.reward_grid_region(_TOP_MATCHED, detected,
                                   PITCH)
    assert region is not None
    assert not ss.slot_in_search_bound((1562, 287, 72, 72),
                                       region)
    assert not ss.slot_in_search_bound((916, 130, 72, 72),
                                       region)
    # The chrome detections did not stretch the extent:
    # same bound as the clean grid gives.
    assert region == ss.reward_grid_region(
        _TOP_MATCHED, _FULL_GRID, PITCH)
    # No confident cluster: no bound at all (the unbounded
    # fallback is untouched).
    assert ss.reward_grid_region(_TOP_MATCHED[:2], _FULL_GRID,
                                 PITCH) is None
    # Nothing detected to expand over: exactly the old bound.
    assert ss.reward_grid_region(_TOP_MATCHED, [], PITCH) == \
        ss.reward_search_region(_TOP_MATCHED, PITCH)


# ---------------------------------------------------------------------------
# Pierre's Bloodwood Favours press (2026-12-26, build 13):
# geometry 0 detected 267 slots — the real grid plus a dense
# field of fire/rock texture cells — and the grid-extent walk
# chained across the scenery: bound x 38-2245, y -29-1504 on
# a panel at ~x775-1640, y345-1065. Later geometries trialed
# the scenery, and a fire-texture 'Opportunity' (9.9 ex) took
# the best-pick star OUTSIDE the window (see the cluster test
# for its matched-set side). The extent derivation must stay
# at the panel no matter how chainable the scenery field is:
# a real grid's rows/columns are complete and its extent is
# mostly filled with detected cells; scenery strips are
# sparse runs and an escaped extent is mostly empty lattice.

_BLOODWOOD_MATCHED = [
    _slot(847, 351, 145, 218, "Prayers for Rain", 3.0),
    _slot(843, 564, 145, 145, "Amor Mandragora", 2.0),
    _slot(919, 711, 72, 292, "Dusk Vigil", 4.0),
    _slot(783, 898, 72, 145, "Opportunity", 9.9),      # real
    _slot(410, 691, 76, 155, "Opportunity", 9.9),      # scenery
    _slot(1619, 1144, 76, 155, "Opportunity", 9.9),    # scenery
    _slot(853, 858, 72, 72, "Arakaali's Gift", 5.0),
]
_BLOODWOOD_GRID = _grid_cells(775, 345, 12, 10)  # x775-1639 y345-1065


def _scenery_field():
    """A ~40%-dense field of cell-sized detections over the
    whole reward region (deterministic pattern), panel area
    excluded — animated fire/rock texture reads this way."""
    out = []
    gx0, gy0 = 775 - PITCH, 345 - PITCH
    gx1, gy1 = 775 + 12 * PITCH + PITCH, 345 + 10 * PITCH + PITCH
    for j in range(20):
        for i in range(32):
            if (i * 31 + j * 17) % 10 >= 4:
                continue
            x, y = 40 + PITCH * i + 31, 20 + PITCH * j + 17
            if gx0 <= x < gx1 and gy0 <= y < gy1:
                continue
            out.append((x, y, PITCH, PITCH))
    return out


def test_grid_region_scenery_field_cannot_drag_bound():
    region = ss.reward_grid_region(
        _BLOODWOOD_MATCHED, _BLOODWOOD_GRID + _scenery_field(),
        PITCH)
    assert region is not None
    # The bound stays at the panel: the logged escape ran
    # 5-10 pitches past the grid on EVERY side (x 38-2245,
    # y -29-1504); the fixed bound may carry a fringe strip
    # or two of offset-lattice scenery (~1 pitch past the
    # +1 pitch margin) but never walks away.
    assert region[0] >= 775 - 2.5 * PITCH
    assert region[1] >= 345 - 2.5 * PITCH
    assert region[2] <= 775 + 12 * PITCH + 2.5 * PITCH
    assert region[3] <= 345 + 10 * PITCH + 2.5 * PITCH
    # Both scenery matches fall outside the bound (the
    # out-of-bound drop in scan_reward_window removes them);
    # every real grid item stays inside.
    for s in _BLOODWOOD_MATCHED:
        inside = ss.slot_in_search_bound(s["rect"], region)
        if s["rect"][0] in (410, 1619):
            assert not inside, s
        else:
            assert inside, s


def test_grid_region_isolated_cells_do_not_extend():
    # Lone scenery cells within chaining distance of the
    # grid's edge — no lattice neighbours of their own — must
    # not stretch the extent: same bound as the clean grid.
    stray = [(775 - PITCH - 30, 345 + 3 * PITCH, PITCH, PITCH),
             (775 - PITCH - 30, 345 + 6 * PITCH, PITCH, PITCH),
             (900, 345 - PITCH - 30, PITCH, PITCH)]
    region = ss.reward_grid_region(
        _TOP_MATCHED, _FULL_GRID + stray, PITCH)
    assert region == ss.reward_grid_region(
        _TOP_MATCHED, _FULL_GRID, PITCH)
