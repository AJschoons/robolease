"""First come, first served (D18; RW10). The queue is ordered by `queued_at`, then `ticket`. A
request is granted only when it can be met in full from free slots whose runtime matches no ticket
ahead of it; a command with no ticket is behind every ticket; a holder's renewal is never refused.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with now pinned by the clock seam (to CLOCK unless a test pins one
command elsewhere), so a ticket the test writes stays live and a waiter's `queued_at` is known.
Waiters try every 0.1 s (the wait-poll seam). A ticket the test writes has no waiter behind it."""
import unittest

from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, QUICK_POLL, THIRD_OWNER, LeaseTestCase, lease, lines_naming, row, run_owner, sim,
    ticket,
)

LOWEST_TICKET = "-"
HIGHEST_TICKET = "z" * 64


class QueuedPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2 and slot 3 on iOS 26.5, all listed; session-def holds slot 1; now =
    CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, runtime="iOS 26.5"))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)
        self.ahead = ticket("4242-1a2b3c", "run-4242", runtime="iOS 27.2", queued_at=CLOCK - 5, polled_at=CLOCK)


# MARK: - R6 · a command with no ticket is behind every ticket for its runtime (D18)

class NoBarging(QueuedPool):

    def test_exits_3_leaving_the_leases__for_a_bare_acquire_when_a_ticket_wants_ios_27_2_and_slot_2_is_free(self):
        """the free 27.2 slot is spoken for by the ticket ahead; taking it would pass a waiter (D18 "A command with no ticket is behind every ticket"; U2 "`acquire` without `--wait` for 27.2 is exit 3 ... the store's leases unchanged")"""
        self.given_store(self.held, waiters=[self.ahead])

        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([self.held], [self.ahead]), (self.stored_leases(), self.stored_tickets()))

    def test_grants_slot_3__for_acquire_runtime_ios_26_5_when_a_ticket_wants_ios_27_2(self):
        """a waiter for one runtime does not block a request for another (D18 "free slots whose runtime matches no ticket ahead of it"; U2 "The same `acquire` for `iOS 26.5` ... is granted")"""
        self.given_store(self.held, waiters=[self.ahead])

        result = self.acquire(OWNER, "--runtime", "iOS 26.5")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(3, self.printed_lease(result)["slot"])

    def test_exits_3_starting_nothing__for_a_bare_run_when_a_ticket_wants_ios_27_2_and_slot_2_is_free(self):
        """a run with no ticket stands behind the queue as `acquire` does (D18 "A command with no ticket is behind every ticket"; U2 "not granted to a later request for the same runtime")"""
        self.given_store(self.held, waiters=[self.ahead])
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--", *command)

        self.assertEqual((3, False, []), (result.returncode, marker.exists(), self.stored_run_leases()), result.stderr)

    def test_renews_slot_1__for_its_holders_bare_acquire_when_a_ticket_wants_ios_27_2(self):
        """a renewal takes no free slot, so the queue never refuses it (D18 "A holder's renewal (001's D7) takes no free slot and is never refused by the queue"; U2 "A holder of a 27.2 lease running a bare `acquire` is renewed, exit 0")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), waiters=[self.ahead])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, CLOCK), (self.printed_lease(result)["slot"], self.printed_lease(result)["renewed_at"]))

    def test_exits_3_keeping_its_lease_on_slot_3__for_a_holders_move_to_ios_27_2_when_a_ticket_wants_it(self):
        """a runtime move (001's D8) takes a free slot, so it waits its turn like any request and keeps what it held (D18; 001's D8 "keeps that lease unless a slot on the asked runtime is granted"; U2 "A holder's runtime move ... into a spoken-for slot is exit 3 with its old lease kept")"""
        mine = lease(3, "Example Sim 3", 3, owner=OWNER, runtime="iOS 26.5", clock=CLOCK)
        self.given_store(self.held, mine, waiters=[self.ahead])

        result = self.acquire(OWNER, "--runtime", "iOS 27.2")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([mine], self.stored_leases_of(OWNER))


class NoBargingCount(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; session-def holds slot 1; three live tickets want iOS 27.2;
    now = CLOCK. No slot is numbered 3, so a `3` on standard error is the count."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1, clock=CLOCK), waiters=[
            ticket("a", "waiter-a", queued_at=CLOCK - 9), ticket("b", "waiter-b", queued_at=CLOCK - 8),
            ticket("c", "waiter-c", queued_at=CLOCK - 7)])

    def test_names_3_tickets_ahead_on_standard_error__for_a_bare_acquire_refused_while_slot_2_is_free(self):
        """"exit 3 with a slot free" needs its cause: how many wait ahead (D18 "its message carries the number of tickets ahead of it"; U2 "the count of waiters ahead on standard error")"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertNotEqual([], lines_naming(result.stderr, 3), result.stderr)


