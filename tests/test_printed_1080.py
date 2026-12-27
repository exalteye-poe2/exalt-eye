"""Runeshape printed pills at 1920x1080 (Pierre 2026-12-21 screenshot
image-3cc41f9d, 1599x899 scaled): book right edge ~576/1920, text
right ~546, pills landed at ~656 (outside book) and a row low.
Anchor/y offsets must scale by height/1440.

Expectation changed 2026-12-22 22:31 (image-1edcad4b): the
column is now RIGHT-edged at the panel border estimate —
spec x = the drawn pill's shared RIGHT edge = longest line
right + 44*s - 6*s = 546+28.5 at 1080p, and specs carry the
"panel-right" marker instead of "left".

Expectation changed again 2026-12-23: that right edge is
the column's BASE position (still what ctrlf_label_slots
returns). label_specs shifts the column right when the
widest pill would cover the longest line — here the
"★ 2.8 chaos" pill (~79px drawn at 1080p with the unit
word; ~61px since 2026-12-26's number + icon rendering)
would start left of the 546 text end at the base edge —
so the drawn column sits further right, past the book
edge if needed. Text wins (see _printed_clear_of_text)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import types
for _m in ('keyboard','tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

def test_printed_anchor_1080_right_of_text():
    rows = [{"name": n, "count": 1, "unit_value": 0.1, "total": 0.1,
             "source": "name", "rect": (322, 180 + i * 81, 224, 27)}
            for i, n in enumerate(["Perfect Orb of Transmutation",
                                   "Sovereign Alloy", "Perfect Exalted Orb"])]
    slots = overlay.ctrlf_label_slots(rows, [], 1920, 1080)
    specs = overlay.label_specs(slots, {"chaos": 27.7, "exalted": 330},
                                highlight_best=True)
    # Base column at slot level: text right 546; pill RIGHT
    # edge = 546 + 38*0.75 = 574.5, one shared column.
    assert all(s["rect"][0] == 546 + 28.5 for s in slots), slots
    assert all(len(sp) > 5 and sp[5] == "panel-right" for sp in specs), specs
    assert len({sp[0] for sp in specs}) == 1, specs  # one column
    # Spec level since 2026-12-23: the widest pill ("★ 2.8
    # chaos", ~79px drawn at 1080p with the unit word;
    # ~61px since 2026-12-26's number + icon rendering)
    # would start left of the text end (546) at the base
    # edge — the column shifts right until the widest pill
    # clears the longest line. Drawn with realistic widths,
    # every pill starts at or right of the text end.
    assert specs[0][0] > 546 + 28.5, specs
    for sp, wdt in zip(specs, (61, 50, 50)):
        assert sp[0] - wdt >= 546, (sp, wdt)
    # spec y = text centre + 22*0.75 = centre + 16.5 (was +22)
    for i, sp in enumerate(specs):
        centre = 180 + i * 81 + 13.5
        assert abs(sp[1] - (centre + 16.5)) < 1.5, (i, sp, centre)

def test_printed_anchor_1440_shifted_clear_of_text():
    rows = [{"name": "Farrul's Rune of the Chase", "count": 1,
             "unit_value": 0.1, "total": 0.1, "source": "name",
             "rect": (430, 190, 283, 36)}]
    slots = overlay.ctrlf_label_slots(rows, [], 3440, 1440)
    # Base edge at slot level: longest line 713 + 38.
    assert slots[0]["rect"][0] == 713 + 38, slots
    specs = overlay.label_specs(
        slots, {"chaos": 24.6, "exalted": 326}, highlight_best=True)
    # "★ 2.5 chaos" is ~85px wide drawn (number + icon
    # rendering; ~105 with the old unit-word rendering):
    # at the base edge it would start at 666, covering the
    # line's end (713). Since 2026-12-23 the column shifts
    # right until the pill clears the text (see
    # _printed_clear_of_text).
    assert specs[0][2] == "★ 2.5 chaos", specs
    assert specs[0][0] - 85 >= 713, specs
    assert abs(specs[0][1] - (190 + 18 + 22)) < 0.01, specs

if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
