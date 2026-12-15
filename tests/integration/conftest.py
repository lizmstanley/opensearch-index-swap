import os
import uuid
from collections.abc import Iterator

import pytest
from opensearchpy import OpenSearch

from opensearch_index_swap.species import SpeciesDoc


@pytest.fixture(scope="session")
def client() -> OpenSearch:
    url = os.environ.get("OPENSEARCH_URL")
    if not url:
        pytest.skip("OPENSEARCH_URL is not set; start docker compose and set it")
    return OpenSearch(hosts=[url], timeout=60)


@pytest.fixture
def alias(client: OpenSearch) -> Iterator[str]:
    name = f"test-{uuid.uuid4().hex[:12]}"
    yield name
    client.indices.delete(index=f"{name}*", expand_wildcards="all")


def species_docs(count: int) -> list[SpeciesDoc]:
    return [
        {
            "code": f"sp{number:04d}",
            "common_name": f"Species {number}",
            "scientific_name": f"Genus species{number}",
            "family": "Testidae",
            "sort_order": number,
        }
        for number in range(count)
    ]
