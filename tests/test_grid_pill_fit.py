"""Grid pills must fit inside one cell (Pierre 2026-12-26,
build-13 live test: "pills too large gotta make them fit
inside 1 square").

A stash / inventory pill's total drawn width (number +
currency orb icon + padding) must be <= the cell pitch
minus a 2px-per-side margin. label_specs steps the font
down (grid_pill_font_pt) only when the number + icon
rendering still overflows at full size; the step floor is
the ~8px drawn font, never a bare ratio.

Covers the pure pieces: grid_pill_width estimates,
grid_pill_font_pt step choice + floor, and the
label_specs integration (spec gains a font element only
when a step-down is needed). Drawn Tk geometry is
exercised live.

Run:  python -m pytest tests/test_grid_pill_fit.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

import overlay  # noqa: E402
import price_sources  # noqa: E402

RATES = {"chaos": 25.3, "exalted": 334.1}
# Representative longest realistic grid strings (Pierre's
# brief): a 2-decimal divine, a 2-digit chaos, a 3-digit
# ex stack total, a sub-divine total.
REPRESENTATIVE = ("1.98 div", "11 chaos", "324 ex",
                  "0.97 div", "10.5 chaos")
# (capture scale, cell pitch): 1440p and 1080p.
RESOLUTIONS = ((1.0, 70.5), (0.75, 52.9))


def _step_of(pt):
    return 1.0 if pt is None \
        else pt / overlay._GRID_PILL_BASE_PT


def test_representative_strings_fit_inside_cell():
    for s, pitch in RESOLUTIONS:
        cap = pitch - 4.0 * s
        for text in REPRESENTATIVE:
            pt = overlay.grid_pill_font_pt(text, pitch, s)
            width = overlay.grid_pill_width(
                text, s, _step_of(pt))
            assert width <= cap, (text, s, width, cap)


def test_short_strings_stay_full_size():
    # No gratuitous shrink: short prices keep the base
    # font (spec stays fontless) at both resolutions.
    for s, pitch in RESOLUTIONS:
        for text in ("5 ex", "1.2 div", "9 chaos"):
            assert overlay.grid_pill_font_pt(
                text, pitch, s) is None, (text, s)
    # In fact every representative string fits at full
    # size too, now that the unit word is an icon.
    for s, pitch in RESOLUTIONS:
        for text in REPRESENTATIVE:
            assert overlay.grid_pill_font_pt(
                text, pitch, s) is None, (text, s)


def test_long_string_steps_down_until_it_fits():
    # A 4-digit divine total overflows a 1440p cell at
    # full size and steps down exactly one step.
    text = "1234 div"
    assert overlay.grid_pill_width(text, 1.0, 1.0) > 70.5 - 4.0
    pt = overlay.grid_pill_font_pt(text, 70.5, 1.0)
    assert pt == overlay._GRID_PILL_BASE_PT * 0.9
    assert overlay.grid_pill_width(text, 1.0, 0.9) \
        <= 70.5 - 4.0
    # The drawn font at the chosen step is still legible.
    assert round(pt * 1.0) >= overlay._GRID_PILL_MIN_FONT_PX


def test_floor_is_absolute_drawn_size():
    # Steps never push the DRAWN font below ~8px: at any
    # scale, a returned point size draws at >= 8px, and an
    # absurd string bottoms out at the smallest legal step
    # instead of shrinking forever.
    for s in (1.0, 0.9, 0.75, 0.6):
        pt = overlay.grid_pill_font_pt("123456 div", 70.5, s)
        if pt is not None:
            assert round(pt * min(1.0, max(0.6, s))) \
                >= overlay._GRID_PILL_MIN_FONT_PX, (s, pt)
    # 1440p floor step is 0.7 (drawn 7.7 -> 8px); 0.6 would
    # draw 7px and is never chosen.
    assert overlay.grid_pill_font_pt("123456 div", 70.5, 1.0) \
        == overlay._GRID_PILL_BASE_PT * 0.7
    # 1080p: the base font already draws at the 8px floor,
    # so there is no legal step down — None (draw at base)
    # even when a freak string still estimates wide. The
    # pill is never clipped; it just draws at the floor.
    assert overlay.grid_pill_font_pt("1234 div", 52.9, 0.75) \
        is None


def test_grid_width_scales_with_step_and_icon():
    # Width shrinks monotonically down the ladder and the
    # icon strip is part of the estimate (a same-length
    # plain label would be narrower).
    text = "1234 div"
    widths = [overlay.grid_pill_width(text, 1.0, step)
              for step in overlay._GRID_PILL_STEPS]
    assert widths == sorted(widths, reverse=True)
    assert overlay.grid_pill_width(text, 1.0, 1.0) \
        > overlay.grid_pill_width("1234", 1.0, 1.0)


def _slot(total, w, x=100, y=100):
    return {"name": "Test Item", "count": 1,
            "unit_value": total, "total": total,
            "rect": (x, y, w, w)}


def test_label_specs_grid_pill_gets_font_only_when_needed():
    # 1440p cell, ordinary price: 4-tuple spec, base font.
    specs = overlay.label_specs(
        [_slot(5 / RATES["exalted"], 70.5)], RATES)
    assert len(specs) == 1 and len(specs[0]) == 4, specs
    assert specs[0][2] == "5.0 ex", specs
    # 1440p cell, 4-digit divine total: spec carries the
    # stepped-down font size.
    specs = overlay.label_specs([_slot(1234.0, 70.5)], RATES)
    assert specs[0][2] == "1234 div", specs
    assert len(specs[0]) == 5, specs
    assert specs[0][4] == overlay._GRID_PILL_BASE_PT * 0.9
    # 1080p cell, longest representative price: still the
    # base font (which draws at the 8px floor there).
    specs = overlay.label_specs([_slot(1.98, 52.9)], RATES)
    assert specs[0][2] == "1.98 div", specs
    assert len(specs[0]) == 4, specs
    # Printed (name-source) rows are NOT grid pills: they
    # keep their 13pt font regardless of rect width.
    slot = _slot(1234.0, 40.0)
    slot["source"] = "name"
    specs = overlay.label_specs([slot], RATES)
    assert specs[0][4] == 13, specs


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name} PASS")
