"""`robolease release` marks first (D11): the caller's leases are marked `releasing` and saved before
the listing is fetched, so a slow `simctl list` cannot leave a lease `held`. After the fetch,
in one lock, each lease the call marked that is still `releasing` is stamped `releasing_at` again,
then the store is tidied, and only the marked leases that remain are shut down. A lease the call
did not mark is never chosen. A mark more than 120 seconds old is an abandoned release: `status`
leaves it, and a finishing command finishes it (004-polish P3, P4; U2 example 9).

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`; `_ROBOLEASE_NOW_AFTER_FETCH` is the
clock `release` reads under the lock after its fetch. The listing cache is an hour old, so every
`release` without `--listing` fetches."""
import unittest

from tests.lease_harness import (
    AFTER_FETCH_CLOCK_SEAM, CLOCK, OTHER_OWNER, OWNER, LeaseTestCase, contents_of, device_id, lease,
    row, sim,
)

BLOCK_WAIT = 30
STALE = CLOCK - 3600
NOT_JSON = b"not json"


class MarkFirstPool(LeaseTestCase):
    """Slot 1, `Example Sim 1` on <1>, listed and booted; `session-abc` holds it, acquired a minute
    before CLOCK; the listing cache was fetched an hour before CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1")])
        self.devices = [sim("Example Sim 1", 1, state="Booted")]
        self.given_devices(*self.devices)
        self.given_cache(self.devices, fetched_at=STALE)
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.given_store(self.mine)

    def start_release_in_its_fetch(self, *args):
        """`session-abc`'s release, started and held inside its `simctl list`."""
        self.fake.block("list")
        process = self.start_release(OWNER, *args)
        self.addCleanup(self.fake.release_block, "list")
        self.assertTrue(self.fake.wait_until_blocked("list", BLOCK_WAIT), "no list call arrived")
        return process

    def finish(self, process, operation="list"):
        """Unblocks `operation` and returns the release's exit status once it has exited."""
        self.fake.release_block(operation)
        return self.wait_for_exit(process)


# MARK: - R1 · the caller's leases are marked `releasing` and saved before the fetch (D11 "marks the caller's leases `releasing`, and saves, before it fetches a listing"; U2 check 1)