# MARK: - R6 · a waiter for N takes nothing until N are free, and holds what is free for its turn (D18, D10)

class TwoDeviceTicket(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; session-def holds slot 1, slot 2 is free; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)
        self.for_two = ticket("4242-1a2b3c", "run-4242", devices=2, queued_at=CLOCK - 5)

    def test_takes_no_slot_and_starts_nothing__while_run_devices_2_wait_30_waits_with_one_slot_free(self):
        """all or none: one free slot is not half a grant (D10 "Fewer than N free: no lease is recorded"; U2 "A waiter for two devices with one slot free takes nothing")"""
        self.given_store(self.held)
        probe = self.given_probe()

        process = self.start_robolease_run("--devices", "2", "--wait", "30", "--", *probe.command("--wait"))

        self.wait_until_queued(process, run_owner(process.pid))
        self.assertEqual((False, [self.held]), (probe.has_started(), self.stored_leases()))

    def test_exits_3_leaving_slot_2_free__for_a_bare_acquire_behind_a_two_device_ticket(self):
        """the one free slot is kept for the waiter ahead, or it would never see two free (U2 "that slot is not granted to a later request for the same runtime ... without `--wait`")"""
        self.given_store(self.held, waiters=[self.for_two])

        result = self.acquire(OWNER)

        self.assertEqual((3, [self.held]), (result.returncode, self.stored_leases()), result.stderr)

    def test_times_out_with_exit_3_leaving_slot_2_free__for_acquire_wait_1_behind_a_two_device_ticket(self):
        """a later waiter queues behind it and does not pass it either (U2 "that slot is not granted to a later request for the same runtime, with ... `--wait`")"""
        self.given_store(self.held, waiters=[self.for_two])

        result = self.acquire(OWNER, "--wait", "1")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([self.held], [self.for_two]), (self.stored_leases(), self.stored_tickets()))


# MARK: - R6 · the queue is ordered by queued_at, then ticket (D18; RW10)

class QueueOrder(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed; session-def holds it. Each command runs with now pinned to the
    second it is given."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def test_grants_the_earlier_waiter_and_keeps_the_later_one_waiting__when_one_slot_frees(self):
        """first come, first served: the waiter queued at CLOCK gets the slot, the one queued at CLOCK + 1 still waits (D18 "ordered by `queued_at`"; RW10; U2 "the one with the earlier `queued_at` is granted and the other still waits")"""
        self.given_store(lease(1, "Example Sim 1", 1, clock=CLOCK))
        earlier = self.start_acquire(OWNER, "--wait", "30", env=self.env_at(CLOCK))
        self.wait_until_queued(earlier, OWNER)
        later = self.start_acquire(THIRD_OWNER, "--wait", "30", env=self.env_at(CLOCK + 1))
        self.wait_until_queued(later, THIRD_OWNER)

        self.assertEqual(0, self.release(OTHER_OWNER, env=self.env_at(CLOCK + 1)).returncode)

        self.assertEqual(0, self.wait_for_exit(earlier), self.output_of(earlier)[1])
        self.assertEqual((None, 1, [], 1),
                         (later.poll(), self.stored_lease_of(OWNER)["slot"], self.stored_leases_of(THIRD_OWNER),
                          len(self.stored_tickets_of(THIRD_OWNER))))


class EqualQueuedAt(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed; session-def holds slot 1, slot 2 is free; now = CLOCK for
    every command, so a waiter's `queued_at` equals that of a ticket written at CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)

    def test_times_out_with_exit_3_leaving_slot_2_free__for_acquire_wait_2_behind_ticket_dash_queued_at_the_same_second(self):
        """at equal `queued_at` the lower ticket goes first; `-` is below any other ticket (D18 "then `ticket`"; U2 "Equal `queued_at`: the lower `ticket`") (assumed Q3)"""
        lowest = ticket(LOWEST_TICKET, "waiter-a", queued_at=CLOCK, polled_at=CLOCK)
        self.given_store(self.held, waiters=[lowest])

        result = self.acquire(OWNER, "--wait", "2")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([self.held], [lowest]), (self.stored_leases(), self.stored_tickets()))

    def test_grants_slot_2__for_acquire_wait_10_queued_at_the_same_second_as_ticket_z64(self):
        """at equal `queued_at` the waiter's own ticket is below 64 `z`s, so it is ahead and granted; the other ticket stays (D18 "then `ticket`"; U2 "Equal `queued_at`: the lower `ticket`") (assumed Q3)"""
        highest = ticket(HIGHEST_TICKET, "waiter-a", queued_at=CLOCK, polled_at=CLOCK)
        self.given_store(self.held, waiters=[highest])

        result = self.acquire(OWNER, "--wait", "10")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, [highest]), (self.printed_lease(result)["slot"], self.stored_tickets()))


if __name__ == "__main__":
    unittest.main()
