"""Printed-panel pill column: RIGHT edges flush with the
panel's right border (Pierre 2026-12-22 22:31,
image-1edcad4b — Blood Priestess: "That's fine. i want them
on the right edge of it").

History: the morning's inside-the-window bound
(pill_max_right = longest line right + 48*s) dragged pills
back over the row icon; the evening's first fix made a
LEFT-aligned column past the longest row's text+icon
(image-9516dc3c, Zealous Courser below). Pierre then moved
the column to the panel's right border: one shared RIGHT
edge for every pill, wider pills grow left from it. The
border is estimated from the priced rows (see
_printed_panel_right) and calibrated to the confirmed
Priestess geometry — biased right, so on the Courser scene
below the column lands past the panel's eyeballed border
(~1548) but still clears every row's text AND icon, which
is the property this file guards.

Scene modeled on image-9516dc3c (2054px copy scaled x1.675
to 3440x1440): panel x ~913-1548, rows CENTRED, the MIDDLE
line the longest:
  Alacrity    text 1000-1428   icon 1432-1460
  Enhancement text  991-1477   icon 1481-1509
  Haste       text 1011-1398   icon 1402-1430
Column right edge = longest line right + 169 - 6 = 1640."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W, H = 3440, 1440
RATES = {"chaos": 27.6, "exalted": 310.0}


def _row(name, x, y, w, total, h=30):
    return {"name": name, "count": 1, "unit_value": total,
            "total": total, "source": "name", "score": 1.0,
            "rect": (x, y, w, h)}


def _courser_rows():
    # Totals in div: 0.61 ex / 0.63 ex / 1.5 chaos at tonight's
    # rates — the star belongs on Haste, as in the screenshot.
    return [_row("Greater Essence of Alacrity", 1000, 275, 428,
                 0.61 / 310.0),
            _row("Greater Essence of Enhancement", 991, 319, 486,
                 0.63 / 310.0),
            _row("Perfect Essence of Haste", 1011, 361, 387,
                 1.5 / 27.6)]


def _icon_rect(row):
    # Item icon at the right end of the row's own text line:
    # starts ~4*s past the text end, spans ~28*s, row height.
    x, y, w, h = row["rect"]
    return (x + w + 4, y, 28, h)


def _pill_rects(slots, widths):
    """Mock of the draw for panel-right printed specs: pill
    RIGHT edge pinned to the spec x (the panel-border column),
    width extends left, bottom at spec y, ~28px tall at 1440p
    (13pt bold + pad). The on-screen clamp applies to the
    left edge, as in both draws."""
    specs = overlay.label_specs(slots, RATES, highlight_best=True)
    out = []
    for sp, width in zip(specs, widths):
        left = overlay.clamp_pill_left(sp[0] - width, width, W)
        out.append((left, sp[1] - 28, width, 28))
    return specs, out


def _intersects(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] \
        and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_courser_column_at_panel_right():
    slots = overlay.ctrlf_label_slots(_courser_rows(), [], W, H)
    assert len(slots) == 3, slots
    xs = {s["rect"][0] for s in slots}
    assert len(xs) == 1, xs  # one shared right-edge column
    # Longest (middle) line right 1477; the column's right
    # edge = 1477 + 169 - 6 (border estimate - inset).
    assert xs.pop() == 1477 + 163, slots
    # No right bound may drag pills back over icon/text.
    assert all("pill_max_right" not in s for s in slots), slots


def test_courser_pills_intersect_no_text_or_icon():
    rows = _courser_rows()
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    # Real-ish widths ("0.61 ex" ~55, "★ 1.5 chaos" ~105) plus
    # a 130px stress width wider than any of these pill texts.
    for widths in ((55, 55, 105), (130, 130, 130)):
        specs, pills = _pill_rects(slots, widths)
        assert len(pills) == 3, specs
        for pill in pills:
            assert pill[0] + pill[2] <= W, pill  # fully on screen
            for row in rows:
                assert not _intersects(pill, row["rect"]), \
                    (pill, row)
                assert not _intersects(pill, _icon_rect(row)), \
                    (pill, row)
    # The star stayed on Haste (best pick), as in the shot.
    specs = overlay.label_specs(slots, RATES, highlight_best=True)
    starred = [sp for sp in specs if sp[2].startswith("★")]
    assert len(starred) == 1 and "chaos" in starred[0][2], specs


def test_middle_longest_book_column_shared_right_edge():
    # Non-Essence printed list, middle line the longest. Under
    # the panel-right rule the column's BASE shared right
    # edge is the longest line right + 44 - 6 = 738 (slot
    # level, unchanged). Until 2026-12-23 a pill wider than
    # the 38px pad was accepted reaching back over the
    # longest row's text end; Pierre's Runeshape screenshot
    # that day showed the ★ pill hiding a row's name in the
    # real book, so label_specs now shifts the column right
    # until the widest pill clears the longest line (see
    # _printed_clear_of_text) — the drawn column may extend
    # past the book's estimated border; text wins.
    rows = [_row("Greater Regal Orb", 300, 200, 200, 0.1, 27),
            _row("Greater Exalted Orb", 300, 281, 400, 0.1, 27),
            _row("Greater Chaos Orb", 300, 362, 221, 0.1, 27)]
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    xs = {s["rect"][0] for s in slots}
    assert xs == {700 + 38}, xs
    specs, pills = _pill_rects(slots, (90, 90, 90))
    rights = {p[0] + p[2] for p in pills}
    # One shared right edge, shifted right of the base.
    assert len(rights) == 1 and rights.pop() > 700 + 38, pills
    # Every pill now clears every row's text, the longest
    # (middle) row included.
    for pill in pills:
        for row in rows:
            assert not _intersects(pill, row["rect"]), \
                (pill, row)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