class MarkBeforeFetch(MarkFirstPool):

    def test_stores_the_lease_releasing_since_now__while_the_list_call_is_blocked(self):
        """the lease reads `releasing` at CLOCK while `simctl list` has not answered — a session end cut off during a slow fetch would leave the lease `held` (D11; HE4; U2 check 1)"""
        self.start_release_in_its_fetch()

        stored = self.stored_lease_of(OWNER)
        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual(("releasing", CLOCK), (stored.get("state"), stored.get("releasing_at")))

    def test_exits_0_with_one_shutdown_and_the_lease_gone__once_the_list_call_is_unblocked(self):
        """unblocked, release exits 0, shuts <1> down once and removes the lease — marking first must not lose the release itself (D11; U2 check 1)"""
        process = self.start_release_in_its_fetch()

        code = self.finish(process)

        self.assertEqual((0, [device_id(1)], None), (code, self.shutdowns(), self.stored_lease_of(OWNER)))

    def test_exits_5_with_the_store_unchanged_and_no_list_call__when_the_cache_is_not_json(self):
        """an unreadable cache is still read first: exit 5, the lease still `held`, nothing fetched or shut down — the mark would otherwise be saved by a release that then fails (D11 "an unreadable cache is still exit 5 with nothing changed"; U2 check 1)"""
        self.given_bytes(self.cache_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.release(OWNER)

        self.assertEqual(5, result.returncode, result.stderr)
        self.assertEqual((before, "held", 0, []),
                         (contents_of(self.store_path), self.stored_lease_of(OWNER).get("state"),
                          self.list_calls(), self.shutdowns()))

    def test_exits_5_with_the_store_unchanged__when_the_supplied_listing_is_missing(self):
        """`--listing` naming a missing file is still exit 5 with the lease `held` and nothing shut down: a supplied listing is not a fetch, so it is read before the mark (D11 "Everything else about `release` stays: … the exit codes")"""
        before = contents_of(self.store_path)

        result = self.release(OWNER, "--listing", str(self.scratch / "missing-listing.json"))

        self.assertEqual(5, result.returncode, result.stderr)
        self.assertEqual((before, "held", []),
                         (contents_of(self.store_path), self.stored_lease_of(OWNER).get("state"),
                          self.shutdowns()))

    def test_removes_the_lease_before_the_fetch__for_no_shutdown(self):
        """`--no-shutdown` removes the chosen lease at the first lock, so the store holds none while `simctl list` is blocked (D11 "With `--no-shutdown` the chosen leases are removed at the first lock")"""
        self.start_release_in_its_fetch("--no-shutdown")

        self.assertIsNone(self.stored_lease_of(OWNER), self.stored_leases())


# MARK: - R2 · after the fetch the marked lease is stamped `releasing_at` again, before the tidy (D11 "is stamped `releasing_at` now, because a fetch can outlast the 120 seconds"; U2 check 1)

class RestampAfterFetch(MarkFirstPool):
    """The release is marked at CLOCK and reads CLOCK + 121 under the lock after its fetch: without
    the stamp its own tidy would drop the lease as abandoned (121 > 120)."""

    def after_fetch_env(self):
        return self.env(**{AFTER_FETCH_CLOCK_SEAM: str(CLOCK + 121)})

    def test_stores_releasing_at_the_after_fetch_clock__when_the_shutdown_starts(self):
        """when `simctl shutdown` starts the lease is still stored, `releasing` since CLOCK + 121 — the stamp must land before the first shutdown (D11; hotspot "the re-stamp must land before the first shutdown"; U2 check 1)"""
        self.fake.block("shutdown")
        self.start_robolease("release", "--owner", OWNER, "--spec", str(self.spec_path),
                             env=self.after_fetch_env())
        self.addCleanup(self.fake.release_block, "shutdown")
        self.assertTrue(self.fake.wait_until_blocked("shutdown", BLOCK_WAIT),
                        "no shutdown started: the lease was dropped after the fetch")

        stored = self.stored_lease_of(OWNER)
        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual(("releasing", CLOCK + 121), (stored.get("state"), stored.get("releasing_at")))

    def test_shuts_the_device_down_once_and_removes_the_lease__when_the_fetch_outlasts_120_seconds(self):
        """a fetch that ends 121 s after the mark still ends in one shutdown of <1> and no lease — the release would otherwise reap its own lease and leave the device booted (D11; U2 check 1)"""
        result = self.robolease("release", "--owner", OWNER, "--spec", str(self.spec_path),
                                env=self.after_fetch_env())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([device_id(1)], None), (self.shutdowns(), self.stored_lease_of(OWNER)))


# MARK: - R3 · only the marked leases that remain after the fetch are shut down (D11 "A marked lease that `tidy` or another command dropped is not shut down"; U2 check 1); a stalled mark is left by `status` and finished by a finishing command (004-polish P3, P4; U2 example 9)

