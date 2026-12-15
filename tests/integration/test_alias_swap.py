import threading
from datetime import UTC, datetime, timedelta

import pytest
from opensearchpy import OpenSearch

from opensearch_index_swap.alias_swap import (
    alias_targets,
    load_and_swap,
    move_behind_alias,
    remove_stale_versions,
    rollback,
)
from opensearch_index_swap.errors import (
    BulkLoadError,
    CountDropError,
    IndexNotGreenError,
    NoPreviousVersionError,
    NotAConcreteIndexError,
)
from opensearch_index_swap.indexes import count
from opensearch_index_swap.probe import probe
from opensearch_index_swap.species import SPECIES_MAPPINGS, SpeciesDoc
from tests.integration.conftest import species_docs

START = datetime(2026, 12, 1, tzinfo=UTC)


def load(client: OpenSearch, alias: str, docs: list[SpeciesDoc], day: int) -> str:
    return load_and_swap(
        client,
        alias,
        SPECIES_MAPPINGS,
        docs,
        at=START + timedelta(days=day),
        replicas=0,
        max_drop=0.10,
    )


def test_first_load_puts_alias_on_new_version(client: OpenSearch, alias: str) -> None:
    index = load(client, alias, species_docs(40), day=0)
    assert index == f"{alias}_20261201000000"
    assert alias_targets(client, alias) == [index]
    assert count(client, alias) == 40


def test_second_load_moves_alias_and_keeps_previous(client: OpenSearch, alias: str) -> None:
    first = load(client, alias, species_docs(40), day=0)
    second = load(client, alias, species_docs(42), day=1)
    assert alias_targets(client, alias) == [second]
    assert count(client, alias) == 42
    assert client.indices.exists(index=first)


def test_new_index_is_ready_for_search(client: OpenSearch, alias: str) -> None:
    index = load(client, alias, species_docs(5), day=0)
    settings = client.indices.get_settings(index=index, include_defaults=True)[index]
    assert "refresh_interval" not in settings["settings"]["index"]
    assert settings["settings"]["index"]["number_of_replicas"] == "0"


def test_count_drop_leaves_alias_on_live(client: OpenSearch, alias: str) -> None:
    first = load(client, alias, species_docs(40), day=0)
    with pytest.raises(CountDropError) as caught:
        load(client, alias, species_docs(35), day=1)
    assert (caught.value.new_count, caught.value.live_count) == (35, 40)
    assert alias_targets(client, alias) == [first]


def test_drop_within_limit_swaps(client: OpenSearch, alias: str) -> None:
    load(client, alias, species_docs(40), day=0)
    second = load(client, alias, species_docs(36), day=1)
    assert alias_targets(client, alias) == [second]


def test_rejected_document_leaves_alias_on_live(client: OpenSearch, alias: str) -> None:
    first = load(client, alias, species_docs(40), day=0)
    docs: list[dict[str, object]] = [dict(doc) for doc in species_docs(40)]
    docs[7]["sort_order"] = "not a number"
    with pytest.raises(BulkLoadError) as caught:
        load_and_swap(
            client,
            alias,
            SPECIES_MAPPINGS,
            docs,
            at=START + timedelta(days=1),
            replicas=0,
            max_drop=0.10,
        )
    assert caught.value.failed_count == 1
    assert alias_targets(client, alias) == [first]


def test_unallocated_replicas_leave_alias_on_live(client: OpenSearch, alias: str) -> None:
    first = load(client, alias, species_docs(40), day=0)
    with pytest.raises(IndexNotGreenError):
        load_and_swap(
            client,
            alias,
            SPECIES_MAPPINGS,
            species_docs(40),
            at=START + timedelta(days=1),
            replicas=1,
            max_drop=0.10,
            green_seconds=1,
        )
    assert alias_targets(client, alias) == [first]


def test_rollback_points_alias_at_previous(client: OpenSearch, alias: str) -> None:
    first = load(client, alias, species_docs(40), day=0)
    load(client, alias, species_docs(42), day=1)
    assert rollback(client, alias) == first
    assert alias_targets(client, alias) == [first]
    assert count(client, alias) == 40


def test_rollback_without_previous_fails(client: OpenSearch, alias: str) -> None:
    load(client, alias, species_docs(40), day=0)
    with pytest.raises(NoPreviousVersionError):
        rollback(client, alias)


def test_remove_stale_versions_keeps_newest(client: OpenSearch, alias: str) -> None:
    versions = [load(client, alias, species_docs(40), day=day) for day in range(4)]
    assert remove_stale_versions(client, alias, keep=2) == versions[:2]
    assert [client.indices.exists(index=v) for v in versions] == [False, False, True, True]


def test_remove_stale_versions_keeps_rolled_back_version(client: OpenSearch, alias: str) -> None:
    versions = [load(client, alias, species_docs(40), day=day) for day in range(3)]
    rollback(client, alias)
    rollback(client, alias)
    assert remove_stale_versions(client, alias, keep=1) == [versions[1]]
    assert alias_targets(client, alias) == [versions[0]]


def test_move_behind_alias_keeps_name_and_documents(client: OpenSearch, alias: str) -> None:
    client.indices.create(index=alias, body={"mappings": dict(SPECIES_MAPPINGS)})
    for doc in species_docs(12):
        client.index(index=alias, body=doc)
    client.indices.refresh(index=alias)

    versioned = move_behind_alias(client, alias, at=START)

    assert alias_targets(client, alias) == [versioned]
    assert count(client, alias) == 12
    client.index(index=versioned, body=species_docs(1)[0], refresh=True)
    assert count(client, alias) == 13


def test_move_behind_alias_rejects_an_alias(client: OpenSearch, alias: str) -> None:
    load(client, alias, species_docs(5), day=0)
    with pytest.raises(NotAConcreteIndexError):
        move_behind_alias(client, alias, at=START + timedelta(days=1))


def test_search_never_fails_during_swaps(client: OpenSearch, alias: str) -> None:
    load(client, alias, species_docs(200), day=0)
    results = []
    searcher = threading.Thread(
        target=lambda: results.append(probe(client, alias, seconds=4, interval=0.001))
    )
    searcher.start()
    for day in range(1, 6):
        load(client, alias, species_docs(200), day=day)
    searcher.join()
    assert results[0].failed == 0
    assert results[0].succeeded > 0
