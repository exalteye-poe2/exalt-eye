"""Regression tests 2026-12-23 (Pierre's Ritual Favours morning):

BUG B — "5 ctrl+f label specs for 6 priced matches": a matched
item whose poe.ninja category fetch failed (429 backoff in the
log) lost its price in the rebuilt index (unit_value None), was
kept in the match list, and label_specs silently drew no pill.
Fixes covered here: NinjaClient._prices_locked falls back to the
last good raw overview (self._raw) for a category missing from
the fresh fetch, and label_specs logs every unpriced drop by
name so a spec shortfall is never silent again.

BUG A — reward scans taking 13-16s: the uncut-gem pass ran its
full ~28-crop offset search on every unmatched cell (~300 on a
Favours+scenery scene). match_uncut_gem now gates the refinement
stages on the cross-stage score (>= 0.42; every measured
full-search hit had cross >= 0.515). These tests pin that real
gems at real offsets still match, and that non-gem rects exit
after the single cross batch.
"""
import contextlib
import io
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import overlay
import stash_scan as ss
from price_sources import NinjaClient

RATES = {"chaos": 25.2, "exalted": 310.0}
EX = 1.0 / 310.0  # one exalted orb, in divines


def _favours_slots(tenet_priced=True):
    """The six priced matches of Pierre's 2026-12-23 Favours log,
    as scan slot dicts (rect, name, unit_value, count, total)."""
    def slot(name, x, y, w, h, unit_ex):
        unit = unit_ex * EX if unit_ex is not None else None
        return {"name": name, "rect": (x, y, w, h), "count": 1,
                "unit_value": unit,
                "total": (unit or 0.0)}
    return [
        slot("Omen of Bartering", 989, 566, 72, 72, 8.0),
        slot("Foxshade", 845, 844, 145, 218, 0.82),
        slot("Necromantle", 988, 353, 145, 218, 0.82),
        slot("Wulfsbane", 849, 419, 145, 292, 0.82),
        slot("Black Sun Crest", 844, 702, 145, 145, 0.82),
        slot("Molten Tenet", 852, 355, 131, 66,
             11.24 if tenet_priced else None),
    ]


def test_label_specs_six_priced_matches_six_specs():
    specs = overlay.label_specs(_favours_slots(), RATES,
                                highlight_best=True)
    assert len(specs) == 6, specs
    assert sum(1 for sp in specs if sp[2].startswith("★")) == 1


