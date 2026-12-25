"""Exalt Eye — remote data manifest (league / poe.ninja wiring).

The volatile service data — the default league name, the poe.ninja
category lists and the poe.ninja overview URL templates — lives in
remote_data.json instead of being hardcoded, so a league rollover
or a poe.ninja endpoint change becomes a data edit on GitHub, not
an emergency release (pattern adapted from Scalpel's remote
manifest; independent implementation).

Resolution chain, once per launch (overlay.py calls load_startup()
before anything prices):

1. remote  — fetched from the project's own GitHub (raw file on
   the main branch), 3s timeout, strictly shape-validated; a good
   copy is cached to cache/remote_data.json. The self-updater
   preserves cache/ across updates, so the cached copy survives.
2. cached  — the disk cache from a previous successful fetch.
3. bundled — the remote_data.json shipped with the app (in the
   source tree / next to the exe in frozen builds). If even that
   is missing or corrupt, an in-code emergency copy with the same
   values is used and still reported as "bundled".

Every step is best-effort: nothing here raises, hangs (the fetch
is capped at FETCH_TIMEOUT_SECONDS) or blocks startup, and
load_startup() prints exactly one line:
    [data] manifest source: remote|cached|bundled

Validation is strict on purpose: the manifest is fetched over the
network, so anything that is not exactly the expected shape —
wrong schema_version, missing/ mistyped keys, empty category
lists, URL templates without the {league}/{type} placeholders or
pointing anywhere other than https://poe.ninja — is rejected and
the chain falls through to the next source.

Deliberately NOT in the manifest: the GitHub update-check URLs
(update_check.py) — the updater cannot fetch its own coordinates
from the service it is trying to reach — and this module's
REMOTE_URL itself, for the same reason.

One OPTIONAL section rides along: "bricked_builds", the updater
escape hatch. It is a list of rules — {"version": "v0.1.5-alpha"}
for an exact build, {"range": "<0.9.5"} /
{"range": ">=0.2.0,<0.2.3"} for a span, each with an optional
"message" — naming builds whose self-updater is broken. Because
the manifest is fetched here, independently of the updater
itself, a bricked build still learns that it must be reinstalled
once by hand (update_check.bricked_notice is the consumer). The
section is normalized leniently — malformed entries are dropped
one by one and a non-list section is dropped whole — so a bad
bricked section can never reject the pricing data, and any
failure anywhere means "nothing is bricked". The bundled file
carries no such section. Semantic checks (is the version string
parseable?) live in update_check's matcher, not here: this
module validates shape only.
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

REMOTE_URL = ("https://raw.githubusercontent.com/exalteye-poe2/"
              "exalt-eye/main/remote_data.json")
FETCH_TIMEOUT_SECONDS = 3.0
SCHEMA_VERSION = 1
USER_AGENT = "ExaltEye-remote-data"

# Frozen (PyInstaller) builds: data files (remote_data.json) live
# next to the executable; source runs use this file's directory.
# Same convention as overlay.py / stash_scan.py.
APP_DIR = (Path(sys.executable).parent if getattr(sys, "frozen", False)
           else Path(__file__).parent)
BUNDLED_PATH = APP_DIR / "remote_data.json"
# cache/ is on updater.PRESERVE_NAMES: it survives self-updates.
CACHE_PATH = APP_DIR / "cache" / "remote_data.json"

# Last-resort copy of the bundled values, used only if the bundled
# file itself is missing/corrupt. Keep in sync with
# remote_data.json.
_EMERGENCY = {
    "schema_version": 1,
    "default_league": "Conquerors of Wraeclast",
    "exchange_categories": [
        "Currency", "Fragments", "Runes", "Essences", "Expedition",
        "Ritual", "UncutGems", "SoulCores", "Idols", "Breach",
        "Delirium", "Abyss", "Verisium", "Forgemarks",
    ],
    "unique_categories": [
        "UniqueWeapons", "UniqueArmours", "UniqueAccessories",
        "UniqueFlasks", "UniqueJewels", "UniqueCharms",
        "UniqueSanctumRelics", "UniqueTablets", "PrecursorTablets",
    ],
    "ninja_stash_overview_url":
        "https://poe.ninja/poe2/api/economy/stash/current/item/"
        "overview?league={league}&type={type}",
    "ninja_exchange_overview_url":
        "https://poe.ninja/poe2/api/economy/exchange/current/"
        "overview?league={league}&type={type}",
}

_active: dict | None = None


def validate(data) -> dict | None:
    """Strict shape check. Returns a normalized copy (known keys
    only) or None for anything that is not exactly the expected
    shape. Extra keys are ignored so schema 1 can grow additively;
    a schema_version other than SCHEMA_VERSION is rejected whole —
    an old build must never half-parse a newer manifest. The one
    lenient part is the optional bricked_builds section (see
    _bricked_builds): it is cleaned entry by entry and can never
    reject the manifest."""
    if not isinstance(data, dict):
        return None
    if data.get("schema_version") != SCHEMA_VERSION:
        return None
    league = data.get("default_league")
    if not isinstance(league, str) or not league.strip():
        return None

    def str_list(key):
        value = data.get(key)
        if not isinstance(value, list) or not value:
            return None
        if not all(isinstance(v, str) and v for v in value):
            return None
        return list(value)

    exchange = str_list("exchange_categories")
    unique = str_list("unique_categories")
    if exchange is None or unique is None:
        return None
    out = {"schema_version": SCHEMA_VERSION,
           "default_league": league,
           "exchange_categories": exchange,
           "unique_categories": unique}
    for key in ("ninja_stash_overview_url",
                "ninja_exchange_overview_url"):
        template = data.get(key)
        if not isinstance(template, str):
            return None
        if "{league}" not in template or "{type}" not in template:
            return None
        parsed = urllib.parse.urlparse(template)
        if parsed.scheme != "https" or parsed.netloc != "poe.ninja":
            return None
        out[key] = template
    builds = _bricked_builds(data.get("bricked_builds"))
    if builds is not None:
        out["bricked_builds"] = builds
    return out


def _bricked_builds(value) -> list | None:
    """Normalize the OPTIONAL bricked_builds section. Returns the
    cleaned rule list, or None when the section is absent or not
    a list (the key is then omitted — old manifests stay valid).
    Entries are dropped individually when malformed: not a dict,
    not exactly one of "version"/"range" as a non-empty string,
    so one typo can never disable the other rules — or the rest
    of the manifest."""
    if not isinstance(value, list):
        return None
    out = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        version = entry.get("version")
        span = entry.get("range")
        has_version = isinstance(version, str) and bool(version.strip())
        has_range = isinstance(span, str) and bool(span.strip())
        if has_version == has_range:  # exactly one of the two
            continue
        rule = ({"version": version.strip()} if has_version
                else {"range": span.strip()})
        message = entry.get("message")
        if isinstance(message, str) and message.strip():
            rule["message"] = message.strip()
        out.append(rule)
    return out


def _read_validated(path: Path) -> dict | None:
    try:
        return validate(json.loads(path.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001 - missing/corrupt = fall through
        return None


def bundled_data() -> dict | None:
    """The validated manifest shipped with the app, or None."""
    return _read_validated(BUNDLED_PATH)


def cached_data() -> dict | None:
    """The validated disk-cached remote manifest, or None."""
    return _read_validated(CACHE_PATH)


def fetch_remote(url: str = REMOTE_URL,
                 timeout: float = FETCH_TIMEOUT_SECONDS,
                 opener=None) -> dict | None:
    """Fetch + validate the remote manifest. None on ANY failure
    (offline, 404 — the file is not on GitHub yet — malformed,
    wrong shape). Never raises."""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT,
                          "Accept": "application/json"})
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - any failure = fall through
        return None
    return validate(data)


def _write_cache(data: dict) -> None:
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(data, indent=2),
                              encoding="utf-8")
    except Exception:  # noqa: BLE001 - cache is an optimization
        pass


def load_startup(fetch: bool = True, opener=None) -> tuple[dict, str]:
    """Resolve the manifest for this launch (see module docstring
    for the chain), remember it as current(), and print the one
    [data] line. Returns (data, source) where source is
    "remote" | "cached" | "bundled". Never raises."""
    global _active
    data, source = None, "bundled"
    if fetch:
        data = fetch_remote(opener=opener)
        if data is not None:
            source = "remote"
            _write_cache(data)
    if data is None:
        data = cached_data()
        if data is not None:
            source = "cached"
    if data is None:
        data = bundled_data()
    if data is None:
        data = validate(_EMERGENCY)
    _active = data
    print(f"[data] manifest source: {source}")
    return data, source


def current() -> dict:
    """The active manifest: load_startup()'s resolution once it
    has run; before that (module imports, tests) the bundled file,
    or the emergency copy if even that is unreadable. Never raises
    and never touches the network or the disk cache, so importing
    consumers stay deterministic."""
    global _active
    if _active is None:
        _active = bundled_data() or validate(_EMERGENCY)
    return _active
