"""Unit tests for currency orb icons in price pills
(Pierre 2026-12-26). Final form, same day: the pill
renders the NUMBER ONLY plus the orb of its currency
AFTER the number — "1.98 div" draws as "1.98 [divine
orb]" — the unit word is never drawn (it only made pills
spill past their cell). The spec text keeps its unit for
all pricing/parsing; only the render drops it. Dual
totals carry one icon per amount.

Covers the pure pieces: pill_currency denomination
parsing, pill_render_segments / pill_render_text (unit
stripped, icon per amount), pill_icon_extra width math,
and printed_pill_width for the new rendering. The Tk
image loading and drawing need a display and are
exercised live; the loader's file mapping is pinned
against the icons/ folder that ships beside the exe
(and is refreshed there by ensure_icons).

Run:  python -m pytest tests/test_pill_currency_icons.py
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


def test_pill_currency_mapping():
    assert overlay.pill_currency("1.2 div") == "div"
    assert overlay.pill_currency("123 div") == "div"
    assert overlay.pill_currency("14 chaos") == "chaos"
    assert overlay.pill_currency("3.5 chaos") == "chaos"
    assert overlay.pill_currency("6.27 ex") == "ex"
    assert overlay.pill_currency("<0.01 ex") == "ex"
    # ★ best-pick prefix on printed pills.
    assert overlay.pill_currency("★ 1.4 chaos") == "chaos"
    assert overlay.pill_currency("★ 20 ex") == "ex"
    # Total pills prefix a label.
    assert overlay.pill_currency("Stash: 15.03 div") == "div"
    assert overlay.pill_currency("Inventory: 5.0 ex") == "ex"
    # A dual total is denominated by its FIRST unit.
    assert overlay.pill_currency("Stash: 12 chaos · 154 ex") \
        == "chaos"


def test_pill_currency_matches_format_price():
    # Every string format_price / format_total_price can
    # produce maps to the unit Pierre's rule denominated it
    # in; "?" (unknown) maps to no icon.
    cases = [(2.5, "div"), (150.0, "div"),
             (12 / RATES["chaos"], "chaos"),
             (3.5 / RATES["chaos"], "chaos"),
             (6.27 / RATES["exalted"], "ex"),
             (0.005 / RATES["exalted"], "ex")]
    for value, unit in cases:
        text = price_sources.format_price(value, RATES)
        assert overlay.pill_currency(text) == unit, text
        total = price_sources.format_total_price(value, RATES)
        assert overlay.pill_currency("Stash: " + total) == unit, \
            total
    assert overlay.pill_currency(
        price_sources.format_price(None, RATES)) is None


def test_pill_currency_none_for_plain_labels():
    assert overlay.pill_currency("?") is None
    assert overlay.pill_currency("") is None
    assert overlay.pill_currency(None) is None
    assert overlay.pill_currency("Stash") is None
    assert overlay.pill_currency("Inventory: ") is None


def test_pill_edge_color_by_denomination():
    # Pierre's tiers (2026-12-26): exalted dark gold,
    # chaos gold, divine white gold — so pills are
    # differentiable at a glance with the unit word gone.
    assert overlay._PILL_EDGE_COLORS == {
        "ex": "#8C6A1D", "chaos": "#D4AF37", "div": "#E9E2C8"}
    edge = overlay.pill_edge_color
    assert edge("5 ex") == "#8C6A1D"
    assert edge("<0.01 ex") == "#8C6A1D"
    assert edge("11 chaos") == "#D4AF37"
    assert edge("1.98 div") == "#E9E2C8"
    # ★ best pill: edge still follows its currency.
    assert edge("★ 1.4 chaos") == "#D4AF37"
    assert edge("★ 20 ex") == "#8C6A1D"
    # Totals take their denomination; a dual total takes
    # the headline (first) unit, like pill_currency.
    assert edge("Stash: 110 div") == "#E9E2C8"
    assert edge("Stash: 12 chaos · 154 ex") == "#D4AF37"
    assert edge("Inventory: 5.0 ex") == "#8C6A1D"
    # "?" and plain labels: no edge colour — the draw
    # keeps today's border for them.
    assert edge("?") is None
    assert edge("Stash") is None
    assert edge("") is None
    assert edge(None) is None
    # Every format_price output is denominated and edged.
    for value in (2.5, 150.0, 12 / RATES["chaos"],
                  6.27 / RATES["exalted"]):
        text = price_sources.format_price(value, RATES)
        assert edge(text) is not None, text


def test_pill_edge_width_by_denomination():
    # Pierre (2026-12-26, build 14 live test): the edge
    # colours alone were still hard to tell apart, so the
    # border WIDTH is a second channel — exalted stays
    # 1px, chaos steps up to 2px, divine to 3px. Widths
    # are absolute per denomination: they never scale
    # down with the grid pill font step, because the
    # differentiation is the point.
    assert overlay._PILL_EDGE_WIDTHS == {
        "ex": 1, "chaos": 2, "div": 3}
    width = overlay.pill_edge_width
    assert width("5 ex") == 1
    assert width("<0.01 ex") == 1
    assert width("11 chaos") == 2
    assert width("1.98 div") == 3
    # ★ best pill: width still follows its currency.
    assert width("★ 1.4 chaos") == 2
    assert width("★ 20 ex") == 1
    # Totals take their denomination; a dual total takes
    # the headline (first) unit, like the edge colour.
    assert width("Stash: 110 div") == 3
    assert width("Stash: 12 chaos · 154 ex") == 2
    assert width("Inventory: 5.0 ex") == 1
    # "?" and plain labels: no edge width — the draw
    # keeps today's border (colour and width) for them.
    assert width("?") is None
    assert width("Stash") is None
    assert width("") is None
    assert width(None) is None
    # Every format_price output is denominated and widthed.
    for value in (2.5, 150.0, 12 / RATES["chaos"],
                  6.27 / RATES["exalted"]):
        text = price_sources.format_price(value, RATES)
        assert width(text) is not None, text


def test_icon_files_mapped_and_present():
    assert overlay._PILL_CURRENCY_ICONS == {
        "div": "divine-orb.webp",
        "chaos": "chaos-orb.webp",
        "ex": "exalted-orb.webp"}
    icons = Path(__file__).parent.parent / "icons"
    for fname in overlay._PILL_CURRENCY_ICONS.values():
        assert (icons / fname).is_file(), fname


def test_render_segments_drop_unit_keep_amount():
    seg = overlay.pill_render_segments
    # One amount: fragment ends at the amount, unit becomes
    # the icon currency.
    assert seg("1.98 div") == [("1.98", "div")]
    assert seg("11 chaos") == [("11", "chaos")]
    assert seg("324 ex") == [("324", "ex")]
    assert seg("<0.01 ex") == [("<0.01", "ex")]
    # ★ prefix and total labels ride along in the fragment.
    assert seg("★ 1.4 chaos") == [("★ 1.4", "chaos")]
    assert seg("Stash: 110 div") == [("Stash: 110", "div")]
    assert seg("Inventory: 2.66 div") \
        == [("Inventory: 2.66", "div")]
    # Dual total: one icon per amount, separator rides with
    # the second fragment.
    assert seg("Stash: 12 chaos · 154 ex") == [
        ("Stash: 12", "chaos"), (" · 154", "ex")]
    # No amount: one plain fragment, drawn unchanged.
    assert seg("?") == [("?", None)]
    assert seg("Stash") == [("Stash", None)]
    assert seg("") == []
    assert seg(None) == []


def test_render_text_is_spec_text_minus_units():
    drawn = overlay.pill_render_text
    assert drawn("1.98 div") == "1.98"
    assert drawn("★ 1.4 chaos") == "★ 1.4"
    assert drawn("Stash: 12 chaos · 154 ex") \
        == "Stash: 12 · 154"
    assert drawn("?") == "?"
    # Every format_price / format_total_price output renders
    # as label + number(s), no unit word anywhere.
    for value in (2.5, 150.0, 12 / RATES["chaos"],
                  6.27 / RATES["exalted"]):
        for text in (price_sources.format_price(value, RATES),
                     "Stash: " + price_sources.format_total_price(
                         value, RATES)):
            rendered = drawn(text)
            for unit in ("div", "chaos", "ex"):
                assert f" {unit}" not in rendered, (text, rendered)


def test_pill_icon_extra_width_math():
    # One icon strip per amount; none for plain pills.
    for text in ("1.2 div", "14 chaos", "6.27 ex",
                 "★ 1.0 chaos"):
        assert overlay.pill_icon_extra(text, 1.0) \
            == overlay._PILL_ICON_EXTRA_W, text
    # Dual total: TWO amounts, two strips.
    assert overlay.pill_icon_extra(
        "Stash: 12 chaos · 154 ex", 1.0) \
        == 2 * overlay._PILL_ICON_EXTRA_W
    for text in ("?", "", "Stash"):
        assert overlay.pill_icon_extra(text, 1.0) == 0.0, text
    # Scales with the capture scale, clamped like the draw.
    assert overlay.pill_icon_extra("1 ex", 0.75) \
        == overlay._PILL_ICON_EXTRA_W * 0.75
    assert overlay.pill_icon_extra("1 ex", 2.0) \
        == overlay._PILL_ICON_EXTRA_W
    assert overlay.pill_icon_extra("1 ex", 0.3) \
        == overlay._PILL_ICON_EXTRA_W * 0.6


def test_printed_pill_width_number_plus_icon():
    # The estimate runs over the DRAWN text (unit dropped)
    # plus one icon strip per amount.
    text = "★ 1.0 chaos"
    glyphs = 14.0 + sum(
        10.5 if ch.isdigit()
        else overlay._PILL_GLYPH_W.get(ch, 9.5)
        for ch in overlay.pill_render_text(text))
    assert overlay.printed_pill_width(text, 1.0) == \
        glyphs * 1.05 + overlay._PILL_ICON_EXTRA_W
    # Non-currency text: no icon term at any scale.
    plain = "?"
    glyphs = 14.0 + overlay._PILL_GLYPH_W.get("?", 9.5)
    assert overlay.printed_pill_width(plain, 1.0) \
        == glyphs * 1.05
    assert overlay.printed_pill_width(plain, 0.6) \
        == glyphs * 1.05 * 0.6
    # The estimator stays generous vs the calibrated pre-icon
    # widths (Runeshape "★ 1.0 chaos" really drew ~112px at
    # 1440p WITH its unit word and no icon).
    assert overlay.printed_pill_width(text, 1.0) < 112
    small = "11 ex"
    glyphs = 14.0 + sum(
        10.5 if ch.isdigit()
        else overlay._PILL_GLYPH_W.get(ch, 9.5)
        for ch in overlay.pill_render_text(small))
    assert overlay.printed_pill_width(small, 0.6) == \
        glyphs * 1.05 * 0.6 + overlay._PILL_ICON_EXTRA_W * 0.6
    # Number + icon is narrower than build 13's rendering
    # (unit word drawn + icon on the left) for the same
    # price — that is the whole point of the change.
    old_style = (14.0 + sum(
        10.5 if ch.isdigit()
        else overlay._PILL_GLYPH_W.get(ch, 9.5)
        for ch in "1.98 div")) * 1.05 + 22.0
    assert overlay.printed_pill_width("1.98 div", 1.0) \
        < old_style


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name} PASS")
