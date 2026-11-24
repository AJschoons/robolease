"""Where a command's device listing comes from: the one `--listing` supplies, a live `simctl list`
fetch, or the listing cache, `listing.json` in the state directory, which every supplied or
fetched listing replaces."""
import collections
import os
import sys
import time

from robolease import files
from robolease.drivers import ios_simulator

SCHEMA = 1
CACHE_NAME = "listing.json"
FRESH_FOR_SECONDS = 300
RETRY_WAIT_SECONDS = 2

FLAG = "flag"
SIMCTL = "simctl"
CACHE = "cache"
NONE = "none"
STANDARD_INPUT = "-"

# `document` is None when there is no listing; `is_new` when the cache is to be replaced with it.
Listing = collections.namedtuple("Listing", "source document is_new")
NO_LISTING = Listing(NONE, None, False)
Cache = collections.namedtuple("Cache", "fetched_at document")


def cache_path(state_dir):
    return os.path.join(state_dir, CACHE_NAME)


def read_cache(state_dir):
    """The cache, or None when there is no cache file. Raises `files.Unreadable` when it is not
    the version-1 shape."""
    path = cache_path(state_dir)
    cache = files.read_object(path)
    if cache is None:
        return None
    if not (files.has_schema(cache, SCHEMA) and files.is_integer(cache.get("fetched_at"))
            and ios_simulator.is_listing(cache.get("listing"))):
        raise files.Unreadable(path, "not a version %d listing cache" % SCHEMA)
    return Cache(cache["fetched_at"], cache["listing"])


def write_cache(state_dir, document, now):
    """Replaces the cache with `document`, fetched at `now`. The caller holds the store's lock."""
    files.replace_whole(cache_path(state_dir), {"schema": SCHEMA, "fetched_at": now, "listing": document})


def supplied(path):
    """The `simctl list -j` document `--listing` names: a file, or `-` for standard input read to
    its end. Raises `files.Unreadable` for anything else; no other source is tried."""
    if path == STANDARD_INPUT:
        path = "standard input"
        if sys.stdin is None:
            raise files.Unreadable(path, "closed")
        try:
            data = sys.stdin.buffer.read()
        except OSError as error:
            raise files.Unreadable(path, error.strerror or type(error).__name__) from None
        # A non-blocking standard input with nothing waiting returns None rather than raising.
        if data is None:
            raise files.Unreadable(path, "nothing to read without waiting")
        document = files.parse_object(path, data)
    else:
        document = files.read_object(path)
    if document is None:
        raise files.Unreadable(path, "no such file")
    if not ios_simulator.is_listing(document):
        raise files.Unreadable(path, "not an xcrun simctl list -j document")
    return Listing(FLAG, document, True)


def obtain(cache, now, reuses_fresh_cache, fetch_timeout, retry_wait):
    """The listing for a command given none. A cache under 300 seconds old that lists a device
    stands in for a fetch when `reuses_fresh_cache`. A fetch that exits non-zero is followed by
    `retry_wait` seconds and, only when there is no cache, one more fetch. A fetch that fails
    falls back to the cache at any age."""
    is_fresh = cache is not None and now - cache.fetched_at < FRESH_FOR_SECONDS
    if reuses_fresh_cache and is_fresh and ios_simulator.devices_in(cache.document):
        return Listing(CACHE, cache.document, False)
    fetched = ios_simulator.fetch_listing(fetch_timeout)
    if fetched.exited_non_zero:
        time.sleep(retry_wait)
        if cache is None:
            fetched = ios_simulator.fetch_listing(fetch_timeout)
    if fetched.document is not None:
        return Listing(SIMCTL, fetched.document, True)
    if cache is not None:
        return Listing(CACHE, cache.document, False)
    return Listing(NONE, None, False)
