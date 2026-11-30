"""The maintainer's verbs on an on-request slot (robolease-019 D8, D10; rows 38 to 40): `reserve`,
`release --force` and reaping treat it as any simulator slot; `converge` plans its create; `init`
never writes the key.

Every command runs as `bin/robolease-admin` and `bin/robolease` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, CREATE_LINE, GONE_PID, OWNER, LeaseTestCase, OnRequestPool, device_id, lease, lines_with, pid_evidence,
    sim,
)


class AdminPool(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_on_request_pool()


# MARK: - Row 38 · reserve, release --force and reap (D8)

class AsAnySimulatorSlot(AdminPool):
    """Declared guards where they pass at the base, which ignores the key: each protects against
    a maintainer's verb that skips or mishandles an on-request row."""

    def test_shows_slot_13_reserved__after_reserve_slot_13(self):
        """an on-request slot can be reserved like any slot (D8; row 38)"""
        self.given_store(lease(12, "Example Sim 12", 12, owner=OWNER, clock=CLOCK))

        result = self.reserve(13)

        _, report = self.status_json()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("reserved", next(entry["state"] for entry in report["slots"] if entry["slot"] == 13))

    def test_takes_slot_12_back_and_shuts_its_device_down__for_release_force_slot_12(self):
        """the lease is taken back and the device shut down, as for an ordinary slot (D8; row 38)"""
        self.given_store(lease(12, "Example Sim 12", 12, owner=OWNER, clock=CLOCK))

        result = self.force_release(12)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], [device_id(12)]), (self.stored_leases(), self.shutdowns()))

    def test_reaps_slot_12_owner_gone__for_reap_after_its_owners_pid_is_gone(self):
        """a gone owner's on-request lease is reaped `owner-gone` (D8; row 38)"""
        self.given_store(lease(12, "Example Sim 12", 12, owner=OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "12", "owner-gone"), result.stdout)
        self.assertEqual([], self.stored_leases())


# MARK: - Rows 39, 40 · converge and init (D10)

class ConvergeAndInit(AdminPool):

    def test_plans_the_create_of_example_sim_12__for_converge_when_its_device_is_not_listed(self):
        """Declared guard where it passes at the base: an on-request row is created when missing, as any row (D10; row 39)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 13", 13))

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "Example Sim 12", kind=CREATE_LINE), result.stdout)

    def test_writes_no_row_with_on_request__for_init_prefix_example_sim(self):
        """Declared guard where it passes at the base: `init` never writes the key, so an adopted pool is ordinary (D10 "`init` never writes the key"; row 40)"""
        self.spec_path.unlink()

        result = self.init("--prefix", "Example Sim")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2, 12, 13], [entry["slot"] for entry in self.written_rows()])
        self.assertEqual([], [entry for entry in self.written_rows() if "on_request" in entry])


if __name__ == "__main__":
    unittest.main()
