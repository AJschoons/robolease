"""The store `robolease-admin converge` saves (D5, D16): every mode saves its reap and its ticket
drop as `status` does, and a save keeps the live tickets.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import CLOCK, GONE_PID, OTHER_OWNER, LeaseTestCase, lease, pid_evidence, row, sim, ticket


class ConvergeSaves(LeaseTestCase):
    """Each test declares its own rows on iOS 27.2; only slot 1's device `<1>` is listed."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)

    # MARK: - R15 · converge saves its reap and ticket drop, and keeps live tickets (D5, D16)

    def test_removes_a_gone_owners_lease_from_the_store__for_a_dry_run(self):
        """even a dry run saves its reap — a dead session's lease would otherwise outlive every converge (D5 "Every mode saves its reap and ticket drop as `status` does")"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_keeps_the_live_ticket_and_drops_the_one_unpolled_for_31_seconds__for_apply(self):
        """apply's save drops only the ticket unpolled for more than 30 seconds — losing a live one sends its waiter to the back of the queue (D16; 002's D19)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1))
        live = ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 100, polled_at=CLOCK)
        stale = ticket("4343-1a2b3c", "run-4343", queued_at=CLOCK - 90, polled_at=CLOCK - 31)
        self.given_store(waiters=[live, stale])

        self.converge("--apply")

        self.assertEqual([live], self.stored_tickets())


if __name__ == "__main__":
    unittest.main()
