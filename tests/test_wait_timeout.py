"""Waiting that ends without a grant (D16, D11; RW9): a waiter not granted within SECONDS exits 3
with the seconds it waited on standard error, its ticket gone and nothing leased; its wait is
measured on a clock that moves, even when the clock seam pins now; and a waiter whose request
becomes one the pool can never meet leaves the queue with exit 3.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Waiters try every 0.1 s (the wait-poll seam)."""
import json
import time
import unittest

from tests.fake_xcrun import simctl_listing
from tests.lease_harness import (
    CLOCK, QUICK_POLL, OWNER, LeaseTestCase, lease, lines_naming, row, run_owner, sim,
)

ABOUT_ONE_SECOND_AT_MOST = 5
ABOUT_TWO_SECONDS_AT_MOST = 6
PINNED_CLOCK_WAIT_LIMIT = 10


class SlotFourHeld(LeaseTestCase):
    """One slot, 4, on iOS 27.2, listed and held by session-def, on the real clock: the only `1`
    standard error can carry is the seconds waited."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(4, "Example Sim 4")])
        self.given_devices(sim("Example Sim 4", 4))
        self.held = lease(4, "Example Sim 4", 4)
        self.given_store(self.held)


# MARK: - R5 · a waiter not granted within SECONDS exits 3, saying how long it waited (D16; RW9)

class WaitTimesOut(SlotFourHeld):

    def test_exits_3_after_1_to_5_seconds_naming_1_second_on_standard_error__for_acquire_wait_1_on_a_full_pool(self):
        """the wait ends once its seconds have passed, and says how long it was (U2 "exit 3 after about one second, the seconds waited on standard error"; RW9) (assumed Q2)"""
        started = time.monotonic()

        result = self.acquire(OWNER, "--wait", "1")

        seconds = time.monotonic() - started
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(1 <= seconds < ABOUT_ONE_SECOND_AT_MOST, "%.2f s" % seconds)
        self.assertNotEqual([], lines_naming(result.stderr, 1), result.stderr)

    def test_leaves_no_ticket_and_no_new_lease__after_acquire_wait_1_times_out(self):
        """a timed-out waiter removes its own ticket and takes nothing (D16 "its ticket is gone"; D19 "timed out ... a waiter removes its own ticket"; U2 "no ticket and no new lease")"""
        result = self.acquire(OWNER, "--wait", "1")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))

    def test_exits_3_starting_nothing_and_leaving_no_ticket_or_lease__for_run_wait_1_on_a_full_pool(self):
        """a run that times out never starts its command (U2 "`run --wait 1 -- <command>`: the same, and the command never starts")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--wait", "1", "--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))


# MARK: - R5 · the wait is measured on a clock that moves (D16)

class WaitWithThePinnedClock(LeaseTestCase):
    """Slot 1 held by session-def; now pinned to CLOCK for every command (the clock seam)."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1, clock=CLOCK))

    def test_exits_3_within_10_seconds__for_acquire_wait_1_with_now_pinned(self):
        """a wait measured on the pinned now would never end; it is measured on a moving clock (Landmines "A wait measured on it never ends; measure elapsed waiting on a clock that moves")"""
        waiter = self.start_acquire(OWNER, "--wait", "1")

        code = self.wait_for_exit(waiter, timeout=PINNED_CLOCK_WAIT_LIMIT)

        self.assertEqual(3, code, self.output_of(waiter)[1])


# MARK: - R5 · a waiter whose request becomes impossible leaves the queue with exit 3 (D11)

class RequestBecomesImpossible(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both held by session-def; the listing is a file given by
    `--listing`, which lists both devices until the test replaces it."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.listing = self.given_listing_file([sim("Example Sim 1", 1), sim("Example Sim 2", 2)])
        self.given_store(lease(1, "Example Sim 1", 1), lease(2, "Example Sim 2", 2))

    def test_exits_3_leaving_no_ticket_and_starting_nothing__when_slot_2s_device_leaves_the_listing_mid_wait(self):
        """with one device left the pool can never give two; the waiter must not hold its place for the rest of a 30 s wait (D11 "Checked on every try, so a waiter whose request becomes impossible leaves the queue with exit 3") (assumed Q1)"""
        command, marker = self.given_never_started_command()
        process = self.start_robolease_run("--devices", "2", "--wait", "30", "--listing", str(self.listing),
                                           "--", *command)
        self.wait_until_queued(process, run_owner(process.pid))

        self.replace_listing_file(self.listing, [sim("Example Sim 1", 1)])

        self.assertEqual(3, self.wait_for_exit(process))
        self.assertEqual((False, []), (marker.exists(), self.stored_tickets()))



# MARK: - R5 · a waiter whose listing came on standard input waits on that listing (D16)

class WaitOnTheSuppliedListing(SlotFourHeld):

    def test_exits_3_after_2_to_6_seconds_leaving_no_ticket__for_acquire_wait_2_with_the_listing_on_standard_input(self):
        """standard input is read once, and every later try waits on the same listing rather than finding it empty (D16 "tries again about once a second until it is granted or SECONDS have passed ... Only exhaustion waits")"""
        started = time.monotonic()

        result = self.robolease_with_input(json.dumps(simctl_listing([sim("Example Sim 4", 4)])), "acquire",
                                           "--owner", OWNER, "--spec", str(self.spec_path), "--wait", "2",
                                           "--listing", "-")

        seconds = time.monotonic() - started
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(2 <= seconds < ABOUT_TWO_SECONDS_AT_MOST, "%.2f s" % seconds)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))

if __name__ == "__main__":
    unittest.main()
