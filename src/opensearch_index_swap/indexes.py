from collections.abc import Iterable, Mapping
from typing import Any

from opensearchpy import OpenSearch, TransportError, helpers

from opensearch_index_swap.errors import BulkLoadError, IndexNotGreenError

LOAD_SETTINGS: Mapping[str, object] = {
    "index.refresh_interval": "-1",
    "index.number_of_replicas": 0,
}
BULK_CHUNK_SIZE = 1000
HTTP_REQUEST_TIMEOUT = 408
REQUEST_TIMEOUT_MARGIN_SECONDS = 30


def create_for_loading(client: OpenSearch, index: str, mappings: Mapping[str, Any]) -> None:
    client.indices.create(
        index=index,
        body={"settings": dict(LOAD_SETTINGS), "mappings": dict(mappings)},
    )


def bulk_load(client: OpenSearch, index: str, docs: Iterable[Mapping[str, object]]) -> int:
    """@throws BulkLoadError when any document is rejected."""
    actions = ({"_index": index, "_source": doc} for doc in docs)
    loaded, errors = helpers.bulk(client, actions, chunk_size=BULK_CHUNK_SIZE, raise_on_error=False)
    if errors:
        raise BulkLoadError(index, len(errors))
    return int(loaded)


def prepare_for_search(client: OpenSearch, index: str, replicas: int, green_seconds: int) -> None:
    """Restore search settings, refresh, and wait for green.

    @throws IndexNotGreenError when replicas are not allocated within `green_seconds`.
    """
    client.indices.put_settings(
        index=index,
        body={"index.refresh_interval": None, "index.number_of_replicas": replicas},
    )
    client.indices.refresh(index=index)
    try:
        # The client reads `timeout` as its own HTTP timeout unless `request_timeout` is set.
        health = client.cluster.health(
            index=index,
            wait_for_status="green",
            timeout=f"{green_seconds}s",
            request_timeout=green_seconds + REQUEST_TIMEOUT_MARGIN_SECONDS,
        )
    except TransportError as err:
        if err.status_code == HTTP_REQUEST_TIMEOUT:
            raise IndexNotGreenError(index) from err
        raise
    if health["timed_out"]:
        raise IndexNotGreenError(index)


def count(client: OpenSearch, index: str) -> int:
    return int(client.count(index=index)["count"])


def set_write_block(client: OpenSearch, index: str, blocked: bool) -> None:
    client.indices.put_settings(index=index, body={"index.blocks.write": blocked})


def clone_unblocked(client: OpenSearch, source: str, target: str) -> None:
    """Clone a write-blocked `source`. The clone copies the source's settings, so the
    target's write block is cleared in the same request."""
    client.indices.clone(
        index=source,
        target=target,
        body={"settings": {"index.blocks.write": None}},
    )