def test_label_specs_unpriced_slot_is_named_not_silent():
    """Reproduces the 6-match/5-spec drop: with Molten Tenet
    price-less, only 5 specs are drawn — and the log must name
    the dropped item (previously it just came out one short)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        specs = overlay.label_specs(_favours_slots(False), RATES,
                                    highlight_best=True)
    assert len(specs) == 5, specs
    assert "Molten Tenet" in buf.getvalue(), buf.getvalue()


def _seeded_client():
    client = NinjaClient("L")
    exchange = {
        "core": {"rates": {"chaos": 25.2, "exalted": 310.0},
                 "items": []},
        "items": [{"id": "divine", "name": "Divine Orb"}],
        "lines": [{"id": "divine", "primaryValue": 1.0}],
    }
    accessories = {"lines": [
        {"name": "Molten Tenet", "primaryValue": 0.03628}]}
    client._raw = {("exchange", "Currency"): exchange,
                   ("stash", "UniqueAccessories"): accessories}
    # Fresh fetch: the accessories category is SKIPPED (429 /
    # failure in _fetch_all); exchange revalidates fine.
    client._fetch_all = lambda: {("exchange", "Currency"): exchange}
    return client


def test_price_index_survives_failed_category_fetch():
    """BUG B root fix: a category missing from one fetch keeps
    its last good prices instead of unpricing every item in it."""
    prices = _seeded_client()._prices_locked()
    value = prices.lookup("Molten Tenet")
    assert value is not None and abs(value - 0.03628) < 1e-9, value
    # And with that price present, the Favours six all get pills.
    slots = _favours_slots()
    for s in slots:
        if s["name"] == "Molten Tenet":
            s["unit_value"] = value
            s["total"] = value
    specs = overlay.label_specs(slots, RATES, highlight_best=True)
    assert len(specs) == 6, specs


def test_price_index_cold_category_stays_unpriced():
    """No raw overview anywhere (cold start + failed fetch):
    the item honestly has no price — nothing to fall back to."""
    client = NinjaClient("L")
    exchange = {
        "core": {"rates": {"chaos": 25.2, "exalted": 310.0},
                 "items": []},
        "items": [{"id": "divine", "name": "Divine Orb"}],
        "lines": [{"id": "divine", "primaryValue": 1.0}],
    }
    client._fetch_all = lambda: {("exchange", "Currency"): exchange}
    prices = client._prices_locked()
    assert prices.lookup("Molten Tenet") is None


def _gem_scene(gem_type, cell, dx, dy):
    from PIL import Image
    icon = Image.open(
        ss.ICONS_DIR / ss._GEM_ICON_FILES[gem_type]).convert("RGBA")
    ic = icon.resize((cell, cell))
    canvas = Image.new("RGBA", (cell + 40, cell + 40),
                       (8, 10, 38, 255))
    canvas.alpha_composite(ic, (20 + dx, 20 + dy))
    img = Image.new("RGB", (240, 240), (8, 10, 38))
    img.paste(canvas.crop((20, 20, 20 + cell, 20 + cell))
              .convert("RGB"), (50, 50))
    return img, (50, 50, cell, cell)


def test_gem_gate_keeps_real_offset_hits():
    """The cross-stage gate must not lose gems the full search
    finds today, including heavily offset ones (the offset
    search's whole purpose). Offsets/cells measured 2026-12-23:
    every case below was a full-search hit before the gate."""
    # Exact full-search hit list measured 2026-12-23 (pre-gate):
    # cell 72 hits at (0,0)/(4,0)/(-4,3)/(8,-5) for every type;
    # cell 40 only (0,0)/(4,0) for Skill, more for Spirit/Support.
    cases = [(t, 72, dx, dy)
             for t in ss._GEM_ICON_FILES
             for (dx, dy) in ((0, 0), (4, 0), (-4, 3), (8, -5))]
    cases += [(t, 40, dx, dy)
              for t in ss._GEM_ICON_FILES
              for (dx, dy) in ((0, 0), (4, 0))]
    cases += [("Spirit", 40, -4, 3), ("Support", 40, -4, 3),
              ("Spirit", 40, 8, -5), ("Support", 40, 8, -5),
              ("Spirit", 72, -9, -8), ("Support", 72, -9, -8)]
    for gem_type, cell, dx, dy in cases:
        img, rect = _gem_scene(gem_type, cell, dx, dy)
        hit = ss.match_uncut_gem(img, rect)
        assert hit is not None, (gem_type, cell, dx, dy)
        # Bare synthetic icons can confuse Skill/Spirit/Support
        # type (pre-existing matcher behaviour, gate-independent);
        # the gate's contract is that the hit itself survives.
        assert hit[0].startswith("Uncut "), hit


def test_gem_gate_skips_refinement_for_non_gems():
    """A rect with no gem peak exits after the single cross
    batch (one _gem_vectors call), not the full ~28-crop search."""
    from PIL import Image
    img = Image.new("RGB", (240, 240), (30, 60, 30))  # grass-ish
    calls = []
    orig = ss._gem_vectors

    def counting(imgs):
        calls.append(len(imgs))
        return orig(imgs)

    ss._gem_vectors = counting
    try:
        assert ss.match_uncut_gem(img, (50, 50, 72, 72)) is None
    finally:
        ss._gem_vectors = orig
    assert len(calls) == 1, calls


if __name__ == "__main__":
    test_label_specs_six_priced_matches_six_specs()
    test_label_specs_unpriced_slot_is_named_not_silent()
    test_price_index_survives_failed_category_fetch()
    test_price_index_cold_category_stays_unpriced()
    test_gem_gate_keeps_real_offset_hits()
    test_gem_gate_skips_refinement_for_non_gems()
    print("PASS")
