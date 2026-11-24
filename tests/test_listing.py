"""Listing sources: a listing supplied with `--listing`, the listing cache, what a failed
`simctl list` falls back to, and the source `status` names.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. The device id a command grants or shows tells the sources apart: the
live `simctl list` lists `Example Sim 1` as <5>, a seeded cache as <1>, a supplied listing as <7>."""
import json
import os
import time
import unittest

from tests.fake_xcrun import simctl_listing
from tests.lease_harness import (
    CLOCK, OWNER, LeaseTestCase, contents_of, device_id, lease, row, sim, slot_entry,
)

LIVE = [sim("Example Sim 1", 5)]
CACHED = [sim("Example Sim 1", 1)]
SUPPLIED = [sim("Example Sim 1", 7)]
NO_POOL_DEVICE = [sim("My iPhone", 8)]
FRESH = CLOCK - 299
STALE = CLOCK - 300
TWO_DAYS_AGO = CLOCK - 172800
NOT_A_LISTING = ("== Devices ==\n-- iOS 27.2 --\n"
                 "    Example Sim 1 (00000000-0000-0000-0000-000000000007) (Shutdown)\n")


class ListingPool(LeaseTestCase):
    """One slot, `Example Sim 1` on iOS 27.2; now = CLOCK; `simctl list` lists it as <5>. A
    listing that exits non-zero is retried with no wait (the seam) unless a test sets one."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(*LIVE)

    def granted_device(self, result):
        """The device id of the lease `acquire` printed; the grant must have exited 0."""
        self.assertEqual(0, result.returncode, result.stderr)
        return self.printed_lease(result).get("device_id")

    def acquire_from_stdin(self, data):
        return self.robolease_with_input(data, "acquire", "--owner", OWNER, "--spec", str(self.spec_path),
                                         "--listing", "-")


# MARK: - R31 · a listing supplied with --listing is the listing; no `simctl list` runs (D11; LS1)

class SuppliedListing(ListingPool):

    def test_grants_the_supplied_device_and_calls_no_list__for_acquire_with_a_listing_file(self):
        """`--listing <file>` is the listing: its <7> is granted and `simctl list` never runs — a caller holding a listing would pay a second slow fetch, or get a device the live listing shows (D11; LS1)"""
        supplied = self.given_listing_file(SUPPLIED)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertEqual((device_id(7), 0), (self.granted_device(result), self.list_calls()))

    def test_rewrites_the_cache_with_the_supplied_listing_at_now__for_acquire_with_a_listing_file(self):
        """the supplied listing replaces the cache, fetched_at now — the next acquire would reuse a two-day-old listing instead (U3 "the cache is rewritten"; LS1; Formats)"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        supplied = self.given_listing_file(SUPPLIED)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": simctl_listing(SUPPLIED)}, self.cached())

    def test_grants_the_device_read_from_standard_input_and_calls_no_list__for_acquire_with_listing_dash(self):
        """`--listing -` reads the listing from standard input: <7> granted, no `simctl list` — a harness piping its listing would be ignored (D11; LS1)"""
        result = self.acquire_from_stdin(json.dumps(simctl_listing(SUPPLIED)))

        self.assertEqual((device_id(7), 0), (self.granted_device(result), self.list_calls()))

    def test_shuts_the_supplied_device_down_and_calls_no_list__for_release_with_a_listing_file(self):
        """release takes `--listing` too: the caller's lease on <7> is released from the supplied listing, no `simctl list` — the live listing lacks <7>, so reaping would drop it as vanished and nothing would be shut down (D11 "all three verbs take it")"""
        self.given_store(lease(1, "Example Sim 1", 7, owner=OWNER, clock=CLOCK))
        supplied = self.given_listing_file(SUPPLIED)

        result = self.release(OWNER, "--listing", str(supplied))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([device_id(7)], 0), (self.shutdowns(), self.list_calls()))

    def test_grants_and_exits__for_acquire_with_a_listing_file_while_standard_input_stays_open_and_silent(self):
        """with `--listing <file>` standard input is not read: the command exits with its lease although stdin never closes — a harness that leaves stdin open would hang every call (D11; "All units" Standard input; LS2)"""
        supplied = self.given_listing_file(SUPPLIED)

        code, out = self.run_with_open_stdin("acquire", "--owner", OWNER, "--spec", str(self.spec_path),
                                             "--listing", str(supplied))

        self.assertEqual(0, code)
        self.assertEqual(device_id(7), json.loads(out).get("device_id"))


