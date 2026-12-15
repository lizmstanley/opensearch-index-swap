from datetime import UTC, datetime

import pytest

from opensearch_index_swap.errors import InvalidIndexNameError
from opensearch_index_swap.versions import (
    previous_version,
    stale_versions,
    validate_name,
    version_name,
    versions_of,
)

V1 = "species_20261201000000"
V2 = "species_20261207000000"
V3 = "species_20261214000000"


def test_version_name_sorts_by_load_time() -> None:
    earlier = version_name("species", datetime(2026, 12, 1, 9, 5, 7, tzinfo=UTC))
    later = version_name("species", datetime(2026, 12, 14, 0, 0, 0, tzinfo=UTC))
    assert earlier == "species_20261201090507"
    assert earlier < later


def test_versions_of_skips_other_indexes_and_sorts_oldest_first() -> None:
    names = [V3, "species_tmp", "species_bak", V1, "species_all_20261201000000", V2]
    assert versions_of("species", names) == [V1, V2, V3]


@pytest.mark.parametrize(
    ("current", "expected"),
    [(V3, V2), (V2, V1), (V1, None)],
    ids=["newest", "middle", "oldest"],
)
def test_previous_version(current: str, expected: str | None) -> None:
    assert previous_version([V1, V2, V3], current) == expected


def test_stale_versions_keeps_newest() -> None:
    assert stale_versions([V1, V2, V3], V3, keep=2) == [V1]


def test_stale_versions_never_includes_current_after_rollback() -> None:
    assert stale_versions([V1, V2, V3], V1, keep=1) == [V2]


@pytest.mark.parametrize("name", ["", "Species", "_species", "species*", "species,other", "a/b"])
def test_validate_name_rejects(name: str) -> None:
    with pytest.raises(InvalidIndexNameError):
        validate_name(name)
