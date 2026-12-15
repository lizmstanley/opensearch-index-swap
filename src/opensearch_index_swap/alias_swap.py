import logging
from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any

from opensearchpy import OpenSearch

from opensearch_index_swap.errors import (
    CountDropError,
    NoPreviousVersionError,
    NotAConcreteIndexError,
)
from opensearch_index_swap.indexes import (
    bulk_load,
    clone_unblocked,
    count,
    create_for_loading,
    prepare_for_search,
    set_write_block,
)
from opensearch_index_swap.versions import (
    previous_version,
    stale_versions,
    validate_name,
    version_name,
    versions_of,
)

logger = logging.getLogger(__name__)


def load_and_swap(
    client: OpenSearch,
    alias: str,
    mappings: Mapping[str, Any],
    docs: Iterable[Mapping[str, object]],
    *,
    at: datetime,
    replicas: int,
    max_drop: float,
    green_seconds: int = 300,
) -> str:
    """Load `docs` into a new versioned index, check it, and point `alias` at it.

    The alias moves only after every check passes. On failure the new index is left
    in place for inspection and live search is unchanged.

    @returns the new index name.
    @throws BulkLoadError, IndexNotGreenError, or CountDropError when a check fails.
    """
    new_index = version_name(validate_name(alias), at)
    create_for_loading(client, new_index, mappings)
    loaded = bulk_load(client, new_index, docs)
    logger.info("Loaded %d documents into %s", loaded, new_index)
    prepare_for_search(client, new_index, replicas, green_seconds)
    current = alias_targets(client, alias)
    if current:
        check_count_drop(client, alias, new_index, max_drop)
    point_alias(client, alias, new_index, current)
    logger.info("Alias %s now points at %s", alias, new_index)
    return new_index


def alias_targets(client: OpenSearch, alias: str) -> list[str]:
    if not client.indices.exists_alias(name=alias):
        return []
    return sorted(client.indices.get_alias(name=alias))


def check_count_drop(client: OpenSearch, alias: str, new_index: str, max_drop: float) -> None:
    new_count = count(client, new_index)
    live_count = count(client, alias)
    if new_count < live_count * (1 - max_drop):
        raise CountDropError(new_index, new_count, live_count)


def point_alias(client: OpenSearch, alias: str, index: str, current: list[str]) -> None:
    """Move `alias` from `current` to `index` in one atomic request."""
    actions: list[dict[str, object]] = [
        {"remove": {"index": old, "alias": alias}} for old in current
    ]
    actions.append({"add": {"index": index, "alias": alias}})
    client.indices.update_aliases(body={"actions": actions})


def list_versions(client: OpenSearch, alias: str) -> list[str]:
    return versions_of(alias, client.indices.get(index=f"{alias}_*"))


def rollback(client: OpenSearch, alias: str) -> str:
    """Point `alias` at the version before the one it serves now.

    @returns the index the alias now points at.
    @throws NoPreviousVersionError when no older version exists.
    """
    current = alias_targets(client, validate_name(alias))
    if len(current) != 1:
        raise NoPreviousVersionError(alias)
    previous = previous_version(list_versions(client, alias), current[0])
    if previous is None:
        raise NoPreviousVersionError(alias)
    point_alias(client, alias, previous, current)
    logger.info("Alias %s rolled back from %s to %s", alias, current[0], previous)
    return previous


def remove_stale_versions(client: OpenSearch, alias: str, keep: int) -> list[str]:
    """Delete versions outside the newest `keep`. The version the alias serves is
    never deleted.

    @returns the deleted index names.
    """
    current = alias_targets(client, validate_name(alias))
    serving = current[0] if len(current) == 1 else None
    stale = stale_versions(list_versions(client, alias), serving, keep)
    stale = [index for index in stale if index not in current]
    for index in stale:
        client.indices.delete(index=index)
        logger.info("Deleted %s", index)
    return stale


def move_behind_alias(client: OpenSearch, name: str, *, at: datetime) -> str:
    """Replace the concrete index `name` with an alias of the same name, with no gap.

    Clones `name` to a versioned index, then adds the alias and deletes `name` in one
    atomic `_aliases` request.

    @returns the versioned index the new alias points at.
    @throws NotAConcreteIndexError when `name` is not an existing index.
    """
    validate_name(name)
    if client.indices.exists_alias(name=name) or not client.indices.exists(index=name):
        raise NotAConcreteIndexError(name)
    versioned = version_name(name, at)
    client.indices.refresh(index=name)
    set_write_block(client, name, True)
    clone_unblocked(client, name, versioned)
    client.indices.update_aliases(
        body={
            "actions": [
                {"add": {"index": versioned, "alias": name}},
                {"remove_index": {"index": name}},
            ]
        }
    )
    logger.info("%s is now an alias for %s", name, versioned)
    return versioned
