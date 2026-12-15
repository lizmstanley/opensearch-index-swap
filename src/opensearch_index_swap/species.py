import csv
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, TypedDict

SPECIES_MAPPINGS: Mapping[str, Any] = {
    "dynamic": "strict",
    "properties": {
        "code": {"type": "keyword"},
        "common_name": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
        "scientific_name": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
        "family": {"type": "keyword"},
        "sort_order": {"type": "integer"},
    },
}


class SpeciesDoc(TypedDict):
    code: str | None
    common_name: str | None
    scientific_name: str | None
    family: str | None
    sort_order: int | None


def read_species(path: Path) -> Iterator[SpeciesDoc]:
    """Stream species documents from a CSV file.

    A missing file raises `FileNotFoundError`, so a load never goes ahead without it.
    """
    with path.open(encoding="utf-8", newline="") as csv_file:
        for row in csv.DictReader(csv_file):
            sort_order = clean(row.get("sort_order"))
            yield {
                "code": clean(row.get("code")),
                "common_name": clean(row.get("common_name")),
                "scientific_name": clean(row.get("scientific_name")),
                "family": clean(row.get("family")),
                "sort_order": int(sort_order) if sort_order else None,
            }


def clean(value: str | None) -> str | None:
    """Collapse runs of whitespace; blank becomes None."""
    if value is None:
        return None
    return " ".join(value.split()) or None
