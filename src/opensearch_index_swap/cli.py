import argparse
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from opensearchpy import OpenSearch

from opensearch_index_swap.alias_swap import (
    load_and_swap,
    move_behind_alias,
    remove_stale_versions,
    rollback,
)
from opensearch_index_swap.clone_swap import load_and_clone_swap
from opensearch_index_swap.errors import IndexSwapError
from opensearch_index_swap.probe import probe
from opensearch_index_swap.species import SPECIES_MAPPINGS, read_species

logger = logging.getLogger("index-swap")

DEFAULT_URL = "http://localhost:9210"


def connect() -> OpenSearch:
    url = os.environ.get("OPENSEARCH_URL", DEFAULT_URL)
    username = os.environ.get("OPENSEARCH_USERNAME")
    password = os.environ.get("OPENSEARCH_PASSWORD")
    auth = (username, password) if username and password else None
    client = OpenSearch(hosts=[url], http_auth=auth, timeout=60)
    logger.info("Connected to OpenSearch at %s", url)
    return client


def confirmed(action: str, skip_prompt: bool) -> bool:
    if skip_prompt:
        return True
    url = os.environ.get("OPENSEARCH_URL", DEFAULT_URL)
    return input(f"{action} on {url}? (Y/n): ") == "Y"


def run_load(client: OpenSearch, args: argparse.Namespace) -> None:
    docs = read_species(args.file)
    if args.method == "clone":
        load_and_clone_swap(client, args.alias, SPECIES_MAPPINGS, docs, replicas=args.replicas)
        return
    load_and_swap(
        client,
        args.alias,
        SPECIES_MAPPINGS,
        docs,
        at=datetime.now(UTC),
        replicas=args.replicas,
        max_drop=args.max_drop,
    )


def run_probe(client: OpenSearch, args: argparse.Namespace) -> None:
    result = probe(client, args.alias, args.seconds, args.interval)
    logger.info("Searches succeeded: %d, failed: %d", result.succeeded, result.failed)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="index-swap")
    parser.add_argument("-y", "--yes", action="store_true", help="skip the confirmation prompt")
    commands = parser.add_subparsers(dest="command", required=True)

    load = commands.add_parser("load", help="load a CSV into a new index and swap it in")
    load.add_argument("--alias", default="species")
    load.add_argument("--file", type=Path, default=Path("data/species.csv"))
    load.add_argument("--method", choices=["alias", "clone"], default="alias")
    load.add_argument("--max-drop", type=float, default=0.10)
    load.add_argument(
        "--replicas", type=int, default=int(os.environ.get("OPENSEARCH_REPLICAS", "0"))
    )

    roll = commands.add_parser("rollback", help="point the alias at the previous version")
    roll.add_argument("--alias", default="species")

    cleanup = commands.add_parser("cleanup", help="delete all but the newest versions")
    cleanup.add_argument("--alias", default="species")
    cleanup.add_argument("--keep", type=int, default=2)

    move = commands.add_parser("move-behind-alias", help="turn an existing index into an alias")
    move.add_argument("--index", default="species")

    probe_cmd = commands.add_parser("probe", help="search repeatedly and count failures")
    probe_cmd.add_argument("--alias", default="species")
    probe_cmd.add_argument("--seconds", type=float, default=30.0)
    probe_cmd.add_argument("--interval", type=float, default=0.01)
    return parser


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args()
    if args.command != "probe" and not confirmed(f"Run {args.command}", args.yes):
        logger.info("Quitting")
        return
    client = connect()
    try:
        if args.command == "load":
            run_load(client, args)
        elif args.command == "rollback":
            rollback(client, args.alias)
        elif args.command == "cleanup":
            remove_stale_versions(client, args.alias, args.keep)
        elif args.command == "move-behind-alias":
            move_behind_alias(client, args.index, at=datetime.now(UTC))
        elif args.command == "probe":
            run_probe(client, args)
    except IndexSwapError as err:
        logger.error("%s", err)
        sys.exit(1)
