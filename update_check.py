"""Exalt Eye — lightweight GitHub update check (notice only).

Once per launch, on a background thread, asks GitHub for the latest
release of exalteye-poe2/exalt-eye and compares its tag with the
running VERSION. If a newer release exists, the overlay shows a
one-line notice in the settings window (and prints it to the console).
Nothing is downloaded or installed automatically, and every failure
(offline, rate-limited, malformed response) is silent — the check
must never disturb the overlay.

Version ordering: numeric components first ("v0.10" > "v0.9"), then
prerelease suffix rank: alpha < beta < rc < (no suffix = release).
Unparseable tags never count as newer.

This module also carries the bricked-build escape hatch: the
remote data manifest (remote_data.py) may name builds whose
self-updater is broken ("bricked_builds" rules — exact versions
or ranges, with an optional message). bricked_notice() turns a
matching rule into the "reinstall once" notice; the overlay
checks it at startup and skips the normal update flow entirely
for a bricked build. The rules arrive via the manifest, fetched
independently of this module's GitHub-releases path, so a build
whose updater is broken can still learn that it is.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple, Optional

VERSION = "v0.1.5-alpha"

LATEST_URL = ("https://api.github.com/repos/exalteye-poe2/"
              "exalt-eye/releases/latest")
RELEASES_URL = "https://github.com/exalteye-poe2/exalt-eye/releases"
USER_AGENT = "ExaltEye-update-check"
TIMEOUT_SECONDS = 5

# Self-update (phase 2): the release assets the frozen builds know
# how to install, per platform. The GitHub release MUST use these
# exact names; each zip holds the *contents* of dist/ExaltEye/ —
# either flat (exe at the zip root, next to icons/ and
# config.json) or wrapped in a single ExaltEye/ folder;
# updater.payload_prefix accepts both layouts.
ASSET_NAMES = {
    "windows": "exalt-eye-windows-exe.zip",
    "linux": "exalt-eye-linux-exe.zip",
}

# Test hook: when set, the update feed is a local directory (or a
# file:// URL, or a direct path to a latest.json) instead of the
# GitHub API, so the whole update flow can be exercised before a
# release exists. The directory holds a GitHub-shaped latest.json
# plus the asset zips it names.
FEED_ENV_VAR = "EXALTEYE_UPDATE_FEED"


def platform_key():
    """'windows' / 'linux' / None for the running platform."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return None


class ReleaseInfo(NamedTuple):
    """A parsed latest-release record: tag plus the platform
    asset's download reference (https URL for GitHub, absolute
    file path for a local test feed). asset_url is None when the
    release carries no asset for this platform — the notice still
    shows, but no self-update can be offered. asset_digest is the
    asset's "sha256:<hex>" digest from the GitHub API when the
    payload carried one (None for local feeds and payloads
    without one); updater verifies the download against it."""
    tag: str
    asset_name: Optional[str]
    asset_url: Optional[str]
    source: str  # "github" | "local"
    asset_digest: Optional[str] = None

    @property
    def notice(self):
        return notice_text(self.tag)

_SUFFIX_RANK = {"alpha": 0, "beta": 1, "rc": 2}
_TAG_RE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?$")


def parse_version(tag):
    """'v0.1-alpha' -> ((0, 1), 0, 'alpha'); None if unparseable."""
    if not isinstance(tag, str):
        return None
    m = _TAG_RE.match(tag.strip())
    if not m:
        return None
    nums = tuple(int(p) for p in m.group(1).split("."))
    suffix = (m.group(2) or "").lower()
    if not suffix:
        return (nums, 3, "")
    head = re.split(r"[.-]", suffix)[0]
    return (nums, _SUFFIX_RANK.get(head, 1), suffix)


def _compare_versions(a_tag, b_tag):
    """-1/0/1 ordering of two tags (is_newer's ordering: numeric
    components zero-padded, then prerelease rank, then the suffix
    text), or None when either tag is unparseable."""
    a = parse_version(a_tag)
    b = parse_version(b_tag)
    if a is None or b is None:
        return None
    an, bn = a[0], b[0]
    width = max(len(an), len(bn))
    an += (0,) * (width - len(an))
    bn += (0,) * (width - len(bn))
    if an != bn:
        return 1 if an > bn else -1
    if a[1] != b[1]:
        return 1 if a[1] > b[1] else -1
    if a[2] != b[2]:
        return 1 if a[2] > b[2] else -1
    return 0


