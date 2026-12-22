# Changelog

## Unreleased
- No-terminal install: run.bat (Windows) and run.sh (Linux) now install the Python dependencies by themselves on first launch — install is just: Python with "Add python.exe to PATH" ticked, unzip, double-click run.bat (Linux: system packages, then ./run.sh). If Python is missing from PATH, run.bat now explains it in plain words and waits instead of flashing closed; if the install fails, both launchers stop with a simple message instead of a traceback
- Essence boss panel: price pills are now clamped fully INSIDE the panel window (they straddled its right edge); the anchor past the row icon is unchanged and only pills that would cross the panel's right edge shift left
- Ritual Favours: the last two margin-blocked uniques (The Searing Touch, Sandstorm Visage) are now priced when two independent passes on the same screenshot (stash + reward, or two reward geometries) near-miss the same unique at the same spot — no score/margin rule can separate Sandstorm Visage (0.567/0.083) from a recorded false positive (0.559/0.132), so single-pass bars are unchanged and the false positive stays rejected
- Faster Ctrl+F on Favours + inventory scenes: unique-pass trial candidates capped in stash mode too, scenery (non-navy) union rects pruned in all modes, duplicate-pitch geometry skipped or reduced to a corroboration pass when the first geometry already read the window
- Ritual Favours uniques that scored high but lost on margin to a lookalike unique (Bristleboar, Visage of Ayah, Death's Hand, Screamcatcher, Belmund's Bane, Adonia's Ego, Nightfall) are now priced: multi-cell unique acceptance is score-tiered, with every recorded false positive (rare-base lookalikes, shield-half flask) still rejected
- Reward retry no longer wipes inventory labels: when the reward pass replaces a bogus stash result, the first pass's inventory pills and Inventory total pill are merged into the final draw
- Faster Ctrl+F on reward windows misread as stash: reward geometry budget raised (1.4s -> 4.0s, all geometries get tried on sparse Favours) and the stash pass caps its refine/gem searches when scenery slots blow up the slot count
- Sparse Ritual Favours fixed: a "stash" result that priced only inside the inset reward-window zone (even a single large unique, with the inventory masking every count check) now retries the reward pass instead of drawing a fake Stash total in the world
- Essence monster panel: price pills now sit past the essence icon at the end of each row instead of covering it
- Centered Essence monster panel fixed on ultrawide: Ctrl+F now prices the boss panel's printed essences (printed-zone gates widened from 0.25w to 0.45w, new centered OCR crop variants), and book + boss panels open together keep separate pill columns (no pills inside the boss panel)
- Second-monitor + 1920x1080 support: capture/labels follow the game monitor, 1080p stack counts, scaled pills, Ritual/Essence/Runeshape placement, header/lock icons unpriced, faster reward scan, pills clamped on-screen (Windows + Linux parity)
- Windows/Linux parity: one smart Ctrl+F everywhere (stash / reward / printed / inventory), Alt+F removed entirely
- Hotkeys detailed everywhere: Ctrl+E, F4, F6-F11, F3

## v0.1-alpha — 2026-12-19
First public alpha.
- Ctrl+F smart scan: whole stash tab + inventory priced in ~1s, label per item, total pills
- Ctrl+F: reward windows (Ritual etc.) priced, best pick starred ★ (~3s)
- Ctrl+E: single-item price check (poe.ninja + official trade API for rares)
- F4 currency exchange helper, F6–F10 category panels, F11 loot-per-map tracker
- F3: every keybind rebindable
- GGG-policy safe: one screenshot per manual key press, no continuous recording
