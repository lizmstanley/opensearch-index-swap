import logging
import time
from dataclasses import dataclass

from opensearchpy import OpenSearch, TransportError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProbeResult:
    succeeded: int
    failed: int


def probe(client: OpenSearch, alias: str, seconds: float, interval: float) -> ProbeResult:
    """Search `alias` repeatedly for `seconds` and count the searches that fail.

    Run it while a load swaps the index to see whether search ever misses.
    """
    succeeded = failed = 0
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            client.search(index=alias, body={"size": 0, "query": {"match_all": {}}})
            succeeded += 1
        except TransportError as err:
            failed += 1
            logger.warning("Search failed: %s %s", err.status_code, err.error)
        time.sleep(interval)
    return ProbeResult(succeeded, failed)
