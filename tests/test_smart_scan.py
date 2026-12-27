"""Smart Ctrl+F: classify stash vs reward/printed; Alt+F removed.

Pure logic; keyboard/tkinter stubbed, same pattern as other tests.
Run:  python -m pytest tests/test_smart_scan.py  (or plain python)
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

import overlay  # noqa: E402

W = 3440


def grid(x0, y0, cols, rows, pitch=80):
    return [(x0 + c * pitch, y0 + r * 90, 70, 68)
            for r in range(rows) for c in range(cols)]


def test_stash_signature():
    # Currency tab: slots flush left + inventory open.
    assert overlay.classify_smart_scan(
        grid(60, 200, 6, 5), True, W) == "stash"
    # Sparse special tab, still left + inventory.
    assert overlay.classify_smart_scan(
        grid(40, 300, 3, 2), True, W) == "stash"
    # Dense left grid even if inventory probe missed.
    assert overlay.classify_smart_scan(
        grid(50, 200, 4, 4), False, W) == "stash"


def test_reward_signature():
    # Ritual Favours: inset grid, no inventory.
    assert overlay.classify_smart_scan(
        grid(500, 300, 5, 4, pitch=72), False, W) == "reward"
    # Printed panel / trade / map: few or no navy slots.
    assert overlay.classify_smart_scan([], False, W) == "reward"
    # Flush-left + inventory open = sparse stash tab (Fragment
    # 2026-12-21), however few slots.
    assert overlay.classify_smart_scan(
        grid(60, 200, 2, 2), True, W) == "stash"
    # Left grid but no inventory and not dense: reward/printed.
    assert overlay.classify_smart_scan(
        grid(60, 200, 3, 3), False, W) == "reward"
    assert overlay.classify_smart_scan(None, True, W) == "reward"


def test_inventory_only_signature():
    # Pierre 2026-12-20: inventory open alone, stash probe 1-2
    # false slots, fixed-anchor inventory probe missed, generic
    # inventory slots found -> inventory fast path, no reward geos.
    assert overlay.classify_smart_scan(
        grid(60, 200, 1, 1), False, W, inventory_slots=10) == "inventory"
    assert overlay.classify_smart_scan(
        [], False, W, inventory_slots=3) == "inventory"
    # Flush-left slot + inventory: sparse-stash rule wins; the
    # stash worker still prices the inventory pass.
    assert overlay.classify_smart_scan(
        grid(60, 200, 2, 1), True, W, inventory_slots=0) == "stash"
    # Reward/vendor/trade window: >=3 stash-probe slots -> not inv.
    assert overlay.classify_smart_scan(
        grid(500, 300, 2, 2), False, W, inventory_slots=10) == "reward"
    # Nothing open: no inventory slots -> reward/printed.
    assert overlay.classify_smart_scan(
        grid(60, 200, 1, 1), False, W, inventory_slots=0) == "reward"
    assert overlay.classify_smart_scan(grid(60, 200, 6, 5),
                                       True, 0) == "reward"


def test_ctrl_f_only_smart_scan():
    ov = overlay.Overlay.__new__(overlay.Overlay)
    handlers = ov._action_handlers()
    assert handlers["hotkey_scan"] == ov.smart_scan
    assert "hotkey_stash_scan" not in handlers
    labels = dict(overlay.HOTKEY_ACTIONS)
    assert "Smart scan" in labels["hotkey_scan"]
    assert "hotkey_stash_scan" not in labels
    # Defaults unchanged for compatibility.
    assert overlay.HOTKEY_DEFAULTS["hotkey_scan"] == "ctrl+f"
    assert "hotkey_stash_scan" not in overlay.HOTKEY_DEFAULTS
    assert "hotkey_stash_scan" not in overlay.DEFAULT_CONFIG


def test_smart_worker_fallback_same_screenshot():
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov._scanning = ov._stash_scanning = True
    ov.show = lambda *a, **k: None
    img = types.SimpleNamespace(width=W, height=1440)
    orig = (overlay.capture_screen, overlay.detect_slots,
            overlay.detect_inventory_slots)
    calls = []
    try:
        overlay.capture_screen = lambda: img
        # Stash-looking probe, but stash pass finds nothing:
        # reward pass must run on the SAME img object.
        overlay.detect_slots = lambda i, *a, **k: grid(60, 200, 6, 5) if not a else []
        overlay.detect_inventory_slots = lambda i: [(0, 0, 1, 1)]
        ov._stash_worker = lambda i, s=None, report_empty=True, inventory_only=False, min_matches=1: \
            calls.append(("stash", i)) or False
        ov._scan_worker = lambda i, report_empty=True, min_matches=1, ocr_matches=None: \
            calls.append(("reward", i)) or True
        ov._smart_worker()
        assert [c[0] for c in calls] == ["stash", "reward"]
        assert all(c[1] is img for c in calls)
        assert ov._scanning is False and ov._stash_scanning is False
        # Reward-classified probe empty + plausible stash panel
        # slots (inside panel box, inventory probe missed):
        # stash fallback. Scenery-only slots must NOT (video
        # 81a4f854 false "Stash:" total on Runeshape).
        calls.clear()
        ov._scanning = ov._stash_scanning = True
        overlay.detect_slots = lambda i, *a, **k: grid(60, 200, 3, 2) if not a else []
        overlay.detect_inventory_slots = lambda i: []
        ov._scan_worker = lambda i, report_empty=True, min_matches=1, ocr_matches=None: \
            calls.append(("reward", i)) or False
        ov._stash_worker = lambda i, s=None, report_empty=True, inventory_only=False, min_matches=1: \
            calls.append(("stash", i)) or True
        ov._smart_worker()
        assert [c[0] for c in calls] == ["reward", "stash"]
        # Inventory only: 1 stash false slot + inventory slots ->
        # inventory_only stash worker, NO reward geometries.
        calls.clear()
        ov._scanning = ov._stash_scanning = True
        overlay.detect_slots = lambda i, *a, **k: \
            grid(60, 200, 1, 1) if not a else [(2573+c*70.5,786+r*70.5,70,68) for r in range(2) for c in range(5)]
        overlay.detect_inventory_slots = lambda i: []
        ov._stash_worker = lambda i, s=None, report_empty=True, \
            inventory_only=False, min_matches=1: calls.append(
                ("inventory" if inventory_only else "stash", i)) or True
        ov._scan_worker = lambda i, report_empty=True, min_matches=1, ocr_matches=None: \
            calls.append(("reward", i)) or True
        ov._smart_worker()
        assert [c[0] for c in calls] == ["inventory"], calls
    finally:
        (overlay.capture_screen, overlay.detect_slots,
         overlay.detect_inventory_slots) = orig



def test_sparse_first_pass_retries_other_mode():
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov.show = lambda *a, **k: None
    img = types.SimpleNamespace(width=W, height=1440)
    orig = (overlay.capture_screen, overlay.detect_slots,
            overlay.detect_inventory_slots)
    calls = []
    try:
        overlay.capture_screen = lambda: img
        overlay.detect_slots = lambda i, *a, **k: grid(60, 200, 6, 5) if not a else []
        overlay.detect_inventory_slots = lambda i: [(0, 0, 1, 1)]
        ov._scanning = ov._stash_scanning = True
        ov._stash_worker = lambda i, s=None, report_empty=True, inventory_only=False, min_matches=1: calls.append(("stash", min_matches)) or 1
        ov._scan_worker = lambda i, report_empty=True, min_matches=1, ocr_matches=None: calls.append(("reward", min_matches)) or 5
        ov._smart_worker()
        assert calls == [("stash", 1), ("reward", 3)], calls
        calls.clear(); ov._scanning = ov._stash_scanning = True
        ov._stash_worker = lambda i, s=None, report_empty=True, inventory_only=False, min_matches=1: calls.append(("stash", min_matches)) or 10
        ov._smart_worker()
        assert calls == [("stash", 1)], calls
        calls.clear(); ov._scanning = ov._stash_scanning = True
        overlay.detect_slots = lambda i, *a, **k: grid(500, 300, 3, 2) if not a else []
        overlay.detect_inventory_slots = lambda i: []
        ov._scan_worker = lambda i, report_empty=True, min_matches=1, ocr_matches=None: calls.append(("reward", min_matches)) or 2
        ov._stash_worker = lambda i, s=None, report_empty=True, inventory_only=False, min_matches=1: calls.append(("stash", min_matches)) or 1
        ov._smart_worker()
        assert calls == [("reward", 1), ("stash", 3)], calls
        calls.clear(); ov._scanning = ov._stash_scanning = True
        overlay.detect_slots = lambda i, *a, **k: grid(500, 300, 2, 1) if not a else []
        ov._smart_worker()
        assert calls == [("reward", 1)], calls
    finally:
        (overlay.capture_screen, overlay.detect_slots,
         overlay.detect_inventory_slots) = orig


def test_press_keeps_old_labels_no_flicker():
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov._scanning = ov._stash_scanning = False
    events = []
    ov.hide = lambda: events.append("hide")
    ov.labels = types.SimpleNamespace(
        hide=lambda: events.append("labels.hide"))
    scheduled = []
    ov.root = types.SimpleNamespace(
        after=lambda ms, fn: scheduled.append((ms, fn)))
    ov.smart_scan()
    assert events == [] and scheduled[0][0] == 0
    scheduled[0][1]()
    # Flicker fix 2026-12-21: panel hides, pills STAY until the
    # atomic swap; capture masks their rects out instead.
    assert events == ["hide"], events
    assert len(scheduled) == 1
    assert ov._scanning is True


def test_printed_probe_before_stash_and_deferred_labels():
    """Video82: Runeshape scenery classified stash, false 1-label
    drawn, reward retry 3s later. Printed probe must route to
    reward before stash runs; intermediate results never draw."""
    ov = overlay.Overlay.__new__(overlay.Overlay)
    ov.show = lambda *a, **k: None
    ov.cfg = {}
    ov._name_index = None
    ov.ninja = types.SimpleNamespace(prices=lambda: types.SimpleNamespace(
        fetched_at=1, categories={}))
    img = types.SimpleNamespace(width=W, height=1440)
    rows = [{"name": f"Item {i}", "count": 1, "unit_value": 1.0,
             "total": float(6 - i), "rect": (430, 190 + i * 54, 270, 36)}
            for i in range(6)]
    assert overlay.should_skip_reward_icon(rows, W)
    assert overlay.should_skip_reward_icon(rows[:2], W)
    assert overlay.should_skip_reward_icon(rows[:1], W)
    orig = (overlay.capture_screen, overlay.detect_slots,
            overlay.detect_inventory_slots)
    calls, drawn = [], []
    try:
        overlay.capture_screen = lambda: img
        # Dense left scenery grid, inventory closed -> stash class.
        overlay.detect_slots = lambda i, *a, **k: grid(50, 200, 6, 5) if not a else []
        overlay.detect_inventory_slots = lambda i: []
        ov._left_panel_printed_matches = lambda i, n: rows
        ov._stash_worker = lambda *a, **k: calls.append("stash") or 1
        def reward(i, report_empty=True, min_matches=1, ocr_matches=None):
            calls.append(("reward", ocr_matches))
            ov._show_scan_results([(1, 2, "x", "#fff")], [], [],
                                  "Screen scan", "final")
            return 6
        ov._scan_worker = reward
        ov.root = types.SimpleNamespace(
            after=lambda ms, fn: fn(), withdraw=lambda: None)
        ov.labels = types.SimpleNamespace(
            draw=lambda specs, unrec, totals: drawn.append(specs))
        ov._arm_auto_hide = lambda: None
        ov._scanning = ov._stash_scanning = True
        ov._smart_worker()
        assert calls == [("reward", rows)], calls
        assert drawn == [[(1, 2, "x", "#fff")]], drawn
        # Sparse stash -> reward retry: only final draws.
        calls.clear(); drawn.clear()
        ov._left_panel_printed_matches = lambda i, n: []
        overlay.detect_inventory_slots = lambda i: [(0, 0, 1, 1)]
        def stash(i, s=None, report_empty=True, inventory_only=False,
                  min_matches=1):
            ov._show_scan_results([(0, 0, "false", "#fff")], [], [],
                                  "Stash scan", "intermediate")
            return 1
        ov._stash_worker = stash
        ov._scanning = ov._stash_scanning = True
        ov._smart_worker()
        assert drawn == [[(1, 2, "x", "#fff")]], drawn
    finally:
        (overlay.capture_screen, overlay.detect_slots,
         overlay.detect_inventory_slots) = orig


def test_six_printed_rows_one_star_gold():
    """Video82: 6 priced rows, 5 pills, runner-up div also gold.
    Compact duplicate-name rows each pill; only best star+gold."""
    rows = []
    names = ["Thaumaturgic Flux", "Uncut Skill Gem (Level 20)",
             "Uncut Spirit Gem (Level 20)", "Greater Orb of Transmutation",
             "Uncut Skill Gem (Level 20)", "Greater Orb of Augmentation"]
    totals = [3.03, 2.52, 0.5, 0.05, 0.04, 0.03]
    for i, (name, total) in enumerate(zip(names, totals)):
        rows.append({"name": name, "count": 1, "unit_value": total,
                     "total": total, "source": "name",
                     "rect": (430, 190 + i * 54, 270, 36)})
    merged = overlay.merge_scan_matches(
        [{k: v for k, v in r.items() if k != "source"} for r in rows], [])
    assert len(merged) == 6, merged
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(merged, [], W),
        {"chaos": 25.2, "exalted": 334.0}, highlight_best=True)
    assert len(specs) == 6, specs
    starred = [s for s in specs if s[2].startswith("★")]
    gold = [s for s in specs if s[3] == "#ffd75e"]
    assert len(starred) == 1 and gold == starred, specs
    assert [s for s in specs if "2.52" in s[2]][0][3] == "#ffffff"


def test_one_two_row_book_inside_panel():
    # e300 2 rows / fe24 1 row Farrul: probe accepts; spec x =
    # the pills' shared RIGHT edge, based at text right
    # + 44 - 6 (2026-12-22 22:31), bigger font. Since
    # 2026-12-23 the column shifts right when the widest
    # pill would cover the text — "★ 2.5 chaos" (~85px
    # drawn since 2026-12-26's number + icon rendering;
    # ~105px with the unit word) would start at 666 < 713
    # — so the drawn column can sit past the border
    # estimate; text wins (see _printed_clear_of_text).
    for names in [["Farrul's Rune of the Chase"],
                  ["Vorana's Saga", "Greater Exalted Orb"]]:
        rows=[{"name":n,"count":1,"unit_value":0.1,"total":0.1,
               "source":"name","rect":(430,190+i*108,283,36)}
              for i,n in enumerate(names)]
        assert overlay.should_skip_reward_icon(rows,W)
        specs=overlay.label_specs(overlay.ctrlf_label_slots(rows,[],W),
            {"chaos":24.6,"exalted":326},highlight_best=True)
        assert len(specs)==len(names)
        assert len({sp[0] for sp in specs})==1  # one column
        assert all(sp[0]-85>=713 for sp in specs)  # clears text
        assert all(len(sp)>4 and sp[4]==13 for sp in specs)


def test_inventory_slots_aligned_world_scenery():
    # Video c7b7: navy world in inventory region -> 62 generic
    # slots, ~4 on-grid. Aligned count must stay low so smart
    # scan does not classify inventory-only / draw false total.
    scattered=[(2476+i*37,726+(i*53)%300,70,68) for i in range(62)]
    assert overlay.inventory_slots_aligned(scattered,W,1440) < 20
    on_grid=[(2573+c*70.5,786+r*70.5,70,68)
             for r in range(2) for c in range(6)]
    assert overlay.inventory_slots_aligned(on_grid,W,1440)==12
    assert overlay.inventory_slots_aligned([],W,1440)==0


def test_fenumus_printed_star_no_world_icon():
    rows=[{"name":n,"count":1,"unit_value":v,"total":v,"source":"name",
           "rect":(430,190+i*54,283,36)} for i,(n,v) in enumerate([
        ("Fenumus' Rune of Agony",12/326),
        ("Fenumus' Rune of Draining",11/326),
        ("Fenumus' Rune of Spinning",8.6/326)])]
    world=[{"name":"False World","count":1,"unit_value":3.71,"total":3.71,
            "source":"icon","rect":(2350,730,70,68)}]
    slots=overlay.ctrlf_label_slots(rows,world,W)
    assert [s["name"] for s in slots]==[r["name"] for r in rows], slots
    specs=overlay.label_specs(slots,{"chaos":24.6,"exalted":326},
                              highlight_best=True)
    starred=[s for s in specs if s[2].startswith("★")]
    assert len(starred)==1 and "12" in starred[0][2], specs


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
