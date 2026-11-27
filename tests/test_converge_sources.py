"""What `robolease-admin converge` works from (D5): one read of the spec, one live listing never
taken from the cache, and the store; what it does when one of them is missing or unreadable; the
listing cache it leaves behind; and which stream says what.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`; a failed `simctl list` is retried with
no wait (the seam)."""
import json
import unittest

from tests.fake_xcrun import ids_in
from tests.lease_harness import (
    CLOCK, CREATE_LINE, OTHER_MODEL, LeaseTestCase, contents_of, device_id, lines_with, row, sim,
)

NOT_JSON = b"this is not JSON\n"


class ConvergeSources(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2; the live listing has only slot 1's device, so a plan has slot 2
    to create."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1))


# MARK: - R2 · no spec is exit 4; an unreadable spec or store is exit 5 (D5)

class NoSpec(ConvergeSources):

    def setUp(self):
        super().setUp()
        self.spec_path.unlink()

    def test_exits_4_naming_the_path_and_robolease_admin_init_with_no_simctl_call__with_no_spec_file(self):
        """no spec is exit 4 naming where it looked and how to make one — a converge with nothing declared must not guess a pool (D5; M1.2 as adapted)"""
        for args in ((), ("--apply",)):
            with self.subTest(args=args):
                result = self.converge(*args)

                self.assertEqual(4, result.returncode, result.stderr)
                self.assertIn(str(self.spec_path), result.stderr)
                self.assertIn("robolease-admin init", result.stderr)
                self.assertEqual([], self.fake.calls())

    def test_puts_the_no_spec_message_on_standard_error_and_not_standard_output__with_no_spec_file(self):
        """the no-spec message is on standard error only — a script reading the plan from standard output would read the error as a plan line (D5 "an exit-4 or exit-5 message to standard error")"""
        result = self.converge()

        self.assertIn(str(self.spec_path), result.stderr)
        self.assertNotIn(str(self.spec_path), result.stdout)


class UnreadableSources(ConvergeSources):

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_is_not_json(self):
        """a spec that is not JSON is exit 5 naming it — converging against a misread spec could delete pool devices (D5 "An unreadable spec … exit 5"; 001's D14)"""
        self.given_bytes(self.spec_path, NOT_JSON)
        before = contents_of(self.spec_path)

        result = self.converge()

        self.assertUnreadableStateError(result, self.spec_path, before)

    def test_exits_5_naming_the_spec_and_leaves_it__when_it_has_no_devices(self):
        """a spec with no `devices` list is exit 5 naming it — read as empty, it would declare no pool (U1 "or lacks `devices`: exit 5 naming the path")"""
        self.given_json(self.spec_path, {"schema": 1, "default_runtime": "iOS 27.2"})
        before = contents_of(self.spec_path)

        result = self.converge()

        self.assertUnreadableStateError(result, self.spec_path, before)

    def test_exits_5_naming_the_store_and_creates_nothing__for_apply_when_the_store_is_not_json(self):
        """an unreadable store is exit 5 before any create — without the leases, converge cannot know which device is held (D5 "An unreadable spec or store: 001's D14, exit 5")"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.converge("--apply")

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual([], self.changes())


# MARK: - R3 · one live listing, never the cache; none to be had is exit 4 (D5)

class UnfetchableListing(ConvergeSources):
    """A cache 10 seconds old that lacks slot 2's device: a converge that fell back to it would
    create `Example Sim 2`."""

    def setUp(self):
        super().setUp()
        self.given_cache([sim("Example Sim 1", 1)], CLOCK - 10)

    def test_exits_4_after_two_list_calls__for_a_dry_run_when_simctl_list_exits_non_zero_beside_a_fresh_cache(self):
        """a list that fails twice is exit 4 even with a fresh cache — a plan from the cache could name a device deleted since (D5 "after the one retry … gives a command with no cache: exit 4"; assumed Q5)"""
        self.fake.set_exit("list", 1)

        result = self.converge()

        self.assertEqual((4, 2), (result.returncode, self.list_calls()), result.stderr)
        self.assertNotEqual("", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_exits_4_creating_and_deleting_nothing__for_apply_when_simctl_list_exits_non_zero_beside_a_fresh_cache(self):
        """an apply with no live listing creates and deletes nothing — the cache's devices may no longer be the machine's (D5 "nothing created or deleted")"""
        self.fake.set_exit("list", 1)

        result = self.converge("--apply")

        self.assertEqual((4, []), (result.returncode, self.changes()), result.stderr)

    def test_exits_4_with_a_message_on_standard_error__for_apply_when_xcrun_is_not_installed_beside_a_fresh_cache(self):
        """no `xcrun` at all is exit 4 with a message — the maintainer must learn why nothing happened (U1 "or not installed … exit 4"; assumed Q5)"""
        self.fake.remove()

        result = self.converge("--apply")

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertNotEqual("", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class LiveListing(ConvergeSources):

    def test_names_the_row_the_live_listing_lacks_as_a_create_after_one_list_call__when_a_fresh_cache_lists_it(self):
        """a fresh cache that still lists slot 2's device is not used — converge would miss a device deleted under it (D5 "It never reads or reuses the listing cache"; assumed Q1)"""
        self.given_cache([sim("Example Sim 1", 1), sim("Example Sim 2", 2)], CLOCK - 10)

        result = self.converge()

        self.assertTrue(lines_with(result.stdout, "Example Sim 2", kind=CREATE_LINE), result.stdout)
        self.assertEqual(1, self.list_calls())

    def test_replaces_the_cache_with_the_fetched_listing_at_now__for_a_dry_run(self):
        """even a dry run caches what it fetched, stamped now — `acquire` reads that cache for 300 seconds (D5 "It replaces the listing cache with what it fetched")"""
        self.given_cache([sim("Example Sim 1", 1), sim("Example Sim 2", 2)], CLOCK - 1000)

        self.converge()

        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": self.fake.listing()}, self.cached())

    def test_exits_as_with_no_cache_and_replaces_it__when_listing_json_is_not_json(self):
        """an unreadable cache neither stops converge nor survives it — converge is how a broken cache gets mended (D5 "An unreadable `listing.json` does not stop converge, which replaces it")"""
        self.given_bytes(self.cache_path, NOT_JSON)

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(self.fake.listing(), self.cached()["listing"])

    def test_puts_the_plan_on_standard_output__for_a_dry_run(self):
        """plan lines go to standard output — a script piping the plan would see nothing (D5 "Plan lines … go to standard output"; assumed Q1)"""
        result = self.converge()

        self.assertTrue(lines_with(result.stdout, "Example Sim 2", kind=CREATE_LINE), result.stdout)
        self.assertNotIn("Example Sim 2", result.stderr)


# MARK: - R4 · after an apply that changed something, the cache is fetched again or removed (D5)

class CacheAfterApply(ConvergeSources):
    """Slot 1's name is on `<5>`, another model, shut down and in no lease; slot 2 is matched by
    `<2>`. An apply deletes `<5>` and creates slot 1."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 2", 2))

    def test_caches_the_created_device_and_not_the_deleted_one__after_an_apply_that_did_both(self):
        """the cache after an apply lists the new device and not the deleted one — `acquire` would otherwise grant a deleted simulator or miss the new one for 300 seconds (D5)"""
        self.converge("--apply")

        cached = self.cached()
        self.assertIsNotNone(cached)
        created = self.fake.ids_named("Example Sim 1")
        self.assertEqual(1, len(created), self.fake.listing())
        self.assertIn(created[0], ids_in(cached["listing"], "Example Sim 1"))
        self.assertNotIn(device_id(5), json.dumps(cached["listing"]))

    def test_leaves_no_cache_and_exits_0__when_the_list_after_the_apply_exits_non_zero(self):
        """a failed second fetch removes the cache and changes no exit status — a cache from before the apply would name the deleted device (D5 "it removes the cache file instead, and the exit status is unchanged")"""
        self.given_cache([sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 2", 2)], CLOCK - 1000)
        self.fake.set_exits("list", [0, 1])

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(self.cache_path.exists())


if __name__ == "__main__":
    unittest.main()
