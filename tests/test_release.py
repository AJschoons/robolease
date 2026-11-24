"""`robolease release`: the caller gives back its own lease, its device is shut down outside
the lock, and while that runs the slot reads `releasing` and is no one's to take.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`."""
import subprocess
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, device_id, lease, row, sim, slot_entry,
)

SHUTDOWN_WAIT = 30


class ReleasePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed, now = CLOCK. `session-abc` holds slot 1 on <1>,
    `session-def` holds slot 2 on <2>: nothing is free, and a release that removes too much
    shows."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine, self.theirs)


# MARK: - R27 · release removes the caller's own lease and shuts its device down, once (D12, D13; RL3, RL5, RL6)

class Release(ReleasePool):

    def test_removes_only_the_callers_lease_and_exits_0__for_release(self):
        """the caller's lease is gone and the other owner's stays — releasing someone else's device breaks their run (RL3; D12)"""
        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_shuts_the_callers_device_down_once__for_release(self):
        """one `simctl shutdown <device id>`, for the caller's device only — a booted simulator left behind eats the machine's memory (RL3)"""
        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_exits_0_with_the_lease_removed__when_the_shutdown_fails(self):
        """a failed shutdown changes neither the exit code nor the removal — the caller would retry a release that already happened (RL3)"""
        self.fake.set_exit("shutdown", 1)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_exits_0_with_the_lease_removed__when_the_shutdown_runs_past_its_limit(self):
        """a shutdown still running at its limit (1 s through the seam, 60 s in use) is left behind: exit 0, lease removed — a hung `simctl` would hang every release (RL3)"""
        self.given_shutdown_limit(1)
        self.fake.block("shutdown")
        process = self.start_release(OWNER)
        self.addCleanup(self.fake.release_block, "shutdown")

        try:
            process.communicate(timeout=SHUTDOWN_WAIT)
        except subprocess.TimeoutExpired:
            self.fail("release still running %d s after a 1 s shutdown limit" % SHUTDOWN_WAIT)

        self.assertEqual(0, process.returncode)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_removes_the_lease_without_a_shutdown__for_no_shutdown(self):
        """`--no-shutdown` removes the lease and leaves the device running — a caller handing a booted simulator on would see it stopped (RL6)"""
        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.theirs], []), (self.stored_leases(), self.shutdowns()))

    def test_exits_0_removing_and_shutting_down_nothing__when_the_caller_holds_nothing(self):
        """a release with nothing held is a quiet success — cleanup scripts run release unconditionally (RL5)"""
        result = self.release(THIRD_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine, self.theirs], []), (self.stored_leases(), self.shutdowns()))

    def test_exits_0_removing_and_shutting_down_nothing__for_a_slot_the_caller_does_not_hold(self):
        """`--slot 2`, held by another owner, removes nothing and stops nothing — a slot number must not reach past the owner check (D12)"""
        result = self.release(OWNER, "--slot", "2")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine, self.theirs], []), (self.stored_leases(), self.shutdowns()))

    def test_removes_the_lease_and_shuts_its_device_down__for_the_slot_the_caller_holds(self):
        """`--slot 1`, the caller's own, releases it as a bare release does (D12)"""
        result = self.release(OWNER, "--slot", "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.theirs], [device_id(1)]), (self.stored_leases(), self.shutdowns()))

    def test_removes_the_lease_and_shuts_its_device_down_and_exits_0__when_the_listing_fails(self):
        """with the pool unknown the caller's lease is still removed and its recorded device shut down — a listing outage would strand every lease"""
        self.fake.set_exit("list", 1)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.theirs], [device_id(1)]), (self.stored_leases(), self.shutdowns()))

    def test_exits_0__while_standard_input_is_an_open_pipe_sending_nothing(self):
        """release never reads standard input — a harness that leaves stdin open would hang it (LS2)"""
        code, _out = self.run_with_open_stdin("release", "--owner", OWNER, "--spec", str(self.spec_path))

        self.assertEqual(0, code)
        self.assertEqual([self.theirs], self.stored_leases())


# MARK: - R27 · the owner is required; there is no force and no device id (D3, D12; RL1, RL2, RL4, RL8)

class ReleaseOwner(ReleasePool):

    def test_exits_2_and_changes_nothing__when_no_owner_is_named(self):
        """no `--owner` and no `ROBOLEASE_OWNER` is a usage error — a release by nobody must not pick a lease (RL1; D3)"""
        before = self.store_snapshot()

        result = self.robolease("release", "--spec", str(self.spec_path))

        self.assertEqual(2, result.returncode)
        self.assertEqual((before, []), (self.store_snapshot(), self.shutdowns()))

    def test_removes_the_environment_owners_lease__when_no_owner_flag_is_given(self):
        """`ROBOLEASE_OWNER` names the caller as for acquire — a hook that exports it would release nothing (D3)"""
        result = self.robolease("release", "--spec", str(self.spec_path),
                                env=self.env(ROBOLEASE_OWNER=OWNER))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_exits_2_and_changes_nothing__for_force_or_a_device_id(self):
        """`--force` and `--udid` do not exist in `robolease` — another owner's device could be released and shut down (D12; RL2, RL4, RL8)"""
        before = self.store_snapshot()
        for args in (("--force",), ("--udid", device_id(2)), ("--udid", device_id(2), "--force")):
            with self.subTest(args=args):
                result = self.release(OWNER, *args)

                self.assertEqual(2, result.returncode)
                self.assertEqual((before, []), (self.store_snapshot(), self.shutdowns()))


# MARK: - R28 · while the shutdown runs the slot is `releasing`: stored, shown, and no one's to take (D13; RL7) — cause G

class ReleaseInProgress(ReleasePool):
    """`session-abc`'s release is held inside its `simctl shutdown` of <1>."""

    def setUp(self):
        super().setUp()
        self.fake.block("shutdown")
        self.releasing = self.start_release(OWNER)
        self.addCleanup(self.fake.release_block, "shutdown")
        self.assertTrue(self.fake.wait_until_blocked("shutdown", SHUTDOWN_WAIT), "no shutdown call arrived")

    def test_stores_the_lease_as_releasing_since_now__while_its_shutdown_runs(self):
        """the lease is marked `releasing` at now and saved before the shutdown starts — a killed release could not be told from a held lease (D13)"""
        stored = self.stored_lease_of(OWNER)

        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual((1, device_id(1), "releasing", CLOCK),
                         (stored.get("slot"), stored.get("device_id"), stored.get("state"),
                          stored.get("releasing_at")))

    def test_exits_3_for_another_owners_acquire__while_the_shutdown_runs(self):
        """the slot being shut down is not free — the next owner would be handed a simulator that stops under it (RL7, cause G)"""
        result = self.acquire(THIRD_OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertIsNone(self.stored_lease_of(THIRD_OWNER))

    def test_shows_the_slot_releasing_with_its_owner__while_the_shutdown_runs(self):
        """status answers during the shutdown and shows slot 1 `releasing` by its owner — the lock held through a 60 s shutdown would stall every command (D13)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        entry = slot_entry(status, 1)
        self.assertEqual(("releasing", OWNER), (entry.get("state"), entry.get("owner")))


if __name__ == "__main__":
    unittest.main()