# MARK: - R32 · a supplied listing that is not a `simctl list -j` document is D14's error, not a fall-through (D11, D14; LS3)

class UnusableSuppliedListing(ListingPool):

    def test_exits_5_naming_the_file_and_calls_no_list__for_a_listing_file_whose_device_type_is_not_text(self):
        """a device whose `deviceTypeIdentifier` is a list is not a `simctl list -j` document: exit 5 naming the file, not a TypeError traceback (U3 "A file that is not such a document is D14's error naming it")"""
        listing = simctl_listing(SUPPLIED)
        for entries in listing["devices"].values():
            for entry in entries:
                entry["deviceTypeIdentifier"] = [entry["deviceTypeIdentifier"]]
        supplied = self.given_json(self.scratch / "supplied-listing.json", listing)
        before = contents_of(supplied)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertUnreadableStateError(result, supplied, before)
        self.assertEqual(("", 0), (result.stdout, self.list_calls()))

    def test_exits_5_naming_the_file_and_writes_no_cache__for_a_listing_file_whose_device_id_holds_a_space(self):
        """a device id is printed to every caller and passed to `simctl shutdown`, so one outside 1 to 64 of `[A-Za-z0-9-]` makes the document no listing: exit 5, and nothing reaches the cache other callers reuse (D11, D14)"""
        supplied = self.given_listing_file([dict(SUPPLIED[0], udid="x y")])
        before = contents_of(supplied)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertUnreadableStateError(result, supplied, before)
        self.assertEqual(("", 0, False), (result.stdout, self.list_calls(), self.cache_path.exists()))

    def test_exits_5_naming_the_file_and_writes_no_cache__for_a_listing_file_whose_device_id_holds_a_newline(self):
        """a device id holding a newline would forge a line in `status` text: exit 5 naming the file, and no cache (D11, D14)"""
        supplied = self.given_listing_file([dict(SUPPLIED[0], udid=device_id(7) + "\nslot 2")])
        before = contents_of(supplied)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertUnreadableStateError(result, supplied, before)
        self.assertEqual(("", False), (result.stdout, self.cache_path.exists()))

    def test_exits_5_naming_the_cache_and_leaves_it__for_acquire_with_a_fresh_cache_whose_device_id_holds_a_space(self):
        """the same document in `listing.json` is a cache outside its shape: exit 5 naming it (D14 "a cache in any of those conditions")"""
        self.given_cache([dict(CACHED[0], udid="x y")], FRESH)
        before = contents_of(self.cache_path)

        result = self.acquire(OWNER)

        self.assertUnreadableStateError(result, self.cache_path, before)
        self.assertEqual("", result.stdout)

    def test_exits_5_naming_the_file_and_calls_no_list__for_a_listing_file_that_is_not_json(self):
        """a supplied file in `simctl list`'s text form (no `-j`) is exit 5 naming it, left as it was, and no other source is tried — a typo'd path would silently lease from a listing the caller did not name (D11; LS3)"""
        supplied = self.given_bytes(self.scratch / "supplied-listing.txt", NOT_A_LISTING.encode("utf-8"))
        before = contents_of(supplied)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertUnreadableStateError(result, supplied, before)
        self.assertEqual(("", 0), (result.stdout, self.list_calls()))

    def test_exits_5_naming_the_file_and_calls_no_list__for_a_listing_file_holding_a_json_array(self):
        """JSON that is not a `simctl list -j` object is exit 5 naming the file — reading `[]` as an empty listing would report no pool for a caller's mistake (D11, D14)"""
        supplied = self.given_bytes(self.scratch / "supplied-listing.json", b"[]")
        before = contents_of(supplied)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertUnreadableStateError(result, supplied, before)
        self.assertEqual(("", 0), (result.stdout, self.list_calls()))

    def test_exits_5_without_a_traceback_and_calls_no_list__for_listing_dash_with_text_that_is_not_json(self):
        """text on standard input that is not a listing is exit 5, no traceback, no other source tried — falling through to simctl would lease from a listing the caller did not give (D11; LS3; assumed Q39)"""
        result = self.acquire_from_stdin(NOT_A_LISTING)

        self.assertEqual((5, "", 0), (result.returncode, result.stdout, self.list_calls()))
        self.assertNotIn("Traceback", result.stderr)

    def test_exits_5_naming_standard_input_and_calls_no_list__for_listing_dash_with_standard_input_closed(self):
        """with no standard input at all, `--listing -` names standard input as the source it cannot use: exit 5, not an AttributeError traceback (D11, D14)"""
        result = self.robolease_with_stdin(None, "acquire", "--owner", OWNER, "--spec", str(self.spec_path),
                                           "--listing", "-")

        self.assertStandardInputRefused(result)

    def test_exits_5_naming_standard_input_and_calls_no_list__for_listing_dash_when_standard_input_cannot_be_read(self):
        """standard input open for writing only fails its read with EBADF: exit 5 naming standard input, not an OSError traceback (D11, D14)"""
        write_only = os.open(str(self.scratch / "write-only"), os.O_WRONLY | os.O_CREAT)
        self.addCleanup(os.close, write_only)

        result = self.robolease_with_stdin(write_only, "acquire", "--owner", OWNER, "--spec", str(self.spec_path),
                                           "--listing", "-")

        self.assertStandardInputRefused(result)

    def test_exits_5_naming_standard_input_and_calls_no_list__for_listing_dash_with_a_non_blocking_empty_pipe(self):
        """a non-blocking standard input with nothing waiting reads as no data at all rather than failing: exit 5 naming standard input, not an AttributeError traceback (D11, D14)"""
        read_end, write_end = os.pipe()
        self.addCleanup(os.close, read_end)
        self.addCleanup(os.close, write_end)
        os.set_blocking(read_end, False)

        result = self.robolease_with_stdin(read_end, "acquire", "--owner", OWNER, "--spec", str(self.spec_path),
                                           "--listing", "-")

        self.assertStandardInputRefused(result)

    def assertStandardInputRefused(self, result):
        self.assertEqual((5, "", 0), (result.returncode, result.stdout, self.list_calls()), result.stderr)
        self.assertIn("standard input", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_exits_5_naming_the_path_and_calls_no_list__for_a_listing_file_that_does_not_exist(self):
        """a `--listing` path with no file is exit 5 naming the path, not a fall-through to simctl — the caller named that source (assumed Q38)"""
        absent = self.scratch / "absent-listing.json"

        result = self.acquire(OWNER, "--listing", str(absent))

        self.assertEqual((5, "", 0), (result.returncode, result.stdout, self.list_calls()))
        self.assertIn(str(absent), result.stderr)
        self.assertNotIn("Traceback", result.stderr)


# MARK: - R33 · a fetched listing is cached in listing.json, fetched_at now (Formats; LS6)

class CacheIsWritten(ListingPool):

    def test_writes_the_fetched_listing_with_fetched_at_now__for_acquire_with_no_cache_file(self):
        """a successful fetch is saved as {"schema": 1, "fetched_at": now, "listing": <the document>} — with no cache written, every acquire pays a fetch and a failed one has nothing to fall back on (Formats; LS6)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": simctl_listing(LIVE)}, self.cached())

    def test_writes_the_fetched_listing_and_exits_4__for_acquire_when_the_fetch_matches_no_row(self):
        """a successful fetch with no pool device still replaces the cache — left stale, a later failed fetch falls back to it and grants a device the last fetch showed gone (U3 "`acquire` fetches … and rewrites the cache"; LS6)"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.given_devices(*NO_POOL_DEVICE)

        result = self.acquire(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": simctl_listing(NO_POOL_DEVICE)}, self.cached())

    def test_writes_the_supplied_listing_and_exits_4__for_acquire_with_a_listing_file_matching_no_row(self):
        """`acquire --listing` replaces the cache even when the listing has no pool device (U3 "and the cache is rewritten"; LS1)"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        supplied = self.given_listing_file(NO_POOL_DEVICE)

        result = self.acquire(OWNER, "--listing", str(supplied))

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": simctl_listing(NO_POOL_DEVICE)}, self.cached())


# MARK: - R34 · acquire and release reuse a cache under 300 s old; at 300 s, or holding no device, they fetch; status always fetches (LS4, LS5, LS6, LS10, LS11)

class CacheReuse(ListingPool):

    def test_grants_the_cached_device_and_calls_no_list__for_acquire_with_a_cache_299_seconds_old(self):
        """a cache fetched 299 s ago is the listing: its <1> is granted though the live listing no longer has it, and `simctl list` never runs (LS4, LS11; U3 "under 300 seconds ago is reused")"""
        self.given_cache(CACHED, fetched_at=FRESH)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(1), 0), (self.granted_device(result), self.list_calls()))

    def test_leaves_the_cache_as_it_was__for_acquire_reusing_a_cache_299_seconds_old(self):
        """reusing the cache does not rewrite it — a fetched_at moved to now would keep a stale listing fresh for ever (Formats "Its age is now − fetched_at")"""
        seeded = self.given_cache(CACHED, fetched_at=FRESH)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(seeded, self.cached())

    def test_grants_the_live_device_after_one_list_call__for_acquire_with_a_cache_300_seconds_old(self):
        """at exactly 300 s the cache is stale: one `simctl list`, and its <5> is granted — a five-minute-old listing would keep handing out deleted devices (LS6; U3 "At 300 seconds or older, acquire fetches")"""
        self.given_cache(CACHED, fetched_at=STALE)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(5), 1), (self.granted_device(result), self.list_calls()))

    def test_rewrites_the_cache_with_the_live_listing_at_now__for_acquire_with_a_cache_300_seconds_old(self):
        """the stale cache is replaced by the fetched listing, fetched_at now — the next acquire would fetch again, or fall back to the old listing (LS6; U3 "and rewrites the cache")"""
        self.given_cache(CACHED, fetched_at=STALE)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": simctl_listing(LIVE)}, self.cached())

    def test_grants_the_live_device_after_one_list_call__for_acquire_with_a_fresh_cache_holding_no_device(self):
        """a cache 60 s old that lists no device is treated as no cache: one `simctl list`, <5> granted — an empty listing cached during a hiccup would report no pool for five minutes (LS10; U3)"""
        self.given_cache([], fetched_at=CLOCK - 60)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(5), 1), (self.granted_device(result), self.list_calls()))

    def test_shuts_the_cached_device_down_and_calls_no_list__for_release_with_a_cache_299_seconds_old(self):
        """release reuses a fresh cache too: the lease on <1> is released from it, no `simctl list` — release would pay a slow fetch, and with the live listing its lease would be reaped as vanished, not shut down (LS4)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.given_cache(CACHED, fetched_at=FRESH)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([device_id(1)], 0), (self.shutdowns(), self.list_calls()))

    def test_shows_the_live_device_after_one_list_call__for_status_with_a_cache_299_seconds_old(self):
        """status always fetches: one `simctl list`, source `simctl`, slot 1 on <5> — status is how a person sees the machine as it is now (LS5; U3 "`status` always fetches")"""
        self.given_cache(CACHED, fetched_at=FRESH)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, "simctl", device_id(5)),
                         (self.list_calls(), status.get("source"), slot_entry(status, 1).get("device_id")))


