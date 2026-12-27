"""Unit tests for screen_scan.match_lines (pure logic, runs anywhere).

Run:  python -m pytest tests/test_scan_match.py   (or plain python)
"""
import sys
import types
from pathlib import Path
for _mod in ("keyboard", "tkinter"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

sys.path.insert(0, str(Path(__file__).parent.parent))

from screen_scan import (build_name_index, group_ocr_boxes,
                         left_panel_retry_image, match_lines,
                         merge_ocr_matches, ocr_left_panel_retry_lines)

# Fake poe.ninja-style categories: {category: [(name, divine value)]}
CATEGORIES = {
    "Currency": [("Divine Orb", 1.0), ("Exalted Orb", 0.0033),
                 ("Perfect Chaos Orb", 0.5), ("Perfect Exalted Orb", 0.02),
                 ("Greater Exalted Orb", 0.02), ("Chaos Orb", 0.046),
                 ("Greater Jeweller's Orb", 0.008851),
                 ("Cyclonic Alloy", 0.0048)],
    "Ritual": [("Omen of Light", 11.75), ("Omen of Whittling", 2.5)],
    "Abyss": [("Tecrods Gaze", 14.64), ("Ancient Jawbone", 4.11)],
    "UniqueAccessories": [("Headhunter", 400.0), ("Headhunter", 420.0)],
}
INDEX = build_name_index(CATEGORIES)


def by_name(results):
    return {r["name"]: r for r in results}


def test_index_keeps_cheapest_variant():
    assert INDEX["Headhunter"] == 400.0


def test_exact_and_substring_and_count():
    lines = [
        "Divine Orb",                    # exact
        "Omen of Light x3",              # count suffix
        "Reward: Ancient Jawbone (x2)",  # name inside longer line + count
        "some random UI text here",      # garbage, no match
        "ab",                            # too short, ignored
        "",                              # empty
    ]
    res = by_name(match_lines(lines, INDEX))
    assert res["Divine Orb"]["count"] == 1
    assert res["Divine Orb"]["total"] == 1.0
    assert res["Omen of Light"]["count"] == 3
    assert abs(res["Omen of Light"]["total"] - 35.25) < 1e-9
    assert res["Ancient Jawbone"]["count"] == 2
    assert len(res) == 3


def test_longest_name_wins():
    # Both "Exalted Orb" and "Greater Exalted Orb" are substrings.
    res = match_lines(["Greater Exalted Orb"], INDEX)
    assert [r["name"] for r in res] == ["Greater Exalted Orb"]


def test_apostrophe_and_fuzzy_ocr_misread():
    lines = [
        "Tecrod's Gaze",   # real in-game text; index name lacks apostrophe
        "Divine 0rb",      # OCR misread (0 for O) -> fuzzy match
        "Omen of Light",   # duplicate of next line, deduped
        "Omen of Light x2",  # larger count wins on dedupe
    ]
    res = by_name(match_lines(lines, INDEX))
    assert res["Tecrods Gaze"]["total"] == 14.64
    assert res["Divine Orb"]["count"] == 1
    assert res["Omen of Light"]["count"] == 2
    assert len(res) == 3


def test_sorted_by_total_descending():
    lines = ["Chaos Orb x10", "Headhunter", "Divine Orb x5"]
    res = match_lines(lines, INDEX)
    assert [r["name"] for r in res] == ["Headhunter", "Divine Orb",
                                        "Chaos Orb"]


def test_garbage_matches_nothing():
    lines = ["Character", "Inventory", "Level 92", "Fire Resistance",
             "Click to travel", "x"]
    assert match_lines(lines, INDEX) == []


def test_basic_currency_names_and_small_prices():
    """Regression 2026-12-19: basic currency showed 'no poe.ninja
    price' — exchange overview names live in top-level "items"
    (alch->Orb of Alchemy), not core.items. Small values must not
    round to 0."""
    import price_sources as ps
    rates = {"exalted": 304.8, "chaos": 21.85}
    assert ps.format_price(0.0002576, rates) == "0.08 ex"   # Lesser Jeweller's
    assert ps.format_price(0.0008159, rates) == "0.25 ex"   # Augmentation
    assert ps.format_price(0.01391, rates) == "4.2 ex"      # Vaal
    assert ps.format_price(0.00004036, rates) == "0.01 ex"  # Wisdom
    print("PASS test_basic_currency_names_and_small_prices")


test_basic_currency_names_and_small_prices()


def test_runeshape_word_boxes_group_and_price():
    """Regression 2026-12-20: Runeshape Combinations panel. Windows
    OCR returns per-word boxes; ungrouped words never matched
    multi-word names -> 'Nothing priced found'."""
    boxes = [
        ("Runeshape", 300, 160, 90, 22), ("Combinations", 400, 160, 110, 22),
        ("1x", 470, 265, 25, 20), ("Perfect", 505, 265, 70, 20),
        ("Chaos", 585, 265, 60, 20), ("Orb", 655, 265, 40, 20),
        ("1x", 460, 355, 25, 20), ("Perfect", 495, 355, 70, 20),
        ("Exalted", 575, 355, 75, 20), ("Orb", 660, 355, 40, 20),
        ("GAME", 1500, 190, 80, 24), ("PAUSED", 1590, 190, 90, 24),
    ]
    lines = group_ocr_boxes(boxes)
    texts = [t for t, *_ in lines]
    assert "1x Perfect Chaos Orb" in texts, texts
    assert "1x Perfect Exalted Orb" in texts, texts
    res = match_lines(lines, INDEX)
    assert [r["name"] for r in res] == ["Perfect Chaos Orb",
                                        "Perfect Exalted Orb"], res
    assert res[0]["count"] == 1 and res[0]["rect"][1] == 265

def test_runeshape_far_right_word_does_not_stretch_row():
    """Regression 2026-12-20 (image-0e004211): a far-right word with
    slightly higher cy processed first swallowed the Chaos row, rect
    stretched to inventory, star pill landed top-right, Chaos row
    looked missing. Both rows must price, rects stay in panel."""
    boxes = [
        ("remain", 3300, 258, 80, 20),
        ("1x", 470, 265, 25, 20), ("Perfect", 505, 265, 70, 20),
        ("Chaos", 585, 265, 60, 20), ("Orb", 655, 265, 40, 20),
        ("1x", 460, 355, 25, 20), ("Perfect", 495, 355, 70, 20),
        ("Exalted", 575, 355, 75, 20), ("Orb", 660, 355, 40, 20),
    ]
    res = match_lines(group_ocr_boxes(boxes), INDEX)
    assert [r["name"] for r in res] == ["Perfect Chaos Orb",
                                        "Perfect Exalted Orb"], res
    for r in res:
        x, y, w, h = r["rect"]
        assert x + w < 900, r  # panel-local, not stretched right


def test_ctrlf_labels_both_runeshape_rows_star_in_panel():
    """OCR pills + icon labels together; same-name icon false-match
    in inventory ignored; star on best (Chaos) inside panel."""
    import overlay
    matches = [
        {"name": "Perfect Chaos Orb", "count": 1, "unit_value": 1.85,
         "total": 1.85, "source": "name", "rect": (470, 265, 225, 20)},
        {"name": "Perfect Exalted Orb", "count": 1, "unit_value": 1.77,
         "total": 1.77, "source": "name", "rect": (460, 355, 240, 20)},
    ]
    icon_slots = [
        {"name": "Perfect Chaos Orb", "count": 1, "unit_value": 1.85,
         "total": 1.85, "rect": (3300, 250, 70, 70)},  # inventory false
        {"name": "Divine Orb", "count": 1, "unit_value": 1.0,
         "total": 1.0, "rect": (3350, 400, 70, 70)},  # right region
    ]
    slots = overlay.ctrlf_label_slots(matches, icon_slots, 3440)
    specs = overlay.label_specs(slots, {"chaos": 23.3},
                                highlight_best=True)
    assert len(specs) == 2, specs
    starred = [sp for sp in specs if sp[2].startswith("★")]
    assert len(starred) == 1 and "1.85" in starred[0][2], specs
    assert all(sp[0] < 3440 * 0.72 for sp in specs), specs
    assert starred[0][1] < 300, specs  # Chaos row, in panel
    # Same RIGHT-edge column, based at the panel border
    # estimate (max text-right 700 + 44 - 6 = 738, shared by
    # every pill — 2026-12-22 22:31, _printed_panel_right)
    # and shifted right since 2026-12-23: "★ 1.85 div"
    # (~84px drawn) would start at ~654 at the base edge,
    # covering the 700 text end, so the column moves until
    # the widest pill clears the longest line (see
    # _printed_clear_of_text).
    assert specs[0][0] == specs[1][0] > 700 + 38, specs
    assert specs[0][0] - 84 >= 700, specs
    assert all(sp[5] == "panel-right" for sp in specs), specs
    # Vertically centred on each text row (video c012: pill
    # centres measured 13px above glyph centres at spec y =
    # centre + 9, so anchor shifted down 13 -> centre + 22).
    ys = sorted(sp[1] for sp in specs)
    assert ys == [265 + 10 + 22, 355 + 10 + 22], specs
    # Right sides one pixel column regardless of width/★.
    assert len({sp[0] for sp in specs}) == 1, specs
    # Sparse icon matches -> wait for OCR; reward grid -> cap.
    assert overlay.ocr_join_timeout(0) is None
    assert overlay.ocr_join_timeout(2) is None
    assert overlay.ocr_join_timeout(3) == 1.2
    # Printed hits + sparse icon = drop icon; reward grid kept.
    assert not overlay.use_icon_result(2, 1)
    assert overlay.use_icon_result(1, 5)
    assert overlay.use_icon_result(0, 1)
    # Cancelled icon pass returns immediately, no geometries run.
    import threading
    import stash_scan
    ev = threading.Event(); ev.set()
    res = stash_scan.scan_reward_window(
        None, [], None, lambda n: None, cancel_event=ev)
    assert res["matches"] == [] and res["slots"] == []


def test_left_panel_ocr_retry_recovers_runeshape_row():
    """Regression 2026-12-20 (video ea91...): second Ctrl+F on the
    same Runeshape panel said Nothing priced found — full-screen
    OCR intermittently drops the small "1x Divine Orb" row. The
    bounded left-panel crop/upscale/threshold retry must recover
    it, with the rect mapped back to screenshot coordinates."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (3440, 1440), (40, 35, 30))       # dark game
    d = ImageDraw.Draw(img)
    d.rectangle([20, 110, 800, 950], fill=(205, 190, 160))   # parchment
    d.rectangle([560, 190, 720, 212], fill=(60, 50, 40))     # text row
    crop, ox, oy, scale = left_panel_retry_image(img)
    # Height-capped crop (0.62h, excludes fire scenery right of
    # the panel on ultrawide), upscaled 2x, under OCR limit.
    assert crop.width == int(1440 * 0.62) * 2, crop.size
    assert max(crop.size) <= 2400 and scale == 2.0
    assert oy == int(1440 * 0.03)
    # Thresholded bilevel, dark text on white (parchment polarity).
    assert set(crop.getdata()) <= {0, 255}
    assert crop.getpixel((1500, 300)) == 255   # parchment -> white
    assert crop.getpixel((1250, 330)) == 0     # text row -> black
    # Gray variant: same crop geometry, NOT bilevel — independent
    # second look when threshold reads nothing (video 81a4f854).
    gcrop, _, _, gscale = left_panel_retry_image(img, variant="gray")
    assert gcrop.size == crop.size and gscale == scale
    assert len(set(gcrop.getdata())) > 2

    # Fake OCR on the crop: words at 2x coords for the Divine row
    # (original row x560-720 y190-212, crop origin y=43).
    def fake_ocr(crop_img):
        assert crop_img.size == crop.size
        return [("1x", 1120, 294, 50, 40), ("Divine", 1180, 294, 110, 40),
                ("Orb", 1300, 294, 70, 40)]
    lines = ocr_left_panel_retry_lines(img, ocr_fn=fake_ocr)
    assert [t for t, *_ in lines] == ["1x Divine Orb"], lines
    res = match_lines(lines, INDEX)
    assert [r["name"] for r in res] == ["Divine Orb"], res
    x, y, w, h = res[0]["rect"]
    assert abs(x - 560) < 2 and abs(y - 190) < 2, res[0]["rect"]
    assert x + w < 800, res[0]["rect"]  # pill anchors inside panel

    # Dark panel (light text) inverts to dark-on-light for OCR.
    dark = Image.new("RGB", (1920, 1080), (15, 15, 20))
    ImageDraw.Draw(dark).rectangle([100, 100, 400, 130],
                                   fill=(230, 230, 230))
    dcrop, _, _, _ = left_panel_retry_image(dark)
    assert dcrop.getpixel((50, 50)) == 255      # bg -> white
    assert dcrop.getpixel((300, 160)) == 0      # text -> black

    # Gate (video 81a4f854): zero hits ALWAYS retries — a slow
    # first pass (parallel icon contention) must not veto the
    # only recovery; one left-panel row = partial printed list.
    import overlay
    assert overlay.should_ocr_retry(0, 0.35)
    assert overlay.should_ocr_retry(0, 3.0)       # slow: still retry
    assert overlay.should_ocr_retry(1, 0.35, left_match=True)
    assert not overlay.should_ocr_retry(1, 0.35)   # lone ground label


def test_label_draw_right_edges_flush():
    """Draw-path geometry (image-81e2b50f): ★1.85 pill measured
    x770-852, 1.77 pill x789-852 — right edges already flush,
    lefts differ by the star width. Lock it in through the real
    LabelOverlay.draw with a fake canvas: same spec_x, different
    text widths -> pill rect right edges identical. Since
    2026-12-26 the draw renders fragments (number only, orb
    icon after it), so the fake's widths key on the DRAWN
    fragments ("★ 1.85" / "1.77", unit words dropped) and its
    bbox honours the 'sw' anchor the fragments are placed with."""
    import overlay

    class FakeWin:
        def geometry(self, *_a): pass
        def deiconify(self): pass
        def update_idletasks(self): pass
        def attributes(self, *_a): pass
        def lift(self): pass
        def winfo_screenwidth(self): return 3440
        def winfo_screenheight(self): return 1440
        def winfo_width(self): return 3440
        def winfo_height(self): return 1440
        def winfo_x(self): return 0
        def winfo_y(self): return 0
        def winfo_viewable(self): return 1

    class FakeCanvas:
        WIDTHS = {"★ 1.85": 62, "1.77": 43}

        def __init__(self):
            self.texts, self.rects, self.images = {}, [], []
            self._next = 0

        def delete(self, *_a): pass
        def tag_lower(self, *_a): pass
        def find_all(self): return list(range(self._next))

        def gettags(self, _item): return ("gen1",)
        def winfo_width(self): return 3440
        def winfo_height(self): return 1440

        def create_text(self, x, y, text=None, anchor=None, **_kw):
            self._next += 1
            self.texts[self._next] = (x, y, text, anchor)
            return self._next

        def bbox(self, tid):
            x, y, text, anchor = self.texts[tid]
            w = self.WIDTHS[text]
            if anchor == "sw":
                return (x, y - 20, x + w, y)
            return (x - w, y - 20, x, y)

        def move(self, tid, dx, dy):
            x, y, text, anchor = self.texts[tid]
            self.texts[tid] = (x + dx, y + dy, text, anchor)

        def create_image(self, x, y, **_kw):
            self._next += 1
            self.images.append((x, y))
            return self._next

        def create_rectangle(self, x0, y0, x1, y1, **_kw):
            self._next += 1
            self.rects.append((x0, y0, x1, y1))
            return self._next

    lo = overlay.LabelOverlay.__new__(overlay.LabelOverlay)
    lo.win, lo.canvas = FakeWin(), FakeCanvas()
    lo.pill_rects, lo._gen, lo._geom = [], 0, None
    lo._ensure_window = lambda: None
    lo.draw([(850, 300, "★ 1.85 div", "#ffd75e"),
             (850, 408, "1.77 div", "#ffd75e")])
    # One fragment per pill, drawn text has no unit word.
    assert [t[2] for t in lo.canvas.texts.values()] \
        == ["★ 1.85", "1.77"]
    assert [t[3] for t in lo.canvas.texts.values()] == ["sw", "sw"]
    assert len(lo.canvas.rects) == 2, lo.canvas.rects
    # Right sides one pixel column; lefts differ (star width).
    assert lo.canvas.rects[0][2] == lo.canvas.rects[1][2] == 854
    assert lo.canvas.rects[0][0] < lo.canvas.rects[1][0]


def test_runeshape_many_rows_non_skill_priced_skills_left():
    """Video 4ca617... frame 7.9s: 10-row Runeshape panel. Named
    skill/support gems have no poe.ninja price (only Uncut gems are
    priced — 'Skill Level 20: Hollow Shell' is NOT an Uncut Skill
    Gem Level 20, pricing it as one would star a phantom 2.87 div)
    and Pierre confirmed leaving them. Every NON-skill row must
    price: 3 Saqawal runes + Verisium Pile, star on the Sky rune.
    Values/rates are the live 2026-12-20 poe.ninja ones."""
    import overlay
    index = build_name_index({
        "Runes": [("Saqawal's Rune of Memory", 0.01294),
                  ("Saqawal's Rune of the Sky", 0.04492),
                  ("Saqawal's Rune of Erosion", 0.02141)],
        "Verisium": [("Verisium", 0.00009071),
                     ("Exceptional Verisium", 0.003465)],
        "UncutGems": [("Uncut Skill Gem (Level 20)", 2.87),
                      ("Uncut Support Gem (Level 5)", 0.01311)],
    })
    # Word boxes at 3440x1440: right-aligned reward text, row
    # pitch 108px starting y=150 (measured off the video frame).
    rows = [
        "Skill Level 20: Hollow Shell",
        "Skill Level 20: Explosive Transmutation",
        "Skill Level 20: Animus Splinters",
        "1x Saqawal's Rune of Memory",
        "1x Saqawal's Rune of the Sky",
        "1x Saqawal's Rune of Erosion",
        "Verisium Pile",
        "Skill: Rain of Blades",
        "Support: Runic Infusion",
        "Support: Runic Extraction",
    ]
    boxes = []
    for i, row in enumerate(rows):
        x = 700  # right edge; words laid out right-to-left widths
        words = row.split()
        widths = [len(w) * 11 + 8 for w in words]
        x -= sum(widths) + 10 * (len(words) - 1)
        for w, ww in zip(words, widths):
            boxes.append((w, x, 150 + i * 108, ww, 24))
            x += ww + 10
    res = match_lines(group_ocr_boxes(boxes), index)
    assert [r["name"] for r in res] == [
        "Saqawal's Rune of the Sky", "Saqawal's Rune of Erosion",
        "Saqawal's Rune of Memory", "Verisium"], res
    # Pills: 4, star on Sky (row 5), right edges one column.
    matches = overlay.merge_scan_matches(res, [])
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(matches, [], 3440),
        {"chaos": 24.66, "exalted": 328.5}, highlight_best=True)
    assert len(specs) == 4, specs
    texts = sorted(sp[2] for sp in specs)
    assert texts == ["0.03 ex", "4.3 ex", "7.0 ex",
                     "★ 1.1 chaos"], texts
    starred = [sp for sp in specs if sp[2].startswith("★")]
    assert len(starred) == 1, specs
    assert starred[0][1] == 150 + 4 * 108 + 12 + 22, specs  # Sky row
    assert len({sp[0] for sp in specs}) == 1, specs  # one x column
    # Partial OCR drop: first pass loses the Verisium row, retry
    # loses a rune row — merged, all 4 non-skill rows price; a row
    # both passes read stays a single pill.
    first = [r for r in res if r["name"] != "Verisium"]
    retry = [r for r in res if "Erosion" not in r["name"]]
    merged = merge_ocr_matches(first, retry)
    assert [r["name"] for r in merged] == [r["name"] for r in res]
    # Identical items on separate rows each get a pill (per-name
    # dedupe used to swallow the second row).
    dup = match_lines(
        [("1x Saqawal's Rune of the Sky", 400, 474, 300, 24),
         ("1x Saqawal's Rune of the Sky", 400, 582, 300, 24),
         ("1x Saqawal's Rune of the Sky", 402, 476, 300, 24)], index)
    assert len(dup) == 2, dup  # 2 rows; 3rd box = same-row re-read
    dup_specs = overlay.label_specs(
        overlay.ctrlf_label_slots(
            overlay.merge_scan_matches(dup, []), [], 3440),
        {"chaos": 24.66, "exalted": 328.5}, highlight_best=True)
    assert len(dup_specs) == 2, dup_specs
    # Retry gate: printed list retries even with hits and even
    # after a slow first pass (video 81a4f854).
    assert overlay.printed_panel_detected(res, 3440)
    assert overlay.printed_panel_detected(res[:1], 3440)
    assert overlay.should_ocr_retry(4, 0.35, printed_panel=True)
    assert not overlay.should_ocr_retry(4, 0.35)
    assert overlay.should_ocr_retry(4, 3.0, printed_panel=True)


def test_greater_jewellers_orb_apostrophe_variants():
    """Regression 2026-12-20 (image-a796ad50): Runeshape rows
    Unique Jewellery / 1x Greater Jeweller's Orb / 1x Cyclonic
    Alloy / 3x Exalted Orb — Cyclonic (1.6 ex) and Exalted
    (star 3.0 ex) pill'd, Greater Jeweller's (~2.9 ex) missing.
    OCR splits/drops the possessive and returns curly/backtick
    apostrophes; every form must price, in a longer grouped line
    too (whole-line fuzzy alone dilutes below threshold)."""
    rows = [
        ("Unique Jewellery", 480, 190, 220, 24),
        ("1x Greater Jeweller ’s Orb", 430, 298, 270, 24),
        ("1x Cyclonic Alloy", 520, 406, 180, 24),
        ("3x Exalted Orb", 540, 514, 160, 24),
    ]
    res = match_lines(rows, INDEX)
    assert [r["name"] for r in res] == [
        "Exalted Orb", "Greater Jeweller's Orb", "Cyclonic Alloy"], res
    assert res[0]["count"] == 3 and res[1]["count"] == 1
    for variant in [
            "1x Greater Jeweller's Orb", "1x Greater Jeweller’s Orb",
            "1x Greater Jeweller`s Orb", "1x Greater Jeweller´s Orb",
            "1x Greater Jeweller s Orb", "1x Greater Jeweller Orb",
            "1x Greater Jewellers Orb",
            # split possessive + extra grouped panel text, and a
            # one-letter misread in a longer line (window fuzzy)
            "Runeshape 1x Greater Jeweller ’s Orb Combinations",
            "Runeshape 1x Greater Jeweler ’s Orb Combinations"]:
        got = match_lines([variant], INDEX)
        assert [r["name"] for r in got] == ["Greater Jeweller's Orb"], \
            (variant, got)


def test_lesser_jewellers_orb_runeshape_screenshot():
    """Regression 2026-12-20 (image-ea6cf05e, Pierre Windows):
    Runeshape rows Greater Augmentation / Uncut Spirit 19 /
    Lesser Jeweller's Orb / Regal / Exalted — every row pill'd
    except Lesser (~0.06 ex at live rates). Live poe.ninja value
    0.0001675 div, rates exalted 334.1 / chaos 25.33. Exact text
    always matched; the failure modes are (a) OCR misreading the
    first word in a grouped line (first-word candidate index
    never candidated the name) and (b) an icon false-match with
    a bigger total replacing the printed row in the merge, then
    being dropped as right-region. Both must price now."""
    import overlay
    index = build_name_index({"Currency": [
        ("Greater Orb of Augmentation", 0.001829),
        ("Lesser Jeweller's Orb", 0.0001675),
        ("Greater Jeweller's Orb", 0.008305),
        ("Regal Orb", 0.00262), ("Exalted Orb", 0.002993)],
        "UncutGems": [("Uncut Spirit Gem (Level 19)", 0.09323)]})
    rows = [("3x Greater Orb of Augmentation", 430, 190, 270, 24),
            ("1x Uncut Spirit Gem (Level 19)", 430, 248, 270, 24),
            ("1x Lesser Jeweller's Orb", 470, 306, 230, 24),
            ("3x Regal Orb", 560, 364, 140, 24),
            ("2x Exalted Orb", 540, 422, 160, 24)]
    res = match_lines(rows, index)
    assert [r["name"] for r in res] == [
        "Uncut Spirit Gem (Level 19)", "Regal Orb", "Exalted Orb",
        "Greater Orb of Augmentation", "Lesser Jeweller's Orb"], res
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(
            overlay.merge_scan_matches(res, []), [], 3440),
        {"chaos": 25.33, "exalted": 334.1}, highlight_best=True)
    assert len(specs) == 5, specs
    assert "0.06 ex" in [sp[2] for sp in specs], specs
    # (a) first-word misread inside a longer grouped line.
    for variant in ["Runeshape 1x Lessar Jeweller's Orb Combinations",
                    "FE 1x Lessar Jeweller Orb FE",
                    "Runeshape 1x Lesser Jeweler Orb Combinations"]:
        got = match_lines([variant], index)
        assert [r["name"] for r in got] == ["Lesser Jeweller's Orb"], \
            (variant, got)
    # (b) icon false-match (bigger total, right-region rect) must
    # not steal/replace the printed Lesser row.
    icon = [{"name": "Lesser Jeweller's Orb", "count": 10,
             "unit_value": 0.0001675, "total": 0.001675,
             "rect": (3200, 800, 70, 70)}]
    merged = overlay.merge_scan_matches(res, icon)
    lesser = [m for m in merged
              if m["name"] == "Lesser Jeweller's Orb"]
    assert len(lesser) == 1 and lesser[0]["source"] == "name" \
        and lesser[0]["count"] == 1, merged
    specs = overlay.label_specs(
        overlay.ctrlf_label_slots(merged, icon, 3440),
        {"chaos": 25.33, "exalted": 334.1}, highlight_best=True)
    assert len(specs) == 5 and "0.06 ex" in [sp[2] for sp in specs], specs


def test_fenumus_rune_possessive_variants():
    # Video c7b7 Runeshape: Fenumus' Rune of Agony/Draining/
    # Spinning rows got no pills (false inventory routing +
    # possessive OCR forms). Every apostrophe form must price.
    index={"Fenumus' Rune of Agony":0.03865,
           "Fenumus' Rune of Draining":0.03549,
           "Fenumus' Rune of Spinning":0.02516}
    rows=[("1x Fenumus' Rune of Agony",430,190,283,36),
          ("1x Fenumus’Rune of Draining",430,298,283,36),
          ("1x Fenumus s Rune of Spinning",430,406,283,36)]
    res=match_lines(rows,index)
    assert [r["name"] for r in res]==[
        "Fenumus' Rune of Agony","Fenumus' Rune of Draining",
        "Fenumus' Rune of Spinning"], res


def test_jeweler_spelling_and_text_crop():
    import screen_scan
    idx={"Greater Jeweller's Orb":0.0088,"Lesser Jeweller's Orb":0.00029}
    for line in ["1x Greater Jeweler's Orb","1x Lesser Jeweler Orb",
                 "1x Greater Jeweller s Orb"]:
        m=screen_scan.match_lines([(line,430,190,283,36)],idx)
        assert len(m)==1 and "Jeweller" in m[0]["name"], (line,m)
    from PIL import Image
    img=Image.new("RGB",(3440,1440),(200,180,140))
    for v in ("text","textthresh"):
        crop,ox,oy,scale=screen_scan.left_panel_retry_image(img,v)
        assert ox==int(1440*0.23) and crop.width>0, (v,ox)



def test_printed_dictionary_all_names_mutations():
    # Every printed-reward name class: 1-2 glyph OCR errors,
    # possessive splits, confusables must still match itself.
    import screen_scan
    names=["Greater Jeweller's Orb","Lesser Jeweller's Orb",
      "Perfect Jeweller's Orb","Fenumus' Rune of Agony",
      "Fenumus' Rune of Draining","Fenumus' Rune of Spinning",
      "Farrul's Rune of the Chase","Lady Hestra's Rune of Winter",
      "Vorana's Saga","Greater Exalted Orb","Perfect Chaos Orb",
      "Divine Orb","Cyclonic Alloy","Gemcutter's Prism",
      "Glassblower's Bauble","Orb of Transmutation",
      "Orb of Augmentation","Orb of Alchemy","Regal Orb",
      "Vaal Orb","Chaos Orb","Exalted Orb","Annulment Orb",
      "Greater Orb of Transmutation","Greater Orb of Augmentation",
      "Perfect Orb of Transmutation","Uncut Skill Gem",
      "Uncut Spirit Gem","Uncut Support Gem","Thaumaturgic Flux",
      "Essence of Abrasion","Greater Essence of Abrasion",
      "Perfect Essence of Battle","Omen of Light",
      "Omen of Whittling","Omen of Chance","Sanguar Thread",
      "Sanguar Resin","Crimson Iron","Sanguine Iron",
      "Scarlet Hide","Incurable Hide","Bloodvial of Rithva",
      "Bloodvial of Eldra","Armourer's Scrap","Blacksmith's Whetstone",
      "Arcanist's Etcher","Artificer's Orb","Mirror of Kalandra",
      "Hinekora's Lock","Fracturing Orb","Deregulation Scroll"]
    idx={n:0.01*(i+1) for i,n in enumerate(names)}
    def mutate(name):
        toks=name.split()
        # drop a letter from longest token + confusable swap
        i=max(range(len(toks)),key=lambda j:len(toks[j]))
        t=toks[i].replace("'","")
        if len(t)>4: t=t[:2]+t[3:]
        toks[i]=t
        return "1x "+" ".join(toks)
    for name in names:
        for line in [f"1x {name}",mutate(name),
                     f"2x {name.replace(chr(39),' ’s ')}",
                     f"1x {name.replace('Orb','0rb')}"]:
            m=screen_scan.match_lines([(line,430,190,283,36)],idx)
            assert m and m[0]["name"]==name,(name,line,m)
    # unrelated line must not match
    assert screen_scan.match_lines(
        [("hello world this is chat",430,190,283,36)],idx)==[]


def test_consensus_row_geometry_votes():
    import screen_scan
    def row(name,y,score=1.0):
        return {"name":name,"count":1,"unit_value":0.01,"total":0.01,
                "rect":(430,y,283,36),"score":score}
    variants=[
      [row("Fenumus' Rune of Agony",190),row("Greater Jeweller's Orb",244),
       row("Cyclonic Alloy",298),row("Exalted Orb",352)],
      [row("Fenumus' Rune of Agony",192),row("Lesser Jeweller's Orb",246),
       row("Cyclonic Alloy",300),row("Exalted Orb",354),
       row("Divine Orb",900)],  # scenery, off-grid single vote
      [row("Fenumus' Rune of Agony",191),row("Greater Jeweller's Orb",245),
       row("Cyclonic Alloy",299),row("Exalted Orb",353)]]
    got=screen_scan.consensus_printed_matches(variants)
    names=[m["name"] for m in got]
    assert "Greater Jeweller's Orb" in names,names
    assert "Lesser Jeweller's Orb" not in names,names
    assert "Divine Orb" not in names,names
    assert len(got)==4,got
    pitch,right=screen_scan.printed_row_geometry(got)
    assert pitch and 50<=pitch<=58 and right==713,(pitch,right)


def test_left_panel_raven_quest_text_and_missing_row():
    # 2026-12-20: full-screen merge read quest text "Strange
    # Reflection" (right side) as Raven's Reflection; it clustered
    # at the Greater Jeweller row's y and outvoted it. Printed OCR
    # is left-panel only (x<0.25w) — outside rows never vote.
    # Lesser row dropped by every variant (image-8eee1833,
    # consensus 4/6) is a pitch gap -> band recovery target.
    import screen_scan
    def row(name,y,x=430):
        return {"name":name,"count":1,"unit_value":0.01,"total":0.01,
                "rect":(x,y,283,36),"score":1.0}
    probe=[row("Gemcutter's Prism",217),row("Glassblower's Bauble",280),
           row("Orb of Transmutation",469),row("Orb of Augmentation",532)]
    full=probe+[row("Raven's Reflection",343,x=2900)]
    got=screen_scan.consensus_printed_matches(
        [probe,screen_scan.left_panel_matches(full,3440)],3440)
    names=[m["name"] for m in got]
    assert "Raven's Reflection" not in names,names
    assert len(got)==4,got
    centers=screen_scan.missing_printed_row_centers(got)
    # Interior gap centres first (361 = the dropped Lesser row);
    # since 2026-12-24 the list also extrapolates one pitch past
    # each end (a dropped FIRST/LAST row has no gap to detect),
    # still capped at 4.
    assert abs(centers[0]-361)<8 and len(centers)<=4,centers
    # Band recovery with injected OCR reads the Lesser row.
    from PIL import Image
    img=Image.new("RGB",(3440,1440),(200,190,170))
    idx={"Lesser Jeweller's Orb":0.0002864,
         "Uncut Spirit Gem (Level 19)":0.01}
    calls=[0]
    def fake_ocr(crop):
        calls[0]+=1
        if calls[0]>1:
            return [("Uncut",640,60,160,40),("Spirit",820,60,160,40),
                    ("Gem",1000,60,120,40)]
        return [("1x",560,60,60,40),("Lesser",640,60,160,40),
                ("Jeweller's",820,60,220,40),("Orb",1060,60,90,40)]
    found=screen_scan.ocr_missing_printed_rows(
        img,got,idx,ocr_fn=fake_ocr)
    assert [m["name"] for m in found]==["Lesser Jeweller's Orb"],found


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All scan-match tests passed.")




def test_runeshape_video_81a4f854_scenery_no_stash_fallback():
    """Video 81a4f854 (2026-12-20): 3-row Runeshape panel
    (Perfect Transmutation / Perfect Augmentation / Masterwork
    Rune) — repeated Ctrl+F showed only a false "Stash: 0.12 ex"
    total, no row pills, until a later press priced all 3.
    The stash probe fires on fire/life-orb scenery (slots at
    x>760 or y>1036 on 3440x1440, measured on extracted frames);
    that must NOT trigger the stash fallback, while a real tab
    (slots inside the panel box, or inventory open) still does.
    And the 3 printed rows merge across OCR variants even when
    each variant drops a different row."""
    import overlay
    scenery = [(816, 217, 70, 68), (874, 535, 70, 68),
               (764, 537, 70, 68), (826, 681, 70, 68),
               (392, 1041, 70, 68), (229, 1056, 70, 68),
               (190, 1101, 70, 68), (383, 1101, 70, 68)]
    assert not overlay.stash_fallback_plausible(
        scenery, 3440, 1440, inventory_present=False)
    real_tab = [(60 + c * 80, 200 + r * 90, 70, 68)
                for r in range(3) for c in range(4)]
    assert overlay.stash_fallback_plausible(real_tab, 3440, 1440)
    assert overlay.stash_fallback_plausible(
        scenery, 3440, 1440, inventory_present=True)
    index = build_name_index({
        "Currency": [("Perfect Orb of Transmutation", 0.001),
                     ("Perfect Orb of Augmentation", 0.002),
                     ("Masterwork Rune", 0.005)]})
    rows = [("1x Perfect Orb of Transmutation", 430, 190, 340, 24),
            ("1x Perfect Orb of Augmentation", 430, 298, 340, 24),
            ("1x Masterwork Rune", 560, 406, 210, 24)]
    # Threshold variant drops row 3, gray drops row 1: merged = 3.
    merged = merge_ocr_matches(match_lines(rows[:2], index),
                               match_lines(rows[1:], index))
    assert [r["name"] for r in merged] == [
        "Masterwork Rune", "Perfect Orb of Augmentation",
        "Perfect Orb of Transmutation"], merged


def test_unique_collection_double_sighting_one_pill():
    """Regression 2026-12-23 (Pierre, Unique Collection tab):
    Ctrl+F fell to the reward retry; two OCR pipelines sighted
    the SAME card header ("Beira's Anguish") at unrelated
    heights and the left-panel consensus kept both — the card
    drew TWO panel-right pills, "★ 5.8 ex" and "5.8 ex" (console:
    "2 ctrl+f label specs for 2 priced matches: Beira's
    Anguish, Beira's Anguish"; runs sighted the pair ~129px and
    ~48px apart, one centre stable at the true header). A lone
    printed panel (<4 hits) has no row pitch, so same name +
    count at the same X is one item sighted twice: one pill,
    starred. Multi-row panels keep pitch separation (identical
    rewards on separate Runeshape rows pill twice, video
    4ca617)."""
    import overlay
    import screen_scan

    def beira(cy):
        return {"name": "Beira's Anguish", "count": 1,
                "unit_value": 0.01945, "total": 0.01945,
                "rect": (313.0, cy - 12.5, 152.0, 25.0),
                "score": 1.0}

    rates = {"chaos": 25.17, "exalted": 298.0}
    for cy_spurious, cy_true in ((347.5, 476.25), (524.5, 476.25)):
        # Two "pipelines" (probe winners, full-screen winners),
        # one sighting each, as in _scan_worker's final merge.
        got = screen_scan.consensus_printed_matches(
            [[beira(cy_true)], [beira(cy_spurious)]], 3440)
        assert [m["name"] for m in got] == ["Beira's Anguish"], got
        specs = overlay.label_specs(
            overlay.ctrlf_label_slots(
                overlay.merge_scan_matches(got, []), [], 3440, 1440),
            rates, highlight_best=True)
        assert len(specs) == 1, specs
        assert specs[0][2] == "★ 5.8 ex", specs
        assert specs[0][5] == "panel-right", specs

    # Pitch protection: a 4-row panel whose two same-name rows
    # sit a full pitch apart keeps both pills.
    def row(name, cy, value=0.01):
        return {"name": name, "count": 1, "unit_value": value,
                "total": value, "rect": (430.0, cy - 18.0, 283.0, 36.0),
                "score": 1.0}

    panel = [row("Saqawal's Rune of the Sky", 486, 0.04492),
             row("Saqawal's Rune of the Sky", 594, 0.04492),
             row("Cyclonic Alloy", 702, 0.0048),
             row("Exalted Orb", 810, 0.0033)]
    got = screen_scan.consensus_printed_matches([panel], 3440)
    assert [m["name"] for m in got].count(
        "Saqawal's Rune of the Sky") == 2, got
