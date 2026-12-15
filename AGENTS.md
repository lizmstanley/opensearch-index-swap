# opensearch-index-swap

Python CLI (`index-swap`) and library showing how to replace an OpenSearch index with no downtime: load a new versioned index, check it, and move an alias to it in one request. A clone-based swap is kept for comparison. See `README.md`.

## Commands

| Command | Purpose / notes |
| --- | --- |
| `uv sync --locked` | Install pinned dependencies from `uv.lock` (Python `>=3.11`) |
| `uv run ruff format --check` | Check formatting |
| `uv run ruff check` | Lint |
| `uv run mypy` | Strict typecheck on `src/` and `tests/` |
| `docker compose up -d` | Start single-node OpenSearch on `localhost:9210` (security off, local only) |
| `OPENSEARCH_URL=http://localhost:9210 uv run pytest` | Unit and integration tests; integration tests skip without `OPENSEARCH_URL` |
| `uv run index-swap` | CLI: `load`, `rollback`, `cleanup`, `move-behind-alias`, `probe` |

## Layout

- `src/opensearch_index_swap/`: `alias_swap.py`, `clone_swap.py`, shared steps in `indexes.py`, pure version logic in `versions.py`, sample data reader in `species.py`, `probe.py`, `cli.py`.
- `tests/unit/`: pure functions only, no OpenSearch.
- `tests/integration/`: real OpenSearch, one random alias per test, deleted afterward.
- `data/species.csv`: sample data.

## Rules and invariants

- The alias moves only after every check passes (bulk errors, green health, count drop). A failed check must leave the alias where it was.
- Move an alias with one `_aliases` request (remove and add together). Never delete the index an alias serves.
- Versioned index names are `<alias>_<UTC %Y%m%d%H%M%S>` so they sort by load time.
- With opensearch-py, `timeout=` on an API call is read as the HTTP timeout unless `request_timeout=` is also passed.
- Never name a company, client, or product this was first built for, in code, docs, or commits.
