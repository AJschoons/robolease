"""A ticket stays only while its waiter keeps trying (D19). A waiter rewrites its `polled_at` on
every try; every command that opens the store drops a ticket whose `polled_at` is more than 30
seconds old, and what that ticket spoke for is grantable in the same command; a waiter that finds
its ticket gone puts it back, once, with its first `queued_at`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Rows about the 30-second age pin now with the clock seam; rows about a
live waiter's `polled_at` and `queued_at` run on the real clock, where a restamp would show.
Waiters try every 0.1 s (the wait-poll seam). A ticket the test writes has no waiter behind it."""
import signal
import time
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, QUICK_POLL, THIRD_OWNER, LeaseTestCase, lease, row, sim, ticket,
)


def aged(seconds):
    """A ticket for one iOS 27.2 device, queued long ago, last polled `seconds` before CLOCK."""
    return ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 100, polled_at=CLOCK - seconds)


class SpokenForSlot(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; session-def holds slot 1, slot 2 is free; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)


# MARK: - R7 · a ticket last polled more than 30 seconds ago is dropped by any command (D19)

class DeadTicketDropped(SpokenForSlot):

    def test_exits_3_keeping_the_ticket__for_a_bare_acquire_when_the_ticket_was_polled_30_seconds_ago(self):
        """30 seconds is not "more than 30": the ticket is live and still speaks for slot 2 (D19 "more than 30 seconds old"; U2 "A ticket whose `polled_at` is 30 seconds old is kept")"""
        self.given_store(self.held, waiters=[aged(30)])

        result = self.acquire(OWNER)

        self.assertEqual((3, [aged(30)]), (result.returncode, self.stored_tickets()), result.stderr)

    def test_grants_slot_2_and_drops_the_ticket__for_a_bare_acquire_when_the_ticket_was_polled_31_seconds_ago(self):
        """a ticket nobody polls must not block the pool: dropped, and its slot granted in the same command (D19 "drops a ticket whose `polled_at` is more than 30 seconds old"; U2 "31, dropped ... and the slot it spoke for is grantable in that same command")"""
        self.given_store(self.held, waiters=[aged(31)])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, []), (self.printed_lease(result)["slot"], self.stored_waiters()))

    def test_lists_no_waiter_and_drops_the_ticket__for_status_json_when_the_ticket_was_polled_31_seconds_ago(self):
        """`status` drops it too, so what it shows is the live queue (D19 "Every command that opens the store"; U2 "dropped by any verb's next command, `status` included")"""
        self.given_store(self.held, waiters=[aged(31)])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], []), (status.get("waiting"), self.stored_waiters()))

    def test_drops_the_ticket__for_release_by_an_owner_holding_nothing_when_the_ticket_was_polled_31_seconds_ago(self):
        """`release` opens the store with reaping, so it drops it even with nothing to give back (D19 "Every command that opens the store, under the lock and with reaping")"""
        self.given_store(self.held, waiters=[aged(31)])

        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_waiters()), result.stderr)

    def test_runs_the_command_on_slot_2_and_drops_the_ticket__for_a_bare_run_when_the_ticket_was_polled_31_seconds_ago(self):
        """a run is granted the dropped ticket's slot in the same command (D19; U2 "the slot it spoke for is grantable in that same command")"""
        self.given_store(self.held, waiters=[aged(31)])

        result = self.robolease_run("--", "sh", "-c", 'test "$ROBOLEASE_SLOTS" = 2')

        self.assertEqual((0, []), (result.returncode, self.stored_waiters()), result.stderr)


# MARK: - R7 · a waiter killed outright stops blocking once its ticket ages out (D19)

