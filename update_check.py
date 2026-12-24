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

VERSION = "v0.1.4-alpha"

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
    shows, but no self-update can be offered."""
    tag: str
    asset_name: Optional[str]
    asset_url: Optional[str]
    source: str  # "github" | "local"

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


def is_newer(latest_tag, current_tag=VERSION):
    """True only if latest_tag parses and is strictly newer."""
    latest = parse_version(latest_tag)
    current = parse_version(current_tag)
    if latest is None or current is None:
        return False
    ln, cn = latest[0], current[0]
    width = max(len(ln), len(cn))
    ln += (0,) * (width - len(ln))
    cn += (0,) * (width - len(cn))
    if ln != cn:
        return ln > cn
    if latest[1] != current[1]:
        return latest[1] > current[1]
    return latest[2] > current[2]


def notice_text(latest_tag):
    return (f"Update available: Exalt Eye {latest_tag} "
            f"(you have {VERSION}). Download: {RELEASES_URL}")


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
    browser_download_url}, ...]) and a simple mapping shape
    (assets: {"windows": "file.zip", ...}) for hand-made local
    feeds. Returns None on anything unusable."""
    if not isinstance(data, dict):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag or parse_version(tag) is None:
        return None
    plat = platform if platform is not None else platform_key()
    want = ASSET_NAMES.get(plat or "")
    asset_url = None
    assets = data.get("assets")
    if want and isinstance(assets, dict):
        asset_url = _resolve_ref(assets.get(plat), base_dir)
    elif want and isinstance(assets, list):
        for entry in assets:
            if isinstance(entry, dict) and entry.get("name") == want:
                asset_url = _resolve_ref(
                    entry.get("browser_download_url"), base_dir)
                break
    return ReleaseInfo(tag=tag,
                       asset_name=want if asset_url else None,
                       asset_url=asset_url,
                       source=source)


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
