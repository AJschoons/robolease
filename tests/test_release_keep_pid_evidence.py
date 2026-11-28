"""`robolease release --keep-pid-evidence` (D3; rows 11 to 14): of the leases `--owner` and
`--slot` choose, only those with time-limit evidence are given back; a chosen lease with pid
evidence stays held, unchanged, and its device is not shut down, whether or not that pid is alive.
Everything else `release` does is unchanged.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`. The live pid is this test's own
process, whose start time the fake `ps` gives as `STARTED`."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OWNER, STARTED, LeaseTestCase, device_id, lease, pid_evidence, row, sim,
)

KEEP = "--keep-pid-evidence"


class KeepPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed and booted, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.pid = self.given_live_owner(STARTED)


class HoldsBothKinds(KeepPool):
    """`session-abc` holds slot 1 with pid evidence and slot 2 with time-limit evidence."""

    def setUp(self):
        super().setUp()
        self.pid_lease = lease(1, "Example Sim 1", 1, owner=OWNER, evidence=pid_evidence(self.pid, STARTED),
                               clock=CLOCK)
        self.ttl_lease = lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK)
        self.given_store(self.pid_lease, self.ttl_lease)


# MARK: - D3 · only time-limit leases go back (rows 11, 14)

class KeepsPidEvidence(HoldsBothKinds):

    def test_gives_back_slot_2_shutting_it_down_and_keeps_slot_1__for_keep_pid_evidence(self):
        """slot 2's lease is gone with one shutdown, of <2>; slot 1's is as it was — a lease gotten by hand is what no later inherit could carry (D3; row 11)"""
        result = self.release(OWNER, KEEP)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.pid_lease], [device_id(2)]), (self.stored_leases(), self.shutdowns()))

    def test_gives_back_slot_2_without_a_shutdown_and_keeps_slot_1__with_no_shutdown(self):
        """with `--no-shutdown` slot 2's lease goes and nothing is shut down; slot 1's is as it was (D3 "Everything else `release` does is unchanged"; row 14)"""
        result = self.release(OWNER, KEEP, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.pid_lease], []), (self.stored_leases(), self.shutdowns()))

    def test_changes_nothing__for_keep_pid_evidence_with_slot_1(self):
        """`--slot 1` chooses only the pid-evidence lease, which is kept: the store as it was and no shutdown — `--slot` must not widen what is given back (D3; row 14)"""
        result = self.release(OWNER, KEEP, "--slot", "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.pid_lease, self.ttl_lease], []), (self.stored_leases(), self.shutdowns()))


# MARK: - D3 · a pid-evidence lease is kept whether or not its pid lives (rows 12, 13)

class HoldsOnlyPidEvidence(KeepPool):

    def assertKept(self, evidence):
        kept = lease(1, "Example Sim 1", 1, owner=OWNER, evidence=evidence, clock=CLOCK)
        self.given_store(kept)

        result = self.release(OWNER, KEEP)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([kept], []), (self.stored_leases(), self.shutdowns()))

    def test_keeps_the_lease_and_shuts_nothing_down__when_its_pid_lives(self):
        """the one pid-evidence lease stays as it was and <1> stays booted — the next session start inherits it (D3; row 12)"""
        self.assertKept(pid_evidence(self.pid, STARTED))

    def test_keeps_the_lease_and_shuts_nothing_down__when_its_pid_is_gone(self):
        """a gone pid is not read: the lease stays, and this `release` does not reap its own caller's lease (D3 "Whether that pid is alive is not read"; row 13)"""
        self.assertKept(pid_evidence(GONE_PID, STARTED))


if __name__ == "__main__":
    unittest.main()
