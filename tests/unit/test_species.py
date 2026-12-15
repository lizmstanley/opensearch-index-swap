from pathlib import Path

import pytest

from opensearch_index_swap.species import read_species


def test_read_species_cleans_values(tmp_path: Path) -> None:
    csv_file = tmp_path / "species.csv"
    csv_file.write_text(
        "code,common_name,scientific_name,family,sort_order\n"
        "canjay,  Canada   Jay ,Perisoreus canadensis,,26\n"
        "merlin,Merlin,Falco columbarius,Falconidae,\n",
        encoding="utf-8",
    )
    assert list(read_species(csv_file)) == [
        {
            "code": "canjay",
            "common_name": "Canada Jay",
            "scientific_name": "Perisoreus canadensis",
            "family": None,
            "sort_order": 26,
        },
        {
            "code": "merlin",
            "common_name": "Merlin",
            "scientific_name": "Falco columbarius",
            "family": "Falconidae",
            "sort_order": None,
        },
    ]


def test_read_species_missing_file_fails(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        list(read_species(tmp_path / "missing.csv"))
