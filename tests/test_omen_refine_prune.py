"""Omen of Resurgence lost to the reward refine prune
(Pierre 2026-12-23, video frames of a live Favours window).

Fixture: tests/fixtures/omen_favours_clean.png — the Favours
window from Pierre's video, before pills (1720x720, half of his
native 3440x1440). Eight priceable items; the Omen of Resurgence
sits in the bottom-left cell (true origin (424, 494) at this
scale, refine score 0.878 — comfortably over the 0.80 refined
bar). detect_slots never lands on the true origin (the window's
candle/frame art eats the cell's navy): the nearest candidate
rects are (412, 488) and (436, 501), whose DIRECT scores are
0.24 / 0.21 — only the offset refine can save the omen.

The reward-mode prune in _scan_cells cut the refine search list
by coarse rank at 20. On this grid the searched list runs to 94
rects (gear component cells + scenery twins): (436, 501) ranked
24th by coarse best (0.549) and (412, 488) fell under the 0.38
coarse floor (0.37) — so neither was ever refined and the omen
drew no pill, while every other item priced. Cap is now 32
(same as stash mode); the refined-acceptance bar is unchanged.

Run:  python -m pytest tests/test_omen_refine_prune.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("keyboard", "tkinter"):
    sys.modules.setdefault(_m, types.ModuleType(_m))

import stash_scan as ss  # noqa: E402
from PIL import Image  # noqa: E402

FIXTURE = (Path(__file__).resolve().parent / "fixtures"
           / "omen_favours_clean.png")

EXPECTED = {"Beetlebite", "Atsak's Sight", "Gloamgown",
            "Liminal Coil", "Rondel de Ezo", "Innsmouth",
            "Omen of Resurgence"}


def test_omen_not_pruned_from_refine():
    manifest = ss._load_manifest()
    names, matrix, coarse, metas = ss.load_templates_with_meta(
        manifest)
    img = Image.open(FIXTURE).convert("RGB")
    res = ss.scan_reward_window(
        img, names, matrix, lambda n: 1.0, coarse=coarse,
        template_meta=metas, time_budget=60.0)
    found = {m["name"] for m in res["matches"]}
    assert EXPECTED <= found, (
        f"missing {EXPECTED - found}; got {sorted(found)}")
    omen = next(m for m in res["matches"]
                if m["name"] == "Omen of Resurgence")
    assert omen["score"] >= 0.80, omen


if __name__ == "__main__":
    test_omen_not_pruned_from_refine()
    print("PASS")
