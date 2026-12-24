"""Calls to outside data sources (Yahoo, Kraken, Alpaca, Finnhub) that never hold up a page for long.

Without internet a request can hang for minutes before it fails. Each call therefore runs in a worker thread and the
caller waits a few seconds at most, then falls back to its saved copy. The call goes on in the background, so its
result is there for the next request.

A source counts as down when two different calls failed or hung since its last success. While it is down nobody
waits for it, and one call at a time tests whether it is back.
"""

import threading
import time
from collections import defaultdict
from collections.abc import Callable, Hashable
from concurrent.futures import Future, ThreadPoolExecutor

WAIT = 4.0  # seconds a caller waits when it has a saved copy to fall back on
FIRST_WAIT = 25.0  # nothing saved yet: wait longer
RETRY = 30.0  # a failed call is not repeated sooner than this
DOWN_AFTER = 2


class SourceDown(ConnectionError):
    """The source gave no answer in time."""


class NoData(Exception):
    """The source answered that it has nothing for this symbol. Not a connection problem."""


_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="source")
_lock = threading.Lock()
_jobs: dict[tuple[str, Hashable], Future] = {}
_failed: dict[str, dict[Hashable, float]] = defaultdict(dict)  # source -> call -> when it failed, since the last success


def is_down(source: str) -> bool:
    return len(_failed[source]) >= DOWN_AFTER


def _busy(source: str, key: Hashable) -> bool:
    return any(s == source and k != key and job.running() for (s, k), job in _jobs.items())


def call[T](source: str, key: Hashable, fn: Callable[[], T], wait: float = WAIT) -> T:
    """Result of `fn`, shared by callers that ask for the same `key` meanwhile. Raises SourceDown after `wait`."""
    with _lock:
        failed_at = _failed[source].get(key)
        job = _jobs.get((source, key))
        if job is None:
            if failed_at is not None and time.monotonic() - failed_at < RETRY:
                raise SourceDown(f"no connection to the {source} data source")
            if is_down(source) and _busy(source, key):
                raise SourceDown(f"no connection to the {source} data source")
            job = _jobs[(source, key)] = _pool.submit(_run, source, key, fn)
        if failed_at is not None or is_down(source):
            wait = 0
    try:
        return job.result(timeout=wait)
    except NoData:
        raise
    except Exception as e:
        if not job.done():  # still hanging
            with _lock:
                if (source, key) in _jobs:
                    _failed[source].setdefault(key, time.monotonic())
            raise SourceDown(f"no answer from the {source} data source yet, the download goes on") from None
        raise SourceDown(f"no connection to the {source} data source") from e


def _run[T](source: str, key: Hashable, fn: Callable[[], T]) -> T:
    try:
        with _lock:
            skip = is_down(source) and _busy(source, key)  # queued before the source went down
        if skip:
            raise SourceDown(source)
        result = fn()
    except NoData:
        with _lock:
            _jobs.pop((source, key), None)
        raise
    except Exception:
        with _lock:
            _failed[source][key] = time.monotonic()
            _jobs.pop((source, key), None)
        raise
    with _lock:
        _failed[source].clear()
        _jobs.pop((source, key), None)
    return result


def reset() -> None:
    """Forget failures and running calls (tests)."""
    with _lock:
        _failed.clear()
        _jobs.clear()
