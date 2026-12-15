from opensearchpy import OpenSearch

from opensearch_index_swap.clone_swap import load_and_clone_swap
from opensearch_index_swap.indexes import count
from opensearch_index_swap.species import SPECIES_MAPPINGS
from tests.integration.conftest import species_docs


def test_clone_swap_replaces_live_and_removes_temp_indexes(client: OpenSearch, alias: str) -> None:
    load_and_clone_swap(client, alias, SPECIES_MAPPINGS, species_docs(40), replicas=0)
    load_and_clone_swap(client, alias, SPECIES_MAPPINGS, species_docs(42), replicas=0)
    assert count(client, alias) == 42
    assert not client.indices.exists(index=f"{alias}_tmp")
    assert not client.indices.exists(index=f"{alias}_bak")


def test_clone_swap_leaves_live_writable(client: OpenSearch, alias: str) -> None:
    load_and_clone_swap(client, alias, SPECIES_MAPPINGS, species_docs(3), replicas=0)
    client.index(index=alias, body=species_docs(1)[0], refresh=True)
    assert count(client, alias) == 4