class DroppedDuringFetch(MarkFirstPool):
    """`session-abc`'s release is held inside its `simctl list`, its lease marked at CLOCK, while
    another command runs at CLOCK + 121 with a listing file of its own: by then the mark is an
    abandoned release."""

    def setUp(self):
        super().setUp()
        self.listing_file = self.given_listing_file(self.devices)
        self.releasing = self.start_release_in_its_fetch()

    def later_env(self):
        return self.env_at(CLOCK + 121)

    def start_reap_held_in_its_shutdown(self):
        """`robolease-admin reap --listing` at CLOCK + 121, started with every shutdown held, and
        returned once it is inside its shutdown of <1>."""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")
        process = self.start_admin("reap", "--spec", str(self.spec_path), "--listing", str(self.listing_file),
                                   env=self.later_env())
        self.wait_until(lambda: self.shutdowns() == [device_id(1)], "reap's shutdown of <1> to start")
        return process

    def let_release_into_a_second_shutdown(self):
        """Lets the release's `simctl list` go and waits until a second shutdown of <1> has started."""
        self.fake.release_block("list")
        self.wait_until(lambda: len(self.shutdowns()) == 2, "the release's shutdown to start")

    def test_leaves_the_lease_releasing_since_the_mark__for_status_121_seconds_after_the_mark(self):
        """`status --listing` at CLOCK + 121 shuts nothing down and leaves the lease `releasing` since CLOCK — dropping it would leave <1> booted if the release never came back (004-polish P4; U2 example 9 "Another owner's `status --listing <file>` at T+121 leaves the lease")"""
        result = self.status("--listing", str(self.listing_file), env=self.later_env())

        stored = self.stored_lease_of(OWNER) or {}
        self.assertEqual((0, [], "releasing", CLOCK),
                         (result.returncode, self.shutdowns(), stored.get("state"), stored.get("releasing_at")),
                         result.stderr)

    def test_exits_0_with_one_shutdown_and_the_lease_gone__once_unblocked_after_status_left_the_lease(self):
        """unblocked after that `status`, the release finishes its own work: exit 0, <1> shut down once, the lease gone (U2 example 9 "the unblocked `release` exits 0 with one `shutdown` and the lease gone")"""
        self.status("--listing", str(self.listing_file), env=self.later_env())

        code = self.finish(self.releasing)

        self.assertEqual((0, [device_id(1)], None), (code, self.shutdowns(), self.stored_lease_of(OWNER)))

    def test_shuts_the_device_down_once_and_removes_the_lease__for_reap_121_seconds_after_the_mark(self):
        """`robolease-admin reap --listing` at CLOCK + 121 finishes the stalled release: exit 0, <1> shut down once, the lease gone (004-polish P3; U2 example 9 "the `reap` records one `shutdown` and removes the lease")"""
        result = self.reap("--listing", str(self.listing_file), env=self.later_env())

        self.assertEqual((0, [device_id(1)], None), (result.returncode, self.shutdowns(), self.stored_lease_of(OWNER)),
                         result.stderr)

    def test_exits_0_recording_no_further_shutdown__once_unblocked_after_reap_finished_the_release(self):
        """unblocked after that `reap`, the release exits 0 and shuts nothing more down — its marked lease is gone (D11 "A marked lease that `tidy` or another command dropped is not shut down"; U2 example 9 "the unblocked `release` exits 0 and records no further `shutdown`")"""
        self.reap("--listing", str(self.listing_file), env=self.later_env())

        code = self.finish(self.releasing)

        self.assertEqual((0, [device_id(1)]), (code, self.shutdowns()))

    def test_records_a_second_shutdown_with_the_lease_still_stored__when_unblocked_while_reap_is_in_its_shutdown(self):
        """unblocked while `reap` is still shutting <1> down, the release shuts <1> down a second time and the lease is still stored `releasing` — no one can be granted it meanwhile (004-polish P3 "may therefore shut the same device down a second time, while the lease is still stored"; U2 example 9)"""
        self.start_reap_held_in_its_shutdown()

        self.let_release_into_a_second_shutdown()

        stored = self.stored_lease_of(OWNER) or {}
        self.assertEqual(([device_id(1), device_id(1)], "releasing"), (self.shutdowns(), stored.get("state")),
                         self.stored_leases())

    def test_both_exit_0_and_the_lease_is_gone__once_both_shutdowns_are_let_go(self):
        """both shutdowns let go, the release and the reap each exit 0 and the lease is gone — one of them removes it (U2 example 9 "the lease is stored until one of them removes it, and both exit 0")"""
        reaping = self.start_reap_held_in_its_shutdown()
        self.let_release_into_a_second_shutdown()

        self.fake.release_block("shutdown")
        codes = (self.wait_for_exit(self.releasing), self.wait_for_exit(reaping))

        self.assertEqual(((0, 0), None), (codes, self.stored_lease_of(OWNER)))

    def test_leaves_the_new_holders_lease_held_and_records_no_further_shutdown__once_unblocked_after_another_owner_was_granted_the_slot(self):
        """`session-def`'s `acquire` at CLOCK + 121 finishes the stalled release (<1> shut down once) and is granted slot 1; the unblocked release neither shuts <1> down again nor touches that lease — a release must never stop a device under its new holder (D11 "A lease this call did not mark is never chosen"; hotspot "under a new holder"; 004-polish P3, P6)"""
        granted = self.acquire(OTHER_OWNER, "--listing", str(self.listing_file), env=self.later_env())
        self.assertEqual(0, granted.returncode, granted.stderr)

        code = self.finish(self.releasing)

        theirs = self.stored_lease_of(OTHER_OWNER)
        self.assertIsNotNone(theirs, self.stored_leases())
        self.assertEqual((0, [device_id(1)], 1, "held"),
                         (code, self.shutdowns(), theirs.get("slot"), theirs.get("state")))

    def test_shuts_nothing_down_and_leaves_the_releasing_lease__for_a_second_release_by_the_same_owner(self):
        """a second `release` by `session-abc` during the first's fetch exits 0, shuts nothing down and leaves the lease `releasing` since CLOCK — it did not mark it, so it may not choose it (D11 "A lease this call did not mark is never chosen"; hotspot "two `release` calls for one owner") (assumed Q5)"""
        result = self.release(OWNER, "--listing", str(self.listing_file))

        self.assertEqual(0, result.returncode, result.stderr)
        stored = self.stored_lease_of(OWNER)
        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual(([], "releasing", CLOCK), (self.shutdowns(), stored.get("state"), stored.get("releasing_at")))


