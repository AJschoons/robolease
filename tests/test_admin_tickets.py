"""The queue the new admin verbs save (D16; 002's D19): `release --force` and `reap` drop the
tickets unpolled for more than 30 seconds, and every save keeps the live ones.

`converge`'s own row is in `test_converge_store`.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import CLOCK, OTHER_OWNER, OWNER, LeaseTestCase, lease, row, sim, ticket


# MARK: - R16 · a save keeps the live ticket and drops the one unpolled for 31 seconds (D16)

class AdminVerbsKeepLiveTickets(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed; `session-abc` holds slot 1 and `session-def` slot 2,
    both alive. The queue holds a ticket polled now and one last polled 31 seconds ago."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.live = ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 100, polled_at=CLOCK)
        self.stale = ticket("4343-1a2b3c", "run-4343", queued_at=CLOCK - 90, polled_at=CLOCK - 31)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK),
                         lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK),
                         waiters=[self.live, self.stale])

    def test_keeps_the_live_ticket_and_drops_the_stale_one__for_force_release(self):
        """force release's saves keep `waiters` and drop only the ticket unpolled for more than 30 s — losing a live one sends its waiter to the back of the queue (D16 "every save keeps `waiters`"; 002's D19)"""
        self.force_release(2)

        self.assertEqual([self.live], self.stored_tickets())

    def test_keeps_the_live_ticket_and_drops_the_stale_one__for_reap(self):
        """reap drops the stale ticket and saves even with no lease to reap — a dead waiter's ticket would hold up every waiter behind it (D16 "reaps and drops tickets unpolled for 30 seconds"; U3 "Tickets … for `reap`")"""
        self.reap()

        self.assertEqual([self.live], self.stored_tickets())


if __name__ == "__main__":
    unittest.main()
