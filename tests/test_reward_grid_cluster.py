"""Detached scenery matches must not survive the reward pass
(Pierre 2026-12-22, video 190cd91d, Ritual Favours 3440x1440).

Scene: Favours grid at x 0.24-0.51w holds 5 items in one sparse
column; a world-scenery icon at x=0.05w icon-matched as a
4.91 div item. scan_reward_window searches the whole left
screen region, so the scenery match joined the result, won
the best-pick star (highest total) and drew far LEFT of the
window, outside the grid. reward_grid_cluster keeps only the
grid's own cluster (plus anything near its bounding box);
reward_slot_attached bounds cross-pass near-miss promotions
to the same grid.

Run:  python -m pytest tests/test_reward_grid_cluster.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
import stash_scan as ss

CELL = 141  # Favours cell pitch at 3440x1440


def _slot(x, y, name="Item", total=0.5, w=CELL, h=CELL):
    return {"rect": (x, y, w, h), "name": name,
            "unit_value": total, "total": total, "count": 1,
            "score": 0.9}


def _favours_column():
    # Video 190cd91d: one populated column (x=847) of the
    # Favours grid, five items down the rows.
    return [_slot(847, 360 + i * 141, f"Reward {i}")
            for i in range(5)]


def test_scenery_match_far_left_dropped():
    stray = _slot(170, 1150, "Scenery Star", total=4.91)
    out = ss.reward_grid_cluster(_favours_column() + [stray])
    assert [s["name"] for s in out] == [f"Reward {i}"
                                        for i in range(5)]


def test_star_stays_on_grid_after_cluster():
    stray = _slot(170, 1150, "Scenery Star", total=4.91)
    out = ss.reward_grid_cluster(_favours_column() + [stray])
    best = max(out, key=lambda s: s["total"])
    assert best["name"] != "Scenery Star"
    # Every drawn rect sits inside the grid's x band.
    assert all(800 <= s["rect"][0] <= 900 for s in out)


def test_sparse_single_column_kept():
    col = _favours_column()
    assert ss.reward_grid_cluster(col) == col


def test_full_grid_kept():
    grid = [_slot(847 + c * CELL, 360 + r * CELL)
            for r in range(3) for c in range(4)]
    assert ss.reward_grid_cluster(grid) == grid


def test_two_slots_never_filtered():
    pair = [_slot(847, 360), _slot(170, 1150, "Far", total=9.9)]
    assert ss.reward_grid_cluster(pair) == pair


def test_comparable_clusters_kept():
    # 2 vs 2: no cluster reaches >=3, so nothing may drop —
    # the filter never guesses between two plausible grids.
    a = [_slot(847, 360), _slot(847, 501)]
    b = [_slot(170, 1150), _slot(170, 1291)]
    assert len(ss.reward_grid_cluster(a + b)) == 4


def test_grid_item_split_by_pitch_estimate_survives():
    # A real grid item one cell right of the main cluster's
    # bounding box (but within ~3.2 pitches) must survive even
    # when the pitch estimate split it into its own cluster.
    grid = [_slot(847, 360 + i * 141) for i in range(4)]
    neighbour = _slot(847 + 2 * CELL, 360, "Edge Item")
    out = ss.reward_grid_cluster(grid + [neighbour])
    assert "Edge Item" in [s["name"] for s in out]


def test_attached_promotion_on_grid():
    grid = _favours_column()
    inside = _slot(847 + CELL, 360, "Searing Touch")
    assert ss.reward_slot_attached(inside, grid)


def test_attached_promotion_overlapping():
    grid = _favours_column()
    overlap = _slot(860, 380, "Near Twin")
    assert ss.reward_slot_attached(overlap, grid)


def test_detached_promotion_rejected():
    grid = _favours_column()
    stray = _slot(170, 1150, "Scenery Agreement")
    assert not ss.reward_slot_attached(stray, grid)


def test_attached_empty_grid_rejects():
    assert not ss.reward_slot_attached(_slot(847, 360), [])


def test_close_scenery_match_not_chained_by_footprints():
    # Pierre's Bloodwood Favours press (2026-12-26, build 13):
    # the matched set's multi-cell footprints (218/292px)
    # inflate the median-max-side pitch estimate to 145 on a
    # 72-pitch grid, doubling the chaining reach — a
    # fire-texture 'Opportunity' 373px left of the grid
    # chained into the winning cluster (the live drop message
    # read "grid x 410-992": the scenery rect WAS the bbox
    # edge), tied the real Opportunity at 9.9 ex and took the
    # best-pick star outside the window. With the true cell
    # pitch both scenery matches are detached and drop; the
    # real items — stacked multi-cell uniques included — all
    # stay, and the star stays on the real Opportunity.
    def s(x, y, w, h, name, total):
        return {"rect": (x, y, w, h), "name": name,
                "unit_value": total, "total": total, "count": 1,
                "score": 0.9}
    matched = [
        s(847, 351, 145, 218, "Prayers for Rain", 3.0),
        s(843, 564, 145, 145, "Amor Mandragora", 2.0),
        s(919, 711, 72, 292, "Dusk Vigil", 4.0),
        s(783, 898, 72, 145, "Opportunity", 9.9),      # real
        s(410, 691, 76, 155, "Opportunity", 9.9),      # scenery
        s(1619, 1144, 76, 155, "Opportunity", 9.9),    # scenery
        s(853, 858, 72, 72, "Arakaali's Gift", 5.0),
        s(843, 783, 72, 72, "Breath of the Mountains", 1.0),
    ]
    out = ss.reward_grid_cluster(matched)
    kept = {(s_["name"], s_["rect"][:2]) for s_ in out}
    assert ("Opportunity", (410, 691)) not in kept
    assert ("Opportunity", (1619, 1144)) not in kept
    assert kept == {(s_["name"], s_["rect"][:2])
                    for s_ in matched
                    if s_["rect"][0] not in (410, 1619)}
    best = max(out, key=lambda s_: s_["total"])
    assert best["rect"][:2] == (783, 898)