# MARK: - R35 · simctl exits non-zero: with no cache file, a 2 s wait and one more fetch; with one, a 2 s wait and the cache (LS7, LS8, LS18)

class ListingExitsNonZero(ListingPool):

    def test_exits_4_after_two_list_calls__when_both_exit_non_zero_and_there_is_no_cache_file(self):
        """no cache file and `simctl list` exits 1 twice: two calls, then the pool is unknown, exit 4, nothing on stdout (LS7)"""
        self.fake.set_exit("list", 1)

        result = self.acquire(OWNER)

        self.assertEqual((4, "", 2), (result.returncode, result.stdout, self.list_calls()))

    def test_grants_from_the_second_list_call__when_only_the_first_exits_non_zero_and_there_is_no_cache_file(self):
        """the retried fetch's listing is the listing: <5> granted after two calls — a transient simctl failure would cost the caller its device (LS7 "if that fails too, the pool is unknown")"""
        self.fake.set_exits("list", [1, 0])

        result = self.acquire(OWNER)

        self.assertEqual((device_id(5), 2), (self.granted_device(result), self.list_calls()))

    def test_waits_the_retry_wait_between_the_two_list_calls__when_there_is_no_cache_file(self):
        """the second fetch comes at least the retry wait after the first (1 s through the seam) — an immediate retry hits the same transient failure (LS7)"""
        self.given_retry_wait(1)
        self.fake.set_exit("list", 1)

        self.acquire(OWNER)

        calls = self.fake.calls_of("list")
        self.assertEqual(2, len(calls))
        self.assertGreaterEqual(calls[1]["at"] - calls[0]["at"], 1.0)

    def test_waits_2_seconds_between_the_two_list_calls__with_no_seam_and_no_cache_file(self):
        """with no seam set, the real wait between the two fetches is at least 2 seconds (LS7; U3 "one test observes the real wait")"""
        self.given_real_retry_wait()
        self.fake.set_exit("list", 1)

        self.acquire(OWNER)

        calls = self.fake.calls_of("list")
        self.assertEqual(2, len(calls))
        self.assertGreaterEqual(calls[1]["at"] - calls[0]["at"], 2.0)

    def test_grants_the_cached_device_after_one_list_call__when_simctl_exits_non_zero_and_the_cache_is_two_days_old(self):
        """a cache file of any age is the fallback: one `simctl list`, no second, and the two-day-old <1> is granted (LS8; U3 "a cache file of any age … no second fetch, the cache is the listing")"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(1), 1), (self.granted_device(result), self.list_calls()))

    def test_waits_the_retry_wait_after_the_list_call_before_answering__when_falling_back_to_the_cache(self):
        """the fallback still waits (1 s through the seam) after the failed call before it answers (LS8 "but still a 2-second wait"; U3)"""
        self.given_retry_wait(1)
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result = self.acquire(OWNER)
        ended = time.time()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertGreaterEqual(ended - self.fake.calls_of("list")[0]["at"], 1.0)

    def test_leaves_the_cache_as_it_was__when_falling_back_to_it(self):
        """the fallback does not rewrite the cache — a fetched_at moved to now would pass a two-day-old listing off as fresh to the next acquire (Formats "fetched_at", "Its age is now − fetched_at")"""
        seeded = self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(seeded, self.cached())

    def test_exits_4_after_one_list_call__when_simctl_exits_non_zero_and_a_fresh_cache_holds_no_device(self):
        """a fresh empty cache is no cache for freshness, but its file still stops the retry: one call, then the pool is unknown (LS18 EXACT "one simctl attempt, not two"; U3 "a cache file of any age")"""
        self.given_cache([], fetched_at=CLOCK - 60)
        self.fake.set_exit("list", 1)

        result = self.acquire(OWNER)

        self.assertEqual((4, "", 1), (result.returncode, result.stdout, self.list_calls()))


# MARK: - R36 · xcrun missing, a fetch past its limit, or exit 0 with no output: no retry; the cache at any age, else unknown (LS9, LS17)

class ListingFailsWithoutRetry(ListingPool):

    def test_exits_4_after_one_list_call_without_a_traceback__when_simctl_prints_json_nested_too_deep(self):
        """simctl output the parser cannot take (JSON 100,000 deep) is a failed fetch, not a RecursionError: one call, exit 4 (LS17 "treated as a failed listing, with no retry")"""
        self.fake.set_listing_text("[" * 100000 + "]" * 100000)

        result = self.acquire(OWNER)

        self.assertEqual((4, "", 1), (result.returncode, result.stdout, self.list_calls()))
        self.assertNotIn("Traceback", result.stderr)

    def test_exits_4_after_one_list_call__when_simctl_runs_past_its_limit_and_there_is_no_cache_file(self):
        """a fetch past its limit (1 s through the seam, simctl taking 5) is given up, not retried: one call, exit 4 (LS9; U3 "a fetch past 60 seconds … no retry")"""
        self.given_list_limit(1)
        self.fake.set_delay("list", 5)

        result = self.acquire(OWNER)

        self.assertEqual((4, "", 1), (result.returncode, result.stdout, self.list_calls()))

    def test_grants_the_cached_device_after_one_list_call__when_simctl_runs_past_its_limit_and_the_cache_is_two_days_old(self):
        """a fetch past its limit falls back to the cache at any age: <1> granted after one call (LS9 "falls to the cache at any age")"""
        self.given_list_limit(1)
        self.fake.set_delay("list", 5)
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(1), 1), (self.granted_device(result), self.list_calls()))

    def test_exits_4_after_one_list_call__when_simctl_exits_0_with_no_output_and_there_is_no_cache_file(self):
        """exit 0 with nothing printed is a failed listing, not retried: one call, exit 4 (LS17)"""
        self.fake.set_silent("list")

        result = self.acquire(OWNER)

        self.assertEqual((4, "", 1), (result.returncode, result.stdout, self.list_calls()))

    def test_grants_the_cached_device_after_one_list_call__when_simctl_exits_0_with_no_output_and_the_cache_is_two_days_old(self):
        """exit 0 with nothing printed falls back to the cache at any age: <1> granted after one call (LS17 "the cache at any age")"""
        self.fake.set_silent("list")
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)

        result = self.acquire(OWNER)

        self.assertEqual((device_id(1), 1), (self.granted_device(result), self.list_calls()))

    def test_exits_4_with_nothing_on_stdout__when_xcrun_is_missing_and_there_is_no_cache_file(self):
        """no `xcrun` on PATH and no cache: the pool is unknown, exit 4 (LS9)"""
        self.fake.remove()

        result = self.acquire(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout))

    def test_grants_the_cached_device__when_xcrun_is_missing_and_the_cache_is_two_days_old(self):
        """no `xcrun` on PATH falls back to the cache at any age: <1> granted (LS9 "falls to the cache at any age")"""
        self.fake.remove()
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)

        result = self.acquire(OWNER)

        self.assertEqual(device_id(1), self.granted_device(result))


# MARK: - R37 · status names its source: flag, simctl, cache or none (SU3; Formats)

class StatusSource(ListingPool):

    def status_from_stdin(self, data):
        result = self.robolease_with_input(data, "status", "--json", "--spec", str(self.spec_path),
                                           "--listing", "-")
        return result, (json.loads(result.stdout) if result.stdout.strip() else None)

    def test_names_source_flag_with_the_supplied_device_and_calls_no_list__for_status_with_a_listing_file(self):
        """`status --json --listing <file>`: source `flag`, slot 1 on <7>, no `simctl list` — a reader could not tell a supplied listing from the machine's (Formats `flag`; LS1 changed by decision)"""
        supplied = self.given_listing_file(SUPPLIED)

        result = self.status("--json", "--listing", str(supplied))

        self.assertEqual(0, result.returncode, result.stderr)
        status = json.loads(result.stdout)
        self.assertEqual(("flag", device_id(7), 0),
                         (status.get("source"), slot_entry(status, 1).get("device_id"), self.list_calls()))

    def test_names_source_flag_with_the_supplied_device_and_calls_no_list__for_status_with_listing_dash(self):
        """a listing read from standard input is source `flag` too, not `stdin` (Formats "`source` is `flag`, `simctl`, `cache` or `none`"; LS1 changed by decision)"""
        result, status = self.status_from_stdin(json.dumps(simctl_listing(SUPPLIED)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("flag", device_id(7), 0),
                         (status.get("source"), slot_entry(status, 1).get("device_id"), self.list_calls()))

    def test_names_source_cache_with_the_cached_device__when_simctl_exits_non_zero_and_the_cache_is_two_days_old(self):
        """a status answered from the cache says `cache` and shows the cached <1>, exit 0 — a two-day-old state would read as live (SU3; U3 "`source` in the JSON tells … the cache")"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("cache", device_id(1)), (status.get("source"), slot_entry(status, 1).get("device_id")))

    def test_says_the_states_came_from_the_cache__for_text_status_when_simctl_exits_non_zero_and_the_cache_is_two_days_old(self):
        """text status answered from the cache says so — a person would take two-day-old states for the machine's (SU3; U3 "the text form says when device states came from the cache"; assumed Q46)"""
        self.given_cache(CACHED, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("cache", result.stdout.lower())

    def test_does_not_mention_the_cache__for_text_status_from_a_live_listing(self):
        """text status from a live fetch does not claim the cache — a line that always says "cache" tells the reader nothing (SU3; assumed Q46)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("cache", result.stdout.lower())

    def test_names_source_none_and_exits_4__for_status_with_a_listing_file_matching_no_row(self):
        """a supplied listing with no pool device is an unknown pool: exit 4, source `none`, not `flag` (Formats "With the pool unknown … `source` is `none`"; D15)"""
        supplied = self.given_listing_file(NO_POOL_DEVICE)

        result = self.status("--json", "--listing", str(supplied))

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual("none", json.loads(result.stdout).get("source"))

    def test_names_source_none_and_exits_4_after_one_list_call__when_simctl_exits_non_zero_and_the_cache_holds_no_pool_device(self):
        """a cache fallback with no pool device is an unknown pool: source `none`, exit 4, one call (LS18; U3 "a cache file of any age")"""
        self.given_cache(NO_POOL_DEVICE, fetched_at=TWO_DAYS_AGO)
        self.fake.set_exit("list", 1)

        result, status = self.status_json()

        self.assertEqual((4, "none", 1), (result.returncode, status.get("source"), self.list_calls()))


if __name__ == "__main__":
    unittest.main()
