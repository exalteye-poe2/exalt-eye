"""Per-item price-index stickiness (Pierre 2026-12-23, Favours
presses A-D on the same window priced 6/7/6/9 items).

Shyaba was matched by the icon matcher in all four presses
(0.774 / priced / 0.883 / priced) but drew no pill in presses A
and C: the price snapshot serving those presses did not contain
it. A poe.ninja category overview can return 200 with a SUBSET
of the previous snapshot's items (low-volume uniques delist
between snapshots; CDN nodes serve staggered datasets), and
_prices_locked rebuilt the index from the subset alone — the
per-category _raw fallback only covers a FAILED fetch (missing
key), not a successful subset. Fix: the rebuild keeps the
previous index's entry for any name the new data does not
mention (new data always wins where it speaks) — the same
"stale prices beat no prices" principle, one level down.
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

from price_sources import NinjaClient  # noqa: E402

_EXCHANGE = {
    "core": {"rates": {"chaos": 25.2, "exalted": 310.0},
             "items": []},
    "items": [{"id": "divine", "name": "Divine Orb"}],
    "lines": [{"id": "divine", "primaryValue": 1.0}],
}


def _fetch(weapon_lines):
    return lambda: {("exchange", "Currency"): _EXCHANGE,
                    ("stash", "UniqueWeapons"): {
                        "lines": weapon_lines}}


_FULL = [{"name": "Shyaba", "primaryValue": 0.05},
         {"name": "The Watcher in the Dark", "primaryValue": 0.03}]
# Second snapshot: Shyaba delisted (subset body), Watcher moved.
_SUBSET = [{"name": "The Watcher in the Dark", "primaryValue": 0.04}]


def test_item_survives_subset_refresh():
    client = NinjaClient("L")
    client._fetch_all = _fetch(_FULL)
    prices = client._prices_locked()
    assert prices.lookup("Shyaba") == 0.05
    client._fetch_all = _fetch(_SUBSET)
    prices = client._prices_locked()
    # Delisted in the new snapshot: last known price survives, so
    # a matched Shyaba still gets its pill on every press.
    assert prices.lookup("Shyaba") == 0.05, prices.lookup("Shyaba")
    # New data wins where it speaks.
    assert prices.lookup("The Watcher in the Dark") == 0.04
    # The category rows (OCR name index source) keep it too.
    names = [r[0] for r in prices.categories["UniqueWeapons"]]
    assert "Shyaba" in names and "The Watcher in the Dark" in names


def test_cold_subset_stays_unpriced():
    """No previous index (cold start): a subset snapshot honestly
    has no Shyaba price — stickiness must not invent one."""
    client = NinjaClient("L")
    client._fetch_all = _fetch(_SUBSET)
    prices = client._prices_locked()
    assert prices.lookup("Shyaba") is None
    assert prices.lookup("The Watcher in the Dark") == 0.04


if __name__ == "__main__":
    test_item_survives_subset_refresh()
    test_cold_subset_stays_unpriced()
    print("PASS")
