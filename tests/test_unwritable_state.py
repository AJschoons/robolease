"""A state directory or file the tool cannot write (D5): 001's D14 error on every verb, for the
store and for the listing cache: exit 5, the path of the file it could not write (`leases.json` or
`listing.json`, never the partial file's), no traceback, no partial file left, and a store that
was there byte for byte as it was. `run`'s command never starts.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, contents_of, lease, row, sim,
)


class StatePool(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, all listed; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3))
        self.command, self.marker = self.given_never_started_command()

    def partial_files(self):
        """The names in the state directory that end `.tmp`."""
        return sorted(path.name for path in self.state_dir.glob("*.tmp"))

    def assertCannotWriteError(self, result, path, store_before, partials_before):
        """D5: exit 5, `path` on standard error and the partial file's name nowhere, no traceback,
        the store as it was, and no partial file the test did not put there."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertIn(str(path), result.stderr)
        self.assertNotIn(str(path) + ".tmp", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(store_before, contents_of(self.store_path))
        self.assertEqual(partials_before, self.partial_files())


# MARK: - R2 · a read-only state directory is exit 5 naming the cache it could not write (D5; U1 "Unwritable state")

class ReadOnlyStateDirectory(StatePool):
    """The state directory holds `leases.lock` and a store with `session-abc`'s lease on slot 1,
    no listing cache, and may not be written: every verb but `release` fetches a listing and fails
    writing `listing.json` first (U1 "That setup fails on `listing.json` first"); `release` marks
    the lease first, so it fails writing `leases.json`."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.lock_path.write_text("", encoding="utf-8")
        self.given_unwritable(self.state_dir)
        self.store_before = contents_of(self.store_path)

    def test_exits_5_naming_the_cache_and_leaves_the_store__for_acquire(self):
        """`acquire` that cannot write the cache is exit 5 naming `listing.json`, not a traceback with exit 1 (D5 "Every verb, for the store and the listing cache")"""
        result = self.acquire(OWNER)

        self.assertCannotWriteError(result, self.cache_path, self.store_before, [])

    def test_exits_5_naming_the_store_and_leaves_it__for_release(self):
        """`release` of the caller's lease is exit 5 naming `leases.json`: it marks the lease before it fetches, so the store is its first write (D5 "Every verb"; the mark comes first)"""
        result = self.release(OWNER)

        self.assertCannotWriteError(result, self.store_path, self.store_before, [])

    def test_exits_5_naming_the_cache_and_leaves_the_store__for_status_json(self):
        """`status --json` is exit 5 naming `listing.json` (D5 "Every verb")"""
        result = self.status("--json")

        self.assertCannotWriteError(result, self.cache_path, self.store_before, [])

    def test_exits_5_naming_the_cache_and_leaves_the_store__for_run(self):
        """`run -- <command>` is exit 5 naming `listing.json` — before the command starts, run's refusals are acquire's (D5; D13 "refusals are 2, 3, 4 and 5 as for `acquire`")"""
        result = self.robolease_run("--", *self.command)

        self.assertCannotWriteError(result, self.cache_path, self.store_before, [])

    def test_never_starts_the_command__for_run(self):
        """a run refused for unwritable state never starts its command — a command running without its device would fail in ways that blame the code under test (U1 "`run`'s command never starts")"""
        self.robolease_run("--", *self.command)

        self.assertFalse(self.marker.exists())


# MARK: - R2 · a directory at a partial file's path is exit 5 naming the file, not the partial (D5)

class PartialPathTaken(StatePool):
    """A writable state directory. `session-abc` holds slot 1 and `session-def` slot 2; slot 3 is
    free."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK),
                         lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK))
        self.store_before = contents_of(self.store_path)

    def given_directory_at_partial_of(self, path):
        partial = path.parent / (path.name + ".tmp")
        partial.mkdir(parents=True)
        return [partial.name]

    def test_exits_5_naming_the_store_and_printing_no_lease__for_acquire(self):
        """`acquire` that cannot write the store's partial file is exit 5 naming `leases.json` and prints no lease it did not record (U1 "`acquire` exits 5 naming `leases.json`"; D5 "never the partial file's name")"""
        partials = self.given_directory_at_partial_of(self.store_path)

        result = self.acquire(THIRD_OWNER)

        self.assertCannotWriteError(result, self.store_path, self.store_before, partials)
        self.assertEqual("", result.stdout)

    def test_exits_5_naming_the_store__for_release(self):
        """`release` that cannot mark its lease releasing is exit 5 naming `leases.json` (D5 "Every verb, for the store")"""
        partials = self.given_directory_at_partial_of(self.store_path)

        result = self.release(OWNER)

        self.assertCannotWriteError(result, self.store_path, self.store_before, partials)

    def test_exits_5_naming_the_store_and_never_starts_the_command__for_run(self):
        """a run whose grant cannot be recorded is exit 5 naming `leases.json`, and its command never starts — it would run on a device no lease protects (D5; D13 "Before the command starts ... 5")"""
        partials = self.given_directory_at_partial_of(self.store_path)

        result = self.robolease_run("--", *self.command)

        self.assertCannotWriteError(result, self.store_path, self.store_before, partials)
        self.assertFalse(self.marker.exists())

    def test_exits_5_naming_the_cache__for_status_json_when_the_caches_partial_path_is_taken(self):
        """`status --json` that cannot write the cache's partial file is exit 5 naming `listing.json` (D5 "for the store and the listing cache")"""
        partials = self.given_directory_at_partial_of(self.cache_path)

        result = self.status("--json")

        self.assertCannotWriteError(result, self.cache_path, self.store_before, partials)


if __name__ == "__main__":
    unittest.main()
