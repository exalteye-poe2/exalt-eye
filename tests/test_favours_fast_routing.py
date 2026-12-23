"""Fast routing for Ritual Favours misclassified as stash
(2026-12-23): the doomed stash pass burned ~5s before the
reward retry priced the window (13-16s per Ctrl+F in Pierre's
log). The speculative probe OCR already reads the Favours
window's FAVOURS / TRIBUTE header — when it did, the reward
pass runs FIRST and is kept only if its result is a plausible
inset window (reward_first_plausible); anything else falls
back to the normal stash pass on the same screenshot.

Signal evidence (2026-12-23, tesseract — the weaker engine —
on the probe's centered crops of Pierre's screenshots):
TRIBUTE read on 4/4 Favours scenes, FAVOUR on 3/4, and
neither word on Unique-tab / Essence-panel / other reward
scenes. Windows OCR on Pierre's machine is stronger.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import overlay  # noqa: E402

W, H = 3440, 1440
TRIBUTE_LINE = ("1,633 TRIBUTE", 1000, 260, 400, 30)
TITLE_LINE = ("FAVOURS", 1150, 150, 300, 34)


def grid(x0, y0, cols, rows, pitch=80):
    return [(x0 + c * pitch, y0 + r * 90, 70, 68)
            for r in range(rows) for c in range(cols)]


# ------------------------------------------------ pure signal

def test_header_detected_in_zone():
    assert overlay.favours_header_detected([TRIBUTE_LINE], W, H)
    assert overlay.favours_header_detected([TITLE_LINE], W, H)
    # Garbled title still routes via the Tribute bar.
    assert overlay.favours_header_detected(
        [("Fo", 900, 150, 100, 30), TRIBUTE_LINE], W, H)


def test_header_rejected_outside_zone_or_text():
    # Same words, wrong place (world text low / far right).
    assert not overlay.favours_header_detected(
        [("1,633 TRIBUTE", 1000, 1200, 400, 30)], W, H)
    assert not overlay.favours_header_detected(
        [("TRIBUTE", 2900, 200, 300, 30)], W, H)
    # No header words at all.
    assert not overlay.favours_header_detected(
        [("STASH", 100, 60, 200, 30), ("Currency", 500, 300,
                                        200, 24)], W, H)
    assert not overlay.favours_header_detected([], W, H)
    assert not overlay.favours_header_detected(None, W, H)
    assert not overlay.favours_header_detected(
        [("TRIBUTE",)], W, H)  # malformed line: skipped


def test_reward_first_plausible_rules():
    inset = ([(900, 400, "0.82 ex", "#b8ab90"),
              (1050, 470, "★ 8.0 ex", "#ffd75e"),
              (900, 680, "0.82 ex", "#b8ab90"),
              (2600, 800, "4.2 chaos", "#ffffff")],  # inventory
             [], [], "Screen scan", "")
    assert overlay.reward_first_plausible([inset], 6, W)
    # A flush-left pill = a real tab priced by the reward pass.
    flush = ([(80, 300, "1.0 ex", "#ffffff")] + inset[0],
             [], [], "Screen scan", "")
    assert not overlay.reward_first_plausible([flush], 6, W)
    # Sparse result: never enough to skip the stash pass.
    assert not overlay.reward_first_plausible([inset], 2, W)
    assert not overlay.reward_first_plausible([inset], 0, W)
    assert not overlay.reward_first_plausible([], 6, W)
    # Inventory-only draw: no window pill at all.
    inv_only = ([(2600, 800, "4.2 chaos", "#ffffff")],
                [], [], "Screen scan", "")
    assert not overlay.reward_first_plausible([inv_only], 4, W)


def test_probe_records_raw_ocr_lines():
    """_left_panel_printed_matches must stash the RAW lines
    (the header never matches an item name, so it only exists
    there) for the routing check."""
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov._name_index = (1, {})
    ninja = types.SimpleNamespace(fetched_at=1, categories={})
    canned = [TRIBUTE_LINE, ("Some Item", 500, 400, 200, 24)]
    orig = overlay.ocr_left_panel_retry_lines
    try:
        overlay.ocr_left_panel_retry_lines = \
            lambda img, ocr_fn=None, variant="threshold": list(canned)
        img = types.SimpleNamespace(width=W, height=H)
        ov._left_panel_printed_matches(img, ninja)
    finally:
        overlay.ocr_left_panel_retry_lines = orig
    assert TRIBUTE_LINE in ov._probe_ocr_lines
    assert overlay.favours_header_detected(
        ov._probe_ocr_lines, W, H)


# ------------------------------------------------ worker flow

def _make_ov():
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov.show = lambda *a, **k: None
    ov._scanning = ov._stash_scanning = True
    ov.ninja = types.SimpleNamespace(
        prices=lambda: types.SimpleNamespace(fetched_at=1,
                                             categories={}))
    ov._name_index = None
    ov.labels = types.SimpleNamespace(pill_rects=[])
    return ov


def _run_worker(ov, probe_slots, title_lines, reward, stash):
    img = types.SimpleNamespace(width=W, height=H)
    orig = (overlay.capture_screen, overlay.detect_slots,
            overlay.detect_inventory_slots)
    drawn = []
    try:
        overlay.capture_screen = lambda: img
        overlay.detect_slots = lambda i, *a, **k: \
            probe_slots if not a else []
        overlay.detect_inventory_slots = lambda i: [(0, 0, 1, 1)]

        def _printed(i, n):
            ov._probe_ocr_lines = list(title_lines)
            return []

        ov._left_panel_printed_matches = _printed
        ov._scan_worker = reward
        ov._stash_worker = stash
        ov._show_scan_results = lambda *a: drawn.append(a)
        ov._smart_worker()
    finally:
        (overlay.capture_screen, overlay.detect_slots,
         overlay.detect_inventory_slots) = orig
    return drawn


def _stash_ok(calls):
    def stash(i, s=None, report_empty=True, inventory_only=False,
              min_matches=1):
        calls.append("stash")
        return 10
    return stash


def test_favours_routes_reward_first_and_skips_stash():
    """(a) Favours-like scene (dense scenery probe -> 'stash'
    class, header in probe OCR): reward pass runs first, its
    inset result is kept, the stash pass never runs."""
    ov = _make_ov()
    calls = []

    def reward(i, report_empty=True, min_matches=1, ocr_matches=None):
        calls.append("reward")
        ov._pending_scan_results.append((
            [(900, 400, "0.82 ex", "#b8ab90"),
             (1050, 470, "★ 8.0 ex", "#ffd75e"),
             (900, 680, "0.82 ex", "#b8ab90"),
             (2600, 800, "4.2 chaos", "#ffffff")],
            [], [], "Screen scan", ""))
        return 6

    ov._last_stash_priced = 10
    drawn = _run_worker(ov, grid(60, 200, 6, 5), [TRIBUTE_LINE],
                        reward, _stash_ok(calls))
    assert calls == ["reward"], calls
    assert drawn and drawn[-1][3] == "Screen scan", drawn


def test_sparse_real_tab_still_stash_first():
    """(b) Sparse REAL stash tab, no Favours header in the
    probe OCR: today's routing is untouched — stash pass only,
    tab priced by it."""
    ov = _make_ov()
    calls = []

    def reward(i, report_empty=True, min_matches=1, ocr_matches=None):
        calls.append("reward")
        return 6

    def stash(i, s=None, report_empty=True, inventory_only=False,
              min_matches=1):
        calls.append("stash")
        ov._last_stash_priced = 3
        ov._pending_scan_results.append((
            [(100, 300, "1.0 ex", "#ffffff")], [], [],
            "Stash scan", ""))
        return 3

    drawn = _run_worker(ov, grid(60, 200, 2, 2), [], reward, stash)
    assert calls == ["stash"], calls
    assert drawn and drawn[-1][3] == "Stash scan", drawn


def test_reward_first_implausible_falls_back_to_stash():
    """(b/c) Header fired but the reward result is a real tab
    (flush-left pill) or too sparse: the pending reward draw is
    discarded and the stash pass prices the tab on the same
    screenshot."""
    # Flush-left pill in the reward draw -> not a window.
    ov = _make_ov()
    calls = []

    def reward_flush(i, report_empty=True, min_matches=1,
                     ocr_matches=None):
        calls.append("reward")
        ov._pending_scan_results.append((
            [(80, 300, "1.0 ex", "#ffffff"),
             (900, 400, "0.82 ex", "#b8ab90"),
             (1050, 470, "★ 8.0 ex", "#ffd75e")],
            [], [], "Screen scan", ""))
        return 5

    def stash(i, s=None, report_empty=True, inventory_only=False,
              min_matches=1):
        calls.append("stash")
        ov._last_stash_priced = 9
        ov._pending_scan_results.append((
            [(100, 300, "1.0 ex", "#ffffff")], [], [],
            "Stash scan", ""))
        return 9

    drawn = _run_worker(ov, grid(60, 200, 6, 5), [TRIBUTE_LINE],
                        reward_flush, stash)
    assert calls == ["reward", "stash"], calls
    assert drawn and drawn[-1][3] == "Stash scan", drawn

    # Sparse reward result (1 match, no draw) -> fallback too.
    ov = _make_ov()
    calls = []

    def reward_sparse(i, report_empty=True, min_matches=1,
                      ocr_matches=None):
        calls.append("reward")
        return 1

    drawn = _run_worker(ov, grid(60, 200, 6, 5), [TRIBUTE_LINE],
                        reward_sparse, stash)
    assert calls == ["reward", "stash"], calls
    assert drawn and drawn[-1][3] == "Stash scan", drawn


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