class KilledWaiter(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed; session-def holds it. A waiter, at CLOCK, joins the queue and is
    killed with `SIGKILL`; then session-def releases at CLOCK + 1."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1, clock=CLOCK))
        waiter = self.start_acquire(OWNER, "--wait", "30", env=self.env_at(CLOCK))
        self.wait_until_queued(waiter, OWNER)
        self.send(waiter, signal.SIGKILL)
        self.wait_for_exit(waiter)
        self.assertEqual(0, self.release(OTHER_OWNER, env=self.env_at(CLOCK + 1)).returncode)

    def test_exits_3__for_another_owners_acquire_30_seconds_after_the_killed_waiters_last_try(self):
        """a killed waiter cannot remove its ticket; for 30 seconds it still holds its place (D19 "more than 30 seconds old"; U2 "A waiter killed with `SIGKILL` stops blocking once its ticket ages out")"""
        result = self.acquire(THIRD_OWNER, env=self.env_at(CLOCK + 30))

        self.assertEqual(3, result.returncode, result.stderr)

    def test_grants_slot_1__for_another_owners_acquire_31_seconds_after_the_killed_waiters_last_try(self):
        """then its ticket ages out and the slot is granted (D19; U2 "stops blocking once its ticket ages out")"""
        result = self.acquire(THIRD_OWNER, env=self.env_at(CLOCK + 31))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


# MARK: - R7 · a live waiter keeps its ticket current and puts it back when it is gone (D19)

class LiveWaiter(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed; session-def holds it; the real clock. A waiter for it has joined
    the queue and tried again at least once a second later, so a `queued_at` stamped now would differ
    from its first."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1))
        self.waiter = self.start_acquire(OWNER, "--wait", "30")
        self.first = self.wait_until_queued(self.waiter, OWNER)

    def test_moves_polled_at_forward_keeping_queued_at__from_one_try_to_the_next(self):
        """`polled_at` is the evidence a waiter is there; `queued_at` is its place and does not move (D19 "A waiter rewrites its `polled_at` on every try"; U2 "A waiter's `polled_at` moves forward from one try to the next")"""
        later = self.wait_until_polled_after(OWNER, self.first["polled_at"])

        self.assertEqual(self.first["queued_at"], later["queued_at"])

    def test_writes_its_ticket_again_once_with_its_first_queued_at__when_the_ticket_is_removed_by_hand(self):
        """a waiter whose ticket vanished goes back to its place, not the back of the queue, and only once (D19 "puts it back with its first `queued_at`"; U2 "A waiter whose ticket was removed from the store by hand writes it again with its first `queued_at`"; hotspot "a re-added ticket must not duplicate")"""
        self.wait_until_polled_after(OWNER, self.first["queued_at"])

        self.edit_under_lock(self.store_path, lambda document: document.update(waiters=[]))

        back = self.wait_until_queued(self.waiter, OWNER)
        self.wait_until_polled_after(OWNER, back["polled_at"])
        self.assertEqual([self.first["queued_at"]], [entry["queued_at"] for entry in self.stored_tickets_of(OWNER)])


class SlowTry(LeaseTestCase):
    """Slot 1 on iOS 27.2, held by session-def; the real clock; the listing comes from the fake
    `xcrun` through the cache. A waiter has joined the queue; then the test makes the cache stale
    and blocks `simctl list`, so the waiter's next try hangs in its fetch, outside the lock."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1))
        self.listing = self.given_listing_file([sim("Example Sim 1", 1)])
        self.waiter = self.start_acquire(OWNER, "--wait", "30")
        self.first = self.wait_until_queued(self.waiter, OWNER)
        self.wait_until_polled_after(OWNER, self.first["queued_at"])
        self.fake.block("list")
        self.addCleanup(self.fake.release_block, "list")
        self.edit_under_lock(self.cache_path, lambda document: document.update(fetched_at=0))
        self.assertTrue(self.fake.wait_until_blocked("list", 30), "the waiter's next try never fetched")

    def test_puts_its_ticket_back_once_with_its_first_queued_at__after_a_try_that_outlived_the_30_seconds(self):
        """a live waiter whose one try ran past 30 seconds is dropped like a dead one; when the try ends it takes its place back, once (D19 "that is also what covers a live waiter whose one try ran longer than 30 seconds"; hotspot "D19 against a paused or slow waiter — a re-added ticket must not duplicate") (assumed Q1)"""
        dropped = self.robolease("status", "--json", "--spec", str(self.spec_path), "--listing", str(self.listing),
                                 env=self.env_at(int(time.time()) + 31))
        self.assertEqual(0, dropped.returncode, dropped.stderr)
        self.assertEqual([], self.stored_tickets_of(OWNER), "the slow waiter's ticket was not dropped")

        self.fake.release_block("list")

        back = self.wait_until_queued(self.waiter, OWNER)
        self.wait_until_polled_after(OWNER, back["polled_at"])
        self.assertEqual([self.first["queued_at"]], [entry["queued_at"] for entry in self.stored_tickets_of(OWNER)])


if __name__ == "__main__":
    unittest.main()