def is_newer(latest_tag, current_tag=VERSION):
    """True only if latest_tag parses and is strictly newer."""
    return _compare_versions(latest_tag, current_tag) == 1


def notice_text(latest_tag):
    return (f"Update available: Exalt Eye {latest_tag} "
            f"(you have {VERSION}). Download: {RELEASES_URL}")


# ------------------------------------------------- bricked builds

_RANGE_TERM_RE = re.compile(r"^(<=|>=|<|>|=)?\s*(\S+)$")


def _match_range(range_text, current_tag):
    """True when current_tag satisfies every comma-separated
    term of range_text ("<0.9.5", ">=0.2.0,<0.2.3"). A bare
    version term means exact equality. Any unparseable term or
    version makes the whole range not match. Prereleases order
    by the usual rules, so "<0.9.5" also covers "v0.9.5-alpha"."""
    if not isinstance(range_text, str) or not range_text.strip():
        return False
    if parse_version(current_tag) is None:
        return False
    for term in range_text.split(","):
        m = _RANGE_TERM_RE.match(term.strip())
        if not m:
            return False
        op = m.group(1) or "="
        cmp_result = _compare_versions(current_tag, m.group(2))
        if cmp_result is None:
            return False
        if op == "<" and cmp_result != -1:
            return False
        if op == "<=" and cmp_result == 1:
            return False
        if op == ">" and cmp_result != 1:
            return False
        if op == ">=" and cmp_result == -1:
            return False
        if op == "=" and cmp_result != 0:
            return False
    return True


def match_version_rule(rule, current_tag=VERSION):
    """True when one bricked-builds rule matches the running
    version. A rule carries exactly one of "version" (exact
    match — compared parsed, so "0.1.5-alpha" matches
    "v0.1.5-alpha") or "range" (see _match_range); the manifest
    validator guarantees that shape, and "version" wins if a
    hand-made rule carries both. Anything malformed never
    matches."""
    if not isinstance(rule, dict):
        return False
    version = rule.get("version")
    if isinstance(version, str) and version.strip():
        return _compare_versions(current_tag, version.strip()) == 0
    return _match_range(rule.get("range"), current_tag)


def bricked_entry(rules, current_tag=VERSION):
    """The first bricked-builds entry matching the running
    version, or None. Never raises: junk input means nothing
    is bricked."""
    try:
        if not isinstance(rules, (list, tuple)):
            return None
        for rule in rules:
            if match_version_rule(rule, current_tag):
                return rule
    except Exception:  # noqa: BLE001 - a bad list must never brick the app
        return None
    return None


def bricked_notice(rules, current_tag=VERSION):
    """Notice text when the running build is on the bricked
    list, else None. The overlay prints it at startup, shows it
    in the settings window, and skips the normal update check
    entirely — a bricked build is told to reinstall once instead
    of being offered an update it cannot apply."""
    entry = bricked_entry(rules, current_tag)
    if entry is None:
        return None
    text = ("This build's auto-update is broken — download the "
            f"latest release once from {RELEASES_URL}; your "
            "settings are kept.")
    message = entry.get("message")
    if isinstance(message, str) and message.strip():
        text += " " + message.strip()
    return text


def fetch_latest_tag(url=LATEST_URL, timeout=TIMEOUT_SECONDS, opener=None):
    """Latest release tag from the GitHub API, or None on any error."""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT,
                          "Accept": "application/vnd.github+json"})
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = data.get("tag_name")
        return tag if isinstance(tag, str) and tag else None
    except Exception:  # noqa: BLE001 - offline/rate-limit/etc: silent
        return None


def check_for_update(current_tag=VERSION, fetcher=None):
    """Notice text if a newer release exists, else None. Never raises."""
    try:
        tag = (fetcher or fetch_latest_tag)()
    except Exception:  # noqa: BLE001 - a broken fetcher stays silent too
        return None
    if tag and is_newer(tag, current_tag):
        return notice_text(tag)
    return None