class NewLeaseDuringFetch(LeaseTestCase):
    """Slots 1 and 2, `Example Sim 1` on <1> and `Example Sim 2` on <2>, both listed; `session-abc`
    holds slot 1; the cache is an hour old. `session-abc`'s release is held inside its fetch."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        devices = [sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2)]
        self.given_devices(*devices)
        self.given_cache(devices, fetched_at=STALE)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.listing_file = self.given_listing_file(devices)
        self.fake.block("list")
        self.releasing = self.start_release(OWNER)
        self.addCleanup(self.fake.release_block, "list")
        self.assertTrue(self.fake.wait_until_blocked("list", BLOCK_WAIT), "no list call arrived")

    def test_shuts_down_only_the_marked_device_and_keeps_the_new_lease__when_the_owner_is_granted_slot_2_during_the_fetch(self):
        """`session-abc` granted slot 2 while its release fetches: the release shuts down <1> only and slot 2 stays held — a release that re-chose after the fetch would take a lease granted after it started (D11 "A lease this call did not mark is never chosen")"""
        granted = self.acquire(OWNER, "--listing", str(self.listing_file))
        self.assertEqual(0, granted.returncode, granted.stderr)

        self.fake.release_block("list")
        code = self.wait_for_exit(self.releasing)

        self.assertEqual((0, [device_id(1)], [(2, "held")]),
                         (code, self.shutdowns(),
                          [(entry["slot"], entry["state"]) for entry in self.stored_leases_of(OWNER)]))


class VanishedAfterFetch(LeaseTestCase):
    """Slots 1 and 2; the hour-old cache lists `Example Sim 1` on <1> and `Example Sim 2` on <2>,
    but a fetch now lists only <2>. `session-abc` holds slot 1 on <1>."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_cache([sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2)], fetched_at=STALE)
        self.given_devices(sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))

    def test_removes_the_lease_and_shuts_nothing_down__when_the_fetch_no_longer_lists_its_device(self):
        """the caller's marked lease on a device the fetch no longer lists is dropped as vanished and not shut down — a shutdown of a device that is gone fails, and one now named by another row stops the wrong simulator (D11; hotspot "drops the caller's marked lease only as `vanished`"; HE7)"""
        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], None), (self.shutdowns(), self.stored_lease_of(OWNER)))


class NoSpec(LeaseTestCase):
    """No spec file; `session-abc`'s lease on <1> is in the store."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))

    def test_shuts_the_device_down_and_removes_the_lease_calling_no_list__with_no_spec(self):
        """with no spec, release still lists nothing and still gives back what the store records — D11 keeps that arm (Landmines "`release` with no spec skips the listing. D11 keeps that arm")"""
        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((0, [device_id(1)], None), (self.list_calls(), self.shutdowns(), self.stored_lease_of(OWNER)))


if __name__ == "__main__":
    unittest.main()
