from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator

logger = logging.getLogger("cortex.telemetry")


@contextmanager
def measure(operation: str, **fields: object) -> Iterator[dict[str, object]]:
    started = time.perf_counter()
    result: dict[str, object] = {"operation": operation, **fields}
    try:
        yield result
        result["status"] = "ok"
    except Exception as exc:  # noqa: BLE001
        result["status"] = "error"
        result["error_category"] = type(exc).__name__
        raise
    finally:
        result["latency_ms"] = int((time.perf_counter() - started) * 1000)
        logger.info("runtime_metric %s", result)
