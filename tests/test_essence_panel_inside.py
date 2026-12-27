"""Essence boss-panel pill placement (Pierre 2026-12-22).

Morning (image-712e6d68): "put it inside the window" — slots
carried pill_max_right = longest line right + 48*s and the
draw shifted pills left to sit fully inside the panel.

Evening (image-9516dc3c, Zealous Courser): SUPERSEDED. The
bound dragged every pill wider than ~4*s back left until its
right edge met longest+48 — onto the essence ICON at the end
of the row and the last glyphs ("what i meant is the pill
sits over the essence icon"). A left-aligned column past
the text+icon zone followed the same evening.

22:31 (image-1edcad4b, Blood Priestess): SUPERSEDED AGAIN.
Pierre keeps the right-side column but anchors it to the
PANEL's right border: slot x is now the drawn pill's shared
RIGHT edge = estimated border - 6*s inset (see
_printed_panel_right). The pill_bound_shift mechanism
remains for future specs; printed slots carry no bound.

Faridun scene below is the morning's: line boxes (text +
icon + padding) ending at 1513, panel x 967-1555. The
estimator's pad is calibrated on the Priestess geometry,
whose border sits much further past the priced lines, so
on this icon-inclusive-box scene the column overshoots the
eyeballed border — accepted and documented in
_printed_panel_right: overshoot only costs flushness, the
pills still clear every line box and share one right edge."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W, H = 3440, 1440


def _row(name, x, y, w, h=30):
    return {"name": name, "count": 1, "unit_value": 0.1,
            "total": 0.1, "source": "name", "score": 1.0,
            "rect": (x, y, w, h)}


def _faridun_rows():
    # Line boxes (text + icon + padding), longest ends 1513.
    return [_row("Greater Essence of Abrasion", 1054, 440, 401),
            _row("Greater Essence of Ice", 1112, 485, 343),
            _row("Greater Essence of Flames", 1088, 530, 367),
            _row("Greater Essence of Enhancement", 1046, 575, 467)]


def test_essence_slots_panel_right_no_bound():
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    assert len(slots) == 4, slots
    for s in slots:
        # slot x = shared pill RIGHT edge: longest line right
        # + 169 (border estimate) - 6 (inset)
        assert s["rect"][0] == 1513 + 163, s
        # NO inside-the-window bound (removed 2026-12-22)
        assert "pill_max_right" not in s, s


def test_essence_spec_forwards_panel_right():
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    specs = overlay.label_specs(slots, {"chaos": 27.5,
                                        "exalted": 330},
                                highlight_best=True)
    assert len(specs) == 4, specs
    for sp in specs:
        assert len(sp) <= 6, sp  # no bound element
        assert sp[5] == "panel-right", sp
        assert sp[0] == 1513 + 163, sp  # shared right edge


def test_book_slots_have_no_panel_bound():
    rows = [_row("Thaumaturgic Flux", 540, 250, 210, 27),
            _row("Uncut Skill Gem", 540, 320, 210, 27),
            _row("Greater Orb of Transmutation", 540, 390, 210, 27)]
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    assert all("pill_max_right" not in s for s in slots), slots
    specs = overlay.label_specs(slots, {"chaos": 27.5,
                                        "exalted": 330},
                                highlight_best=True)
    assert all(len(sp) <= 6 for sp in specs), specs
    # Book column base: longest line right 750 + 44 - 6 = 788.
    # Since 2026-12-23 the drawn column shifts right when
    # the widest pill would cover the longest line — here
    # "★ 2.8 chaos" (~85px drawn since 2026-12-26's number
    # + icon rendering; ~105px with the unit word) would
    # start at 703 < 750 — so the specs share one column
    # right of the base and every pill starts right of the
    # text end (see _printed_clear_of_text). Still no
    # bound element.
    xs = {sp[0] for sp in specs}
    assert len(xs) == 1 and xs.pop() > 750 + 38, specs
    for sp, wdt in zip(specs, (85, 62, 62)):
        assert sp[0] - wdt >= 750, (sp, wdt)
    assert all(sp[5] == "panel-right" for sp in specs), specs


def test_pill_bound_shift():
    # Mechanism retained (unused by printed slots now).
    assert overlay.pill_bound_shift(1638, 1561) == 77
    assert overlay.pill_bound_shift(1500, 1561) == 0
    assert overlay.pill_bound_shift(1638, None) == 0
    assert overlay.pill_bound_shift(1638, 0) == 0


def test_rendered_mock_pills_clear_line_boxes():
    # Geometry mock of the draw: pill RIGHT edge = slot x
    # (shared), widths from the real pill texts at 13pt bold
    # (~81px for "0.42 ex", ~100px for "★ 3.1 ex"). Every
    # pill must END at the shared right edge and START right
    # of every line box — the boxes include text + icon +
    # padding, so clearing them clears both no-draw zones.
    slots = overlay.ctrlf_label_slots(_faridun_rows(), [], W, H)
    right = slots[0]["rect"][0]
    boxes = [r["rect"] for r in _faridun_rows()]
    for width in (81, 100):
        left = overlay.clamp_pill_left(right - width, width, W)
        assert left + width == right, (width, left, right)
        for (bx, _by, bw, _bh) in boxes:
            assert left >= bx + bw, (width, left, bx + bw)
        assert left + width <= W, (width, left)  # on screen


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
