"""Printed pill column flush with the panel's RIGHT border
(Pierre 2026-12-22 22:31, image-1edcad4b — Blood Priestess
essence panel, 3440x1440, rebuilt exe).

Pierre, on the previous build (pills right-aligned at a
bound near the text end, the wide ★ pill reaching back over
the Perfect Essence of Enhancement row's icon and its last
glyphs): the right-side column is fine in form — anchor it
to the PANEL's right border instead of the text end. Every
pill's RIGHT edge = panel right - inset (6); wider pills
grow left from that shared edge, safe because the border
sits past every name and trailing icon.

Reference geometry (Pierre-confirmed): panel x 1105-1817,
longest line (Enhancement) ends 1648, its icon ends ~1705,
new pills end ~1811. The drawn-pill simulation uses each
tree's REAL pin helper (Windows label_pill_rect via the
draw's x-pad call; Linux pill_window_rect via right_x-4),
so this is a draw-geometry test, not just placement math.

2026-12-23: the border edge is the column's BASE position.
On narrow panels a wide pill grows left PAST the longest
line's end (Runeshape book: "★ 1.0 chaos" hid the end of
"1x Chaos Orb"), so label_specs shifts the column right
when the widest pill would cover the longest line
(_printed_clear_of_text). The Priestess scenes below pin
the Essence calibration: with 163px of pad, the shift
never triggers there and the column stays at 1811."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import types
for _m in ('keyboard', 'tkinter'):
    sys.modules.setdefault(_m, types.ModuleType(_m))
import overlay

W, H = 3440, 1440
PANEL_L, PANEL_R = 1105, 1817
RATES = {"chaos": 27.6, "exalted": 310.0}
# Pill widths in row order ("11 [ex icon]", "0.79 [icon]",
# "2.1 [icon]", "0.12 [icon]", "★ 1.4 [chaos icon]") at
# 13pt bold incl. padding and the orb icon after the
# number (Pierre 2026-12-26: number + icon rendering —
# the unit word is no longer drawn, so every pill is
# narrower than the old word-only widths 55/62/55/62/105).
WIDTHS = (53, 60, 53, 60, 83)


def _row(name, x, y, w, total, h=30):
    return {"name": name, "count": 1, "unit_value": total,
            "total": total, "source": "name", "score": 1.0,
            "rect": (x, y, w, h)}


def _priestess_rows(star_on_first=False):
    # Five essence rows; the longest (Enhancement) ends at
    # 1648 and carries the star in the screenshot (1.4 chaos
    # beats 11 ex at tonight's rates).
    rows = [_row("Essence of the Abyss", 1260, 300, 300,
                 11 / 310.0),
            _row("Greater Essence of Alacrity", 1180, 342, 440,
                 0.79 / 310.0),
            _row("Greater Essence of Grounding", 1210, 384, 380,
                 2.1 / 310.0),
            _row("Greater Essence of the Mind", 1210, 426, 340,
                 0.12 / 310.0),
            _row("Perfect Essence of Enhancement", 1183, 468, 465,
                 1.4 / 27.6)]
    if star_on_first:
        rows[0]["total"] = rows[0]["unit_value"] = 20 / 310.0
        rows[4]["total"] = rows[4]["unit_value"] = 0.63 / 310.0
    return rows


def _icon_rect(row, longest=False):
    # Trailing item icon: starts ~4px past the text end. The
    # longest row's icon ends at ~1705 in the reference
    # geometry (53px zone — the OCR box under-reads the glyph
    # end); the others use the standard ~28px icon.
    x, y, w, h = row["rect"]
    return (x + w + 4, y, 53 if longest else 28, h)


def _drawn_pills(specs, widths):
    """Simulate the real draw's pin math for panel-right
    specs: returns pill rects (x, y, w, h) whose RIGHT edge
    must equal the spec x exactly."""
    out = []
    for sp, width in zip(specs, widths):
        right, bottom = sp[0], sp[1]
        if hasattr(overlay, "pill_window_rect"):
            # Linux: draw passes right_x = spec x - 4; the
            # helper pins the pill right edge to right_x + 4.
            left, top = overlay.pill_window_rect(
                right - 4, bottom, width, 28)
            out.append((left, top, width, 28))
        else:
            # Windows: text drawn anchor="se" at spec x; the
            # draw calls label_pill_rect(bbox, x - pad) which
            # pins the pill right edge to (x - pad) + pad = x.
            pad = 4
            text_w = width - pad
            bbox = (right - text_w, bottom - 27, right, bottom)
            pr = overlay.label_pill_rect(bbox, right - pad,
                                         pad=pad)
            out.append((pr[0], pr[1], pr[2] - pr[0],
                        pr[3] - pr[1]))
    return out


def _intersects(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] \
        and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _check_scene(rows, star_idx, widths=WIDTHS):
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    assert len(slots) == len(rows), slots
    # One shared right-edge column at panel right - inset.
    assert {s["rect"][0] for s in slots} == {PANEL_R - 6}, slots
    specs = overlay.label_specs(slots, RATES, highlight_best=True)
    assert all(sp[5] == "panel-right" for sp in specs), specs
    assert all(sp[0] == PANEL_R - 6 for sp in specs), specs
    starred = [i for i, sp in enumerate(specs)
               if sp[2].startswith("★")]
    assert starred == [star_idx], specs
    pills = _drawn_pills(specs, widths)
    for pill in pills:
        # Shared right edge, fully inside the panel, on screen.
        assert pill[0] + pill[2] == PANEL_R - 6, pill
        assert PANEL_L <= pill[0] and pill[0] + pill[2] <= PANEL_R, pill
        assert 0 <= pill[0] and pill[0] + pill[2] <= W, pill
        for j, row in enumerate(rows):
            assert not _intersects(pill, row["rect"]), \
                (pill, row)
            assert not _intersects(
                pill, _icon_rect(row, longest=(j == 4))), \
                (pill, row)
    return pills


def test_priestess_column_flush_with_panel_right():
    # Star on the longest row (Enhancement, as screenshotted):
    # its pill [1728, 1811] (number + icon rendering) clears
    # its own icon (ends 1705) — the panel border, not the
    # text end, is what makes the wide star pill safe.
    _check_scene(_priestess_rows(), star_idx=4)


def test_priestess_star_on_short_row_also_clears():
    # Star on the shortest row (Abyss): the wide pill still
    # ends at the shared right edge and clears every row.
    _check_scene(_priestess_rows(star_on_first=True),
                 star_idx=0, widths=(83, 60, 53, 60, 53))


def _runeshape_rows():
    # Pierre 2026-12-23 (Runeshape book open in a map,
    # 3440x1440, screenshot displayed at 2000x836): panel
    # right edge ~775 native, the "1x Chaos Orb" line ends
    # ~757, and its "★ 1.0 chaos" pill (~112 wide with the
    # unit word drawn, pre-2026-12-26 rendering) spanned
    # ~662-774 — the row read "1x Chao", the pill hid the
    # rest of the name. The border-flush anchor (757 + 38)
    # never accounted for pill WIDTH: a wide pill grows
    # left past the text end on narrow panels. Rates are
    # picked so the pills read exactly as in the
    # screenshot: 12 ex / 10 ex / ★ 1.0 chaos. Drawn widths
    # below are the number + icon rendering (~92 for the
    # star pill: narrower, but still wide enough at the
    # base anchor to cover the text end — the shift logic
    # is still what saves the row).
    return [_row("Blacksmith's Whetstone", 146, 100, 585,
                 12 / 310.0),
            _row("Protective Alloy", 370, 142, 361,
                 10 / 310.0),
            _row("Chaos Orb", 516, 184, 241,
                 1.0 / 20.0)]


def test_runeshape_wide_star_pill_clears_text():
    rows = _runeshape_rows()
    slots = overlay.ctrlf_label_slots(rows, [], W, H)
    # Base column unchanged at slot level: 757 + 44 - 6.
    assert {s["rect"][0] for s in slots} == {795}, slots
    # The bug, in arithmetic: at the base anchor the real
    # ~92px star pill (number + icon rendering) would start
    # at 703, left of the 757 text end — it would cover
    # "os Orb".
    assert 795 - 92 < 757
    specs = overlay.label_specs(
        slots, {"chaos": 20.0, "exalted": 310.0},
        highlight_best=True)
    assert [sp[2] for sp in specs] == ["12 ex", "10 ex",
                                       "★ 1.0 chaos"], specs
    assert all(sp[5] == "panel-right" for sp in specs), specs
    # One shared column, shifted right of the base anchor
    # by label_specs (see _printed_clear_of_text).
    xs = {sp[0] for sp in specs}
    assert len(xs) == 1 and xs.pop() > 795, specs
    # Drawn with the new rendering's real widths, no pill
    # covers any row's text...
    pills = _drawn_pills(specs, (56, 56, 92))
    for pill in pills:
        for row in rows:
            assert not _intersects(pill, row["rect"]), \
                (pill, row)
    # ...and the tradeoff is explicit: the column now
    # extends past the panel's right border (~775) —
    # text legibility wins over flushness.
    assert pills[2][0] + pills[2][2] > 775, pills


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print(f"PASS {name}")
