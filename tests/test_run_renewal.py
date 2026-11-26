"""A run on a time limit renews its own leases while its command runs (D9): every third of the
limit it sets `renewed_at` to now on the leases it was granted, and on no other; a lease with pid
evidence is not renewed.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. The clock seam is unset: these rows are about real elapsed time, and the
renewal interval is the command's own third of `--ttl`. A run's command is `tests/run_probe.py`,
held running until the test lets it go."""
import unittest

from tests.lease_harness import OTHER_OWNER, STARTED, LeaseTestCase, lease, row, run_owner, sim


class RenewalPool(LeaseTestCase):

    def start_held_run(self, *run_options):
        """`run <run_options> -- <probe --wait>`, returned once the command has started."""
        probe = self.given_probe()
        process = self.start_robolease_run(*run_options, "--", *probe.command("--wait"))
        self.wait_until_started(probe)
        return process, probe

    def run_leases(self, process):
        return self.stored_leases_of(run_owner(process.pid))


class OneSlot(RenewalPool):
    """One slot on iOS 27.2, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))


class TwoSlots(RenewalPool):
    """Slots 1 and 2 on iOS 27.2, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


# MARK: - R11 · a time-limit run renews its own leases every third of the limit (D9)

class RenewsItsTimeLimit(TwoSlots):

    def test_moves_renewed_at_forward_on_both_leases__within_6_seconds_of_the_grant_for_ttl_6(self):
        """with `--ttl 6` each lease's `renewed_at` passes the grant's within the limit, so a live run is not reaped as expired (D9 "every third of the limit it sets `renewed_at` to now"; U1 "moves forward within 6 seconds of the grant")"""
        process, _probe = self.start_held_run("--devices", "2", "--ttl", "6")
        granted_at = self.run_leases(process)[0]["acquired_at"]

        renewed_in_time = self.true_before(
            lambda: all(entry["renewed_at"] > granted_at for entry in self.run_leases(process)), granted_at + 6)

        self.assertTrue(renewed_in_time, self.run_leases(process))
        self.assertEqual(2, len(self.run_leases(process)))

    def test_leaves_another_owners_lease_as_it_was__while_renewing_its_own(self):
        """renewal writes only the run's own slots (D9 "on the leases it was granted"; U1 "Renewal touches only the run's own slots")"""
        theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER)
        self.given_store(theirs)
        process, _probe = self.start_held_run("--ttl", "3")
        granted_at = self.run_leases(process)[0]["acquired_at"]

        self.wait_until(lambda: self.run_leases(process)[0]["renewed_at"] > granted_at, "the run's lease renewed")

        self.assertEqual([theirs], self.stored_leases_of(OTHER_OWNER))

    def test_leaves_no_lease_of_the_run__when_renewals_fall_due_during_a_slow_give_back(self):
        """a renewal never writes back a lease the give-back marked or removed: with `--ttl 3` and 1.5-second shutdowns, renewals fall due mid give-back (Hotspot "renewal (D9) racing the give-back"; D9 "while its command runs"). Declared guard: renewal runs only in the wait loop, before the give-back, so no single edit reddens it; it guards renewal moved to a timer or thread that keeps firing into the give-back"""
        self.fake.set_delay("shutdown", 1.5)

        result = self.robolease_run("--devices", "2", "--ttl", "3", "--", "sh", "-c", "exit 0")

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)


class RenewalKeepsOthersOut(OneSlot):

    def test_refuses_another_owners_acquire_with_exit_3__8_seconds_after_a_ttl_6_grant(self):
        """past the first limit, a renewed lease is still held: another owner cannot take the device from a live run (D9 "Without it D8's short default would drop a live run's leases"; U1 "another owner's `acquire` 8 seconds after the grant is still exit 3")"""
        process, _probe = self.start_held_run("--ttl", "6")
        granted_at = self.run_leases(process)[0]["acquired_at"]
        self.wait_for_clock(granted_at + 8)

        result = self.acquire(OTHER_OWNER)

        self.assertEqual(3, result.returncode, result.stderr)


class NoRenewalOnPidEvidence(OneSlot):

    def test_leaves_the_lease_as_granted__3_seconds_after_a_ttl_3_grant_with_pid_evidence(self):
        """a lease with pid evidence has no limit to renew: it stays as granted across three renewal intervals (D9 "A lease with pid evidence is not renewed"; U1 "A run with pid evidence writes no renewal")"""
        self.given_wrapper_start_readable(STARTED)
        process, _probe = self.start_held_run("--ttl", "3")
        granted = self.run_leases(process)
        self.wait_for_clock(granted[0]["acquired_at"] + 4)

        renewed_later = self.run_leases(process)

        self.assertEqual(granted, renewed_later)


if __name__ == "__main__":
    unittest.main()
