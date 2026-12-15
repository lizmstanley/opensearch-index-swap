import logging
from collections.abc import Iterable, Mapping
from typing import Any

from opensearchpy import OpenSearch

from opensearch_index_swap.errors import CountMismatchError
from opensearch_index_swap.indexes import (
    bulk_load,
    clone_unblocked,
    count,
    create_for_loading,
    prepare_for_search,
    set_write_block,
)
from opensearch_index_swap.versions import validate_name

logger = logging.getLogger(__name__)


def load_and_clone_swap(
    client: OpenSearch,
    live: str,
    mappings: Mapping[str, Any],
    docs: Iterable[Mapping[str, object]],
    *,
    replicas: int,
    green_seconds: int = 300,
) -> None:
    """Load `docs` into `<live>_tmp`, then clone it into place with `swap_by_clone`.

    Kept for comparison with the alias swap: the live name does not exist for the
    moment between deleting it and the clone finishing.
    """
    tmp = f"{validate_name(live)}_tmp"
    if client.indices.exists(index=tmp):
        client.indices.delete(index=tmp)
    create_for_loading(client, tmp, mappings)
    loaded = bulk_load(client, tmp, docs)
    logger.info("Loaded %d documents into %s", loaded, tmp)
    prepare_for_search(client, tmp, replicas, green_seconds)
    swap_by_clone(client, live)


def swap_by_clone(client: OpenSearch, live: str) -> None:
    """Replace `live` with `<live>_tmp`, keeping `<live>_bak` until the clone checks out.

    @throws CountMismatchError when a clone's count differs from its source. The temp
        and backup indexes are kept for recovery.
    """
    tmp, backup = f"{live}_tmp", f"{live}_bak"
    if client.indices.exists(index=live):
        set_write_block(client, live, True)
        clone_and_check(client, live, backup)
        client.indices.delete(index=live)

    set_write_block(client, tmp, True)
    clone_and_check(client, tmp, live)
    client.indices.delete(index=tmp)
    if client.indices.exists(index=backup):
        client.indices.delete(index=backup)
    logger.info("Cloned %s into %s", tmp, live)


def clone_and_check(client: OpenSearch, source: str, target: str) -> None:
    clone_unblocked(client, source, target)
    source_count = count(client, source)
    target_count = count(client, target)
    if source_count != target_count:
        raise CountMismatchError(source, target, source_count, target_count)
