"""Check GitHub Releases for a newer version (same behaviour as v1.0.x)."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import config


def version_key(version: str) -> tuple[int, ...]:
    clean = version.strip().lstrip("vV")
    parts = []
    for part in re.split(r"[.\-+_]", clean):
        match = re.match(r"(\d+)", part)
        if match is None:
            break
        parts.append(int(match.group(1)))
    return tuple(parts)


def is_newer(candidate: str, current: str) -> bool:
    a, b = version_key(candidate), version_key(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


@dataclass
class UpdateResult:
    latest: str = ""
    name: str = ""
    error: str = ""

    @property
    def available(self) -> bool:
        return bool(self.latest) and is_newer(self.latest, config.APP_VERSION)


def check() -> UpdateResult:
    try:
        request = urllib.request.Request(
            config.UPDATE_API_URL,
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"SuperFlow/{config.APP_VERSION}"},
        )
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        tag = str(payload.get("tag_name") or "").strip()
        if not tag:
            return UpdateResult(error="GitHub did not return a release tag.")
        return UpdateResult(latest=tag.lstrip("vV"), name=str(payload.get("name") or "").strip())
    except urllib.error.HTTPError as exc:
        return UpdateResult(error=f"GitHub returned HTTP {exc.code}.")
    except urllib.error.URLError:
        return UpdateResult(error="Could not reach GitHub. Check your connection.")
    except Exception as exc:
        return UpdateResult(error=str(exc) or "Unknown error.")
