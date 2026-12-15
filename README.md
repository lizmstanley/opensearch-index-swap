# opensearch-index-swap

Replace an OpenSearch or Elasticsearch index in production with no downtime. Each load builds a brand new index, checks it, and only then swaps it in for the one serving search. If any check fails, search keeps reading the old index.

Rebuilding the whole index is faster and safer than updating documents in place. An update is a delete plus a reindex of the whole document, a failed run leaves a mix of old and new data, and you still have to find and delete the documents that disappeared from the source. A fresh index always matches the source exactly.

This repo has two ways to do the swap, so you can compare them:

1. **Clone swap.** Load into `<name>_tmp`, clone the live index to `<name>_bak`, delete the live index, then clone `<name>_tmp` into its place. The [clone API](https://docs.opensearch.org/latest/api-reference/index-apis/clone/) hard-links the segment files instead of copying documents, so it's almost instantaneous. For that short moment, though, the live name doesn't exist.
2. **Alias swap.** Search reads an alias. Each load writes a new versioned index (`species_20261214093000`), and one atomic `_aliases` request moves the alias over. There is no moment where the name is missing, and rolling back is the same request pointed at the previous version.

The sample data is a small bird species list in [`data/species.csv`](./data/species.csv).

## How the alias swap works

```mermaid
flowchart LR
    CSV["species.csv"] -->|"1. bulk load\n(refresh off, 0 replicas)"| New[("species_20261214...")]
    New -->|"2. restore settings,\nrefresh, wait for green"| New
    New -->|"3. count check\nvs live"| Check{"drop > 10%?"}
    Check -->|"no"| Swap["4. one _aliases request"]
    Check -->|"yes"| Stop["stop: alias unchanged"]
    Swap --> Alias(["alias: species"])
    Alias -.->|"before"| Old[("species_20261201...")]
    Alias -->|"after"| New
```

1. Create the new index with `refresh_interval: -1` and `number_of_replicas: 0`, so the bulk load writes each document once and doesn't keep making new segments searchable.
2. Bulk load. Any rejected document fails the load, and a missing CSV file fails it before it starts.
3. Put refresh and replicas back, refresh once, and wait for the index to go green.
4. Compare the new count with the live count. A drop of more than 10% (`--max-drop`) stops the swap.
5. Move the alias in one `_aliases` request.

The previous version stays until `cleanup` runs, which keeps the two newest versions and never deletes the one the alias serves.

## Project layout

- [`src/opensearch_index_swap/alias_swap.py`](./src/opensearch_index_swap/alias_swap.py) - load and swap, rollback, cleanup, and moving an existing index behind an alias
- [`src/opensearch_index_swap/clone_swap.py`](./src/opensearch_index_swap/clone_swap.py) - the clone swap, for comparison
- [`src/opensearch_index_swap/indexes.py`](./src/opensearch_index_swap/indexes.py) - shared steps: create for loading, bulk load, prepare for search, clone
- [`src/opensearch_index_swap/probe.py`](./src/opensearch_index_swap/probe.py) - searches in a loop and counts failures, to run while a swap happens
- [`src/opensearch_index_swap/cli.py`](./src/opensearch_index_swap/cli.py) - the `index-swap` command
- [`tests/unit`](./tests/unit) - version naming, cleanup selection, CSV parsing
- [`tests/integration`](./tests/integration) - runs against a real OpenSearch: every failed check leaves the alias alone, rollback, cleanup, and zero failed searches during repeated swaps

## Prerequisites

- Python 3.11+ and [`uv`](https://docs.astral.sh/uv/)
- Docker, for the local OpenSearch

## Quick start

1. Install dependencies:
   ```bash
   uv sync
   ```
2. Start a single-node OpenSearch on port 9210 (security turned off, local only):
   ```bash
   docker compose up -d
   ```
3. Load the sample data. The first load creates `species_<timestamp>` and the `species` alias:
   ```bash
   uv run index-swap load
   ```
   It asks you to confirm the target first. Pass `-y` (before the command name) to skip that in automated runs.
4. Load again to see the swap. The alias moves to the new version and the old one stays:
   ```bash
   uv run index-swap -y load
   curl -s 'localhost:9210/_cat/aliases/species?v'
   ```
5. Roll back, or clean up old versions:
   ```bash
   uv run index-swap -y rollback
   uv run index-swap -y cleanup --keep 2
   ```

Set `OPENSEARCH_URL` (and `OPENSEARCH_USERNAME` and `OPENSEARCH_PASSWORD` if your cluster needs them) to point somewhere else. `OPENSEARCH_REPLICAS` sets the replica count after the load (default `0`, since the local cluster has one node and replicas would never be allocated).

## Seeing the difference

`probe` searches an index in a loop and counts the failures. Run it in one terminal while running loads in another:

```bash
uv run index-swap probe --alias species --seconds 30
```

```bash
for i in $(seq 1 10); do uv run index-swap -y load --method clone; done
```

On my machine, against this sample data, 10 clone swaps failed 428 of 9,701 searches: 292 with `index_not_found_exception` while the name didn't exist, and 136 with `search_phase_execution_exception` while the new clone's shards were starting. Ten alias swaps failed 0 of 10,487. Your numbers will vary, but any search that isn't answered by a cache in front of OpenSearch can land in that window.

## Moving an existing index behind an alias

An alias can't have the same name as an index, so you can't add a `species` alias while a `species` index exists. Deleting the index first would bring the gap right back.

```bash
uv run index-swap move-behind-alias --index species
```

This clones `species` to a versioned index, then adds the alias and deletes the old index in one `_aliases` request (the `remove_index` action). Searches go to the index right up until that request and to the alias right after it. Note that the old index is write-blocked during the clone, so don't run this while something else is writing to it.

## Limits

- One load at a time per alias. Two loads at once would each create a version, and the second swap wins. Run loads from one place (a scheduled job or a GitHub Actions workflow with a `concurrency` group).
- While a load runs you need room for the live index, the previous version, and the new one.
- The count check only catches a drop. It won't notice wrong data with the right count, so add checks that fit your data (a known document, a field that must never be empty).

## Development

```bash
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run mypy
docker compose up -d
OPENSEARCH_URL=http://localhost:9210 uv run pytest
```

Integration tests skip when `OPENSEARCH_URL` isn't set.

## License

PolyForm Noncommercial 1.0.0. See [`LICENSE.md`](./LICENSE.md).
