"""Reward pill memory: cross-press stability for reward windows
(Pierre 2026-12-23, v0.1.3).

Pierre's v0.1.2 log: five Ctrl+F presses on ONE Ritual Favours
window priced 5/6/6/7/6 of the same 8 items — the animated fire
behind the window jitters slot detection per capture (detected
slot counts 165/178/171/173/177 on the identical window), so
each press's scan is a fresh lottery. Pill memory: a press
remembers its priced reward slots; the next press on the same
grid re-validates the ones it missed (own template, own
acceptance bar, remembered rect +- a few px) and merges the
survivors. Bought items and moved windows must NOT resurrect
pills.

Fixture: tests/fixtures/omen_favours_clean.png — Pierre's real
Favours window (1720x720), 7 priceable items. The merge-level
recovery test simulates a press whose raw scan missed the Omen
of Resurgence by removing its fresh slot before the merge —
exactly the state merge_memory_slots sees on such a press.

Run:  python -m pytest tests/test_pill_memory.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import stash_scan as ss  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

FIXTURE = (Path(__file__).resolve().parent / "fixtures"
           / "omen_favours_clean.png")
EXPECTED = {"Beetlebite", "Atsak's Sight", "Gloamgown",
            "Liminal Coil", "Rondel de Ezo", "Innsmouth",
            "Omen of Resurgence"}

_CACHE = {}


def _fixture():
    """Templates + pass-1 scan of the fixture, computed once."""
    if _CACHE:
        return _CACHE
    manifest = ss._load_manifest()
    names, matrix, coarse, metas = ss.load_templates_with_meta(
        manifest)
    img = Image.open(FIXTURE).convert("RGB")
    res = ss.scan_reward_window(
        img, names, matrix, lambda n: 1.0, coarse=coarse,
        template_meta=metas, time_budget=60.0, hard_cap=120.0)
    assert {m["name"] for m in res["matches"]} == EXPECTED, (
        "fixture pass 1 must price all 7 (precondition): "
        f"{sorted(m['name'] for m in res['matches'])}")
    _CACHE.update(img=img, names=names, matrix=matrix,
                  coarse=coarse, metas=metas, res1=res,
                  memory=res["memory"])
    return _CACHE


def _scan(fx, img, memory=None):
    return ss.scan_reward_window(
        img, fx["names"], fx["matrix"], lambda n: 1.0,
        coarse=fx["coarse"], template_meta=fx["metas"],
        time_budget=60.0, memory=memory, hard_cap=120.0)


# ----------------------------------------------------------------------
# Grid identity (pure, synthetic slot sets)
# ----------------------------------------------------------------------

def _slots(*rects):
    return [{"rect": r, "name": "x", "unit_value": 1.0}
            for r in rects]


def _mem(*rects):
    return [{"name": "x", "rect": r, "unique": False,
             "score": 0.9, "unit_value": 1.0} for r in rects]


def test_same_reward_grid_rules():
    grid = [(100, 100, 72, 72), (172, 100, 72, 72),
            (100, 172, 72, 72), (172, 172, 72, 72)]
    # Same grid (subset of it) -> same window.
    assert ss.same_reward_grid(_slots(*grid), _mem(*grid))
    assert ss.same_reward_grid(_slots(*grid[:2]), _mem(*grid))
    # A different window across the screen -> not the same grid.
    far = [(r[0] + 1500, r[1] + 800, r[2], r[3]) for r in grid]
    assert not ss.same_reward_grid(_slots(*far), _mem(*grid))
    # Too few fresh slots to establish a grid -> doubt -> False.
    assert not ss.same_reward_grid(_slots(*grid[:1]),
                                   _mem(*grid))
    assert not ss.same_reward_grid([], _mem(*grid))
    assert not ss.same_reward_grid(_slots(*grid), [])
    assert not ss.same_reward_grid(_slots(*grid), None)
    # A different cell scale is a different window geometry.
    big = [(100, 100, 145, 145), (245, 100, 145, 145)]
    assert not ss.same_reward_grid(_slots(*big), _mem(*grid))
    print("same_reward_grid rules PASS")


# ----------------------------------------------------------------------
# Merge / revalidation on the real fixture
# ----------------------------------------------------------------------

def test_merge_recovers_missed_item_at_current_price():
    fx = _fixture()
    img, memory = fx["img"], fx["memory"]
    omen = next(e for e in memory
                if e["name"] == "Omen of Resurgence")
    # Simulate the flicker press: the fresh scan priced every
    # item EXCEPT the omen (its slot is removed from the fresh
    # set — the state merge_memory_slots sees on such a press).
    fresh = [s for s in fx["res1"]["slots"]
             if s["name"] != "Omen of Resurgence"]
    assert len(fresh) == len(memory) - 1
    prices = lambda n: 2.5 if n == "Omen of Resurgence" else 1.0  # noqa: E731
    kept, dropped = ss.merge_memory_slots(
        img, fresh, memory, fx["names"], fx["matrix"], prices,
        template_meta=fx["metas"])
    assert dropped == 0, (kept, dropped)
    assert len(kept) == 1, kept
    slot = kept[0]
    assert slot["name"] == "Omen of Resurgence"
    assert slot["memory"] is True
    # Priced at the CURRENT lookup (2.5), not the remembered 1.0.
    assert slot["unit_value"] == 2.5 and slot["total"] == 2.5
    # Rect restored at (within a few px of) the remembered one.
    assert abs(slot["rect"][0] - omen["rect"][0]) <= 4
    assert abs(slot["rect"][1] - omen["rect"][1]) <= 4
    assert slot["score"] >= 0.75, slot
    print("merge recovery PASS")


def test_merge_drops_wrong_empty_and_unknown():
    fx = _fixture()
    img = fx["img"]
    bogus = [
        # A different item's name at the omen's rect: the omen
        # icon must not validate as a Chaos Orb.
        {"name": "Chaos Orb", "rect": (424, 494, 36, 36),
         "unique": False, "score": 0.9, "unit_value": 1.0},
        # A name the icon DB does not know.
        {"name": "No Such Item XYZ", "rect": (424, 494, 36, 36),
         "unique": False, "score": 0.9, "unit_value": 1.0},
        # A real name over bare dark background (no item there):
        # occupancy fails before scoring.
        {"name": "Omen of Resurgence", "rect": (60, 60, 36, 36),
         "unique": False, "score": 0.9, "unit_value": 1.0},
    ]
    kept, dropped = ss.merge_memory_slots(
        img, [], bogus, fx["names"], fx["matrix"],
        lambda n: 1.0, template_meta=fx["metas"])
    assert kept == [] and dropped == 3, (kept, dropped)
    print("merge drops PASS")


# ----------------------------------------------------------------------
# Full two-pass scans
# ----------------------------------------------------------------------

def test_two_pass_identical_press_no_duplicates():
    fx = _fixture()
    res2 = _scan(fx, fx["img"], memory=fx["memory"])
    assert {m["name"] for m in res2["matches"]} == EXPECTED
    # Everything refreshed by the fresh scan itself: nothing
    # kept, nothing dropped, no duplicate slots.
    assert res2["memory_stats"] == (0, 0, len(EXPECTED)), \
        res2["memory_stats"]
    assert len(res2["slots"]) == len(fx["res1"]["slots"])
    assert len(res2["memory"]) == len(EXPECTED)
    print("two-pass identical PASS")


def test_two_pass_bought_item_not_resurrected():
    fx = _fixture()
    img = fx["img"].copy()
    omen = next(e for e in fx["memory"]
                if e["name"] == "Omen of Resurgence")
    # Paint the omen's cell with the grid's own navy (sampled
    # from an empty detected slot): the item was bought.
    slots = ss.detect_slots(img, ss.REWARD_REGION,
                            (72.0, 72.0, 72.0, 72.0),
                            include_unsnapped=True)
    occ = [s["rect"] for s in fx["res1"]["slots"]]
    empty = next((int(s[0]), int(s[1]), int(s[2]), int(s[3]))
                 for s in slots
                 if not any(ss._rect_overlap(
                     (int(s[0]), int(s[1]), int(s[2]), int(s[3])),
                     o) > 0.3 for o in occ))
    navy = img.getpixel((empty[0] + empty[2] // 2,
                         empty[1] + empty[3] // 2))
    d = ImageDraw.Draw(img)
    x, y, w, h = omen["rect"]
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=navy)
    raw = _scan(fx, img)
    assert "Omen of Resurgence" not in {
        m["name"] for m in raw["matches"]}, "precondition: raw " \
        "scan must miss the bought omen"
    res = _scan(fx, img, memory=fx["memory"])
    kept, dropped, _fresh = res["memory_stats"]
    assert "Omen of Resurgence" not in {
        m["name"] for m in res["matches"]}
    assert kept == 0 and dropped >= 1, res["memory_stats"]
    assert "Omen of Resurgence" not in {
        e["name"] for e in res["memory"]}
    print("two-pass bought-item PASS")


def test_two_pass_window_moved_no_stale_pills():
    fx = _fixture()
    base = fx["img"]
    moved = Image.new("RGB", (base.width + 60, base.height),
                      (18, 16, 14))
    moved.paste(base, (40, 0))
    raw = _scan(fx, moved)
    assert {m["name"] for m in raw["matches"]} == EXPECTED, (
        "precondition: raw scan reads the moved window")
    res = _scan(fx, moved, memory=fx["memory"])
    kept, _dropped, _fresh = res["memory_stats"]
    # Memory (old rects, 40px off — outside the +-4px offset
    # search) must contribute nothing: the merged result is the
    # raw result, rect for rect.
    assert kept == 0, res["memory_stats"]
    assert [s["rect"] for s in res["slots"]] == \
        [s["rect"] for s in raw["slots"]]
    assert {m["name"] for m in res["matches"]} == EXPECTED
    print("two-pass window-moved PASS")


def test_merge_recovers_shifted_multicell_unique():
    """v0.1.4: a multi-cell unique whose detected rect MOVED
    between presses (Pierre 2026-12-23 live: Rampart Raptor
    (844,354,145,292) then (854,365,131,264) — the winning
    geometry changed) must still re-validate when the fresh
    scan misses it. The tight +-4px (1440p) search could never
    reach a +10px shift; the wide multi-cell search can. The
    fixture is half-scale, so the shift here is +5px/1440p-eq
    +10px, and the remembered rect is also slightly smaller,
    like the live one."""
    fx = _fixture()
    img = fx["img"]
    gown = next(e for e in fx["memory"] if e["name"] == "Gloamgown")
    x, y, w, h = gown["rect"]
    shifted = dict(gown)
    shifted["rect"] = (x + 5, y + 5, int(w * 0.92), int(h * 0.92))
    memory = [shifted if e["name"] == "Gloamgown" else e
              for e in fx["memory"]]
    fresh = [s for s in fx["res1"]["slots"]
             if s["name"] != "Gloamgown"]
    kept, dropped = ss.merge_memory_slots(
        img, fresh, memory, fx["names"], fx["matrix"],
        lambda n: 1.0, template_meta=fx["metas"])
    assert dropped == 0, (kept, dropped)
    assert [s["name"] for s in kept] == ["Gloamgown"], kept
    assert kept[0]["memory"] is True
    print("merge shifted multicell PASS")


def test_reward_scan_hard_cap_bounds_time():
    """v0.1.4: the between-geometry time budget could never
    fire when ONE geometry's scan cost 14-21s (Pierre's 29s
    press). A blown hard cap must skip the expensive stages
    inside the scan and return partial results fast."""
    import time
    fx = _fixture()
    t0 = time.monotonic()
    res = ss.scan_reward_window(
        fx["img"], fx["names"], fx["matrix"], lambda n: 1.0,
        coarse=fx["coarse"], template_meta=fx["metas"],
        time_budget=4.0, hard_cap=0.05)
    elapsed = time.monotonic() - t0
    assert elapsed < 5.0, elapsed
    assert isinstance(res["matches"], list)
    # The fixture's items are (almost) all uniques, which the
    # skipped unique passes find — a capped scan prices fewer.
    assert len(res["matches"]) < len(EXPECTED), res["matches"]
    print(f"hard cap PASS ({elapsed:.2f}s, "
          f"{len(res['matches'])} matches)")


if __name__ == "__main__":
    test_same_reward_grid_rules()
    test_merge_recovers_missed_item_at_current_price()
    test_merge_drops_wrong_empty_and_unknown()
    test_two_pass_identical_press_no_duplicates()
    test_two_pass_bought_item_not_resurrected()
    test_two_pass_window_moved_no_stale_pills()
    test_merge_recovers_shifted_multicell_unique()
    test_reward_scan_hard_cap_bounds_time()
