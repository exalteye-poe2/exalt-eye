# Changelog

## Unreleased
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