def check_async(callback, current_tag=VERSION, fetcher=None):
    """Run the check on a daemon thread; callback(notice) fires at
    most once, and only when a newer release exists."""
    def _run():
        notice = check_for_update(current_tag, fetcher)
        if notice:
            try:
                callback(notice)
            except Exception:  # noqa: BLE001 - UI gone etc: ignore
                pass

    thread = threading.Thread(target=_run, name="update-check",
                              daemon=True)
    thread.start()
    return thread


# ------------------------------------------------------- release info

def _resolve_ref(ref, base_dir):
    """Normalize an asset reference: http(s) passes through,
    file:// becomes a path, a relative name resolves against
    base_dir (local feeds), an absolute path stays as-is."""
    if not isinstance(ref, str) or not ref:
        return None
    if ref.startswith(("https://", "http://")):
        return ref
    if ref.startswith("file://"):
        path = urllib.parse.unquote(ref[len("file://"):])
        if re.match(r"^/[A-Za-z]:/", path):  # file:///C:/... form
            path = path[1:]
        return path
    if base_dir is not None and not os.path.isabs(ref):
        return str(Path(base_dir) / ref)
    return ref


def parse_release_payload(data, base_dir=None, platform=None,
                          source="github"):
    """Parse a GitHub-shaped release JSON dict into ReleaseInfo.

    Accepts the real API shape (assets: [{name,
    browser_download_url, digest}, ...] — the matched asset's
    digest is carried through when present) and a simple mapping
    shape (assets: {"windows": "file.zip", ...}) for hand-made
    local feeds. Returns None on anything unusable."""
    if not isinstance(data, dict):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag or parse_version(tag) is None:
        return None
    plat = platform if platform is not None else platform_key()
    want = ASSET_NAMES.get(plat or "")
    asset_url = None
    asset_digest = None
    assets = data.get("assets")
    if want and isinstance(assets, dict):
        asset_url = _resolve_ref(assets.get(plat), base_dir)
    elif want and isinstance(assets, list):
        for entry in assets:
            if isinstance(entry, dict) and entry.get("name") == want:
                asset_url = _resolve_ref(
                    entry.get("browser_download_url"), base_dir)
                digest = entry.get("digest")
                if isinstance(digest, str) and digest:
                    asset_digest = digest
                break
    return ReleaseInfo(tag=tag,
                       asset_name=want if asset_url else None,
                       asset_url=asset_url,
                       source=source,
                       asset_digest=asset_digest if asset_url else None)


def fetch_latest_release(url=LATEST_URL, timeout=TIMEOUT_SECONDS,
                         opener=None):
    """ReleaseInfo for the latest GitHub release, or None."""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT,
                          "Accept": "application/vnd.github+json"})
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 - offline/rate-limit/etc: silent
        return None
    return parse_release_payload(data, source="github")


def _feed_dir(feed):
    """Resolve a feed reference to (directory, latest.json path)."""
    ref = feed.strip()
    if ref.startswith("file://"):
        ref = _resolve_ref(ref, None)
    path = Path(ref)
    if path.is_file():
        return path.parent, path
    return path, path / "latest.json"


def load_local_feed(feed):
    """ReleaseInfo from a local test feed (see FEED_ENV_VAR), or
    None on any error. Asset references resolve against the feed
    directory, so the zips sit next to latest.json."""
    try:
        base_dir, json_path = _feed_dir(feed)
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - a broken test feed stays silent
        return None
    return parse_release_payload(data, base_dir=base_dir,
                                 source="local")


def resolve_release(opener=None):
    """The feed the checker consults: the local test feed when
    EXALTEYE_UPDATE_FEED is set, the GitHub API otherwise."""
    feed = os.environ.get(FEED_ENV_VAR, "").strip()
    if feed:
        return load_local_feed(feed)
    return fetch_latest_release(opener=opener)


def check_async_info(callback, current_tag=VERSION, resolver=None):
    """Like check_async, but the callback receives the ReleaseInfo
    (tag + platform asset), which is what the self-update prompt
    needs. Fires at most once, only when a newer release exists."""
    def _run():
        try:
            info = (resolver or resolve_release)()
        except Exception:  # noqa: BLE001 - a broken resolver is silent
            info = None
        if info is not None and is_newer(info.tag, current_tag):
            try:
                callback(info)
            except Exception:  # noqa: BLE001 - UI gone etc: ignore
                pass

    thread = threading.Thread(target=_run, name="update-check",
                              daemon=True)
    thread.start()
    return thread
