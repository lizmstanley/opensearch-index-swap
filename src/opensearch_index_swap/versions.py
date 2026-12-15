import re
from collections.abc import Iterable
from datetime import datetime

from opensearch_index_swap.errors import InvalidIndexNameError

VERSION_FORMAT = "%Y%m%d%H%M%S"
_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,200}$")


def validate_name(name: str) -> str:
    if not _NAME_PATTERN.fullmatch(name):
        raise InvalidIndexNameError(name)
    return name


def version_name(alias: str, at: datetime) -> str:
    return f"{alias}_{at.strftime(VERSION_FORMAT)}"


def versions_of(alias: str, index_names: Iterable[str]) -> list[str]:
    """@returns the versioned indexes of `alias`, oldest first."""
    pattern = re.compile(rf"^{re.escape(alias)}_\d{{14}}$")
    return sorted(name for name in index_names if pattern.fullmatch(name))


def previous_version(versions: list[str], current: str) -> str | None:
    older = [version for version in versions if version < current]
    return older[-1] if older else None


def stale_versions(versions: list[str], current: str | None, keep: int) -> list[str]:
    """@returns versions outside the newest `keep`, never including `current`."""
    kept = set(versions[-keep:]) if keep > 0 else set()
    return [version for version in versions if version not in kept and version != current]
