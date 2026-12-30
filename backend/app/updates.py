"""Tells the user when a newer Scribe is on GitHub. Only asks for the latest
version number and sends nothing about the user or their meetings."""

import logging
import os
import re

import httpx
from pydantic import BaseModel

_log = logging.getLogger(__name__)

REPO = "Suniljit/Scribe"
# Set by the packaged app. Missing when running from the repo, which is updated
# with git instead.
VERSION = os.environ.get("SCRIBE_VERSION") or None


class Update(BaseModel):
    version: str
    url: str


def find_update() -> Update | None:
    if VERSION is None:
        return None
    try:
        response = httpx.get(
            f"https://api.github.com/repos/{REPO}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "Scribe"},
            timeout=10,
        )
        if response.status_code == 404:
            return None  # Nothing released yet.
        response.raise_for_status()
        release = response.json()
        latest = release["tag_name"].removeprefix("v")
        if _numbers(latest) <= _numbers(VERSION):
            return None
        # The page says how to install it, so don't start the download directly.
        return Update(version=latest, url=release["html_url"])
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        # Such as being offline. The next check may work.
        _log.warning("Couldn't check for a new version: %s", exc)
        return None


def _numbers(version: str) -> tuple[int, ...]:
    """Ignores what follows the numbers: `make package` builds are named after the
    release they came after, such as 0.2.0-3-g1a2b3c4."""
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", version)
    if match is None:
        raise ValueError(f"not a version number: {version!r}")
    return tuple(int(n) for n in match.groups())
