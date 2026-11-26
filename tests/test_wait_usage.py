"""`--wait SECONDS` on `acquire` and `run` (D16): a whole number of 1 or more, else exit 2; without
it a full pool is exit 3 at once and no ticket is written. And what never waits (D11, D16, D21): no
spec, an unreadable store, a default runtime no device carries, a request the pool can never meet,
and a bare request whose default runtime is outside the runtime form each end at once with no
ticket.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. "At once" is under 5 seconds against a `--wait` of 10: a request that
waited would take 10."""
import time
import unittest

from tests.lease_harness import (
    CLOCK, OWNER, QUICK_POLL, LeaseTestCase, contents_of, lease, row, sim,
)

AT_ONCE_SECONDS = 5
OUT_OF_FORM_DEFAULT = "iOS 27.2 (beta)"


class FullPool(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed and held by session-def; now = CLOCK; a waiter would try every
    0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.held = lease(1, "Example Sim 1", 1, clock=CLOCK)
        self.given_store(self.held)

    def assertNothingQueuedOrLeased(self):
        """The store holds session-def's lease as given and no ticket."""
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def timed(self, *args):
        """(result, seconds it took) of `robolease <args>`."""
        started = time.monotonic()
        result = self.robolease(*args)
        return result, time.monotonic() - started


# MARK: - R1 · --wait is a whole number of 1 or more, else exit 2 (D16)

class WaitFlagRefused(FullPool):

    def test_exits_2_queuing_nothing__for_acquire_wait_0(self):
        """`--wait 0` is a usage error, not "do not wait" — a 0 read as a wait would queue for nothing (D16 "a whole number of 1 or more")"""
        result = self.acquire(OWNER, "--wait", "0")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_nothing__for_acquire_wait_minus_1(self):
        """a negative wait is a usage error (D16 "a whole number of 1 or more"; U2 "`--wait -1` ... exit 2")"""
        result = self.acquire(OWNER, "--wait", "-1")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_nothing__for_acquire_wait_abc(self):
        """a wait that is not a number is a usage error (U2 "`--wait abc` are exit 2 on both verbs")"""
        result = self.acquire(OWNER, "--wait", "abc")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_nothing__for_acquire_wait_1_5(self):
        """a fractional wait is a usage error — seconds are whole (D16 "a whole number")"""
        result = self.acquire(OWNER, "--wait", "1.5")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_and_starting_nothing__for_run_wait_0(self):
        """`run --wait 0` is refused before anything is leased or started (D16; D13 "run's own refusals are 2")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--wait", "0", "--", *command)

        self.assertEqual((2, False), (result.returncode, marker.exists()), result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_and_starting_nothing__for_run_wait_minus_1(self):
        """`run --wait -1` is refused (U2 "`--wait -1` ... exit 2 on both verbs")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--wait", "-1", "--", *command)

        self.assertEqual((2, False), (result.returncode, marker.exists()), result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_2_queuing_and_starting_nothing__for_run_wait_abc(self):
        """`run --wait abc` is refused (U2 "`--wait abc` are exit 2 on both verbs")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--wait", "abc", "--", *command)

        self.assertEqual((2, False), (result.returncode, marker.exists()), result.stderr)
        self.assertNothingQueuedOrLeased()


# MARK: - R1 · without --wait a full pool is exit 3 at once and no ticket is written (D16)

class NoWaitFailsFast(FullPool):

    def test_exits_3_writing_no_ticket__for_acquire_without_wait_on_a_full_pool(self):
        """fail fast is the default: no ticket, no lease (D16 "Without it nothing changes: a full pool is exit 3 at once"; U2 "Without `--wait` no ticket is ever written")"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertNothingQueuedOrLeased()

    def test_exits_3_writing_no_ticket_and_starting_nothing__for_run_without_wait_on_a_full_pool(self):
        """a run without `--wait` on a full pool fails fast and never starts its command (D16; U2 "Without `--wait` no ticket is ever written")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)
        self.assertNothingQueuedOrLeased()


# MARK: - R3 · only exhaustion waits: 4, 5, 001's D17 and D11 are immediate, with no ticket (D16, D11)

class WhatDoesNotWait(FullPool):

    def test_exits_4_at_once_writing_no_ticket__for_acquire_wait_10_with_no_spec(self):
        """no pool spec is not a full pool: exit 4 at once — waiting 10 s for a spec that is not there is a hang (D16 "exits 2, 4 and 5 ... are immediate")"""
        absent = self.scratch / "absent.json"

        result, seconds = self.timed("acquire", "--owner", OWNER, "--spec", str(absent), "--wait", "10")

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertNothingQueuedOrLeased()

    def test_exits_5_at_once_leaving_the_store__for_acquire_wait_10_with_a_store_that_is_not_json(self):
        """an unreadable store is D14's error at once, the file as it was (D16 "exits 2, 4 and 5 ... are immediate"; 001's D14)"""
        self.given_bytes(self.store_path, b"this is not JSON\n")
        before = contents_of(self.store_path)

        result, seconds = self.timed("acquire", "--owner", OWNER, "--spec", str(self.spec_path), "--wait", "10")

        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertLess(seconds, AT_ONCE_SECONDS)

    def test_exits_3_at_once_writing_no_ticket__for_run_devices_3_wait_10_on_a_two_row_pool(self):
        """a request the pool can never meet would block the queue for its whole wait: exit 3 at once (D11 "exit 3 at once, `--wait` or not"; U2 "`run --devices 3` on a two-row pool exit 3")"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        second = lease(2, "Example Sim 2", 2, clock=CLOCK)
        self.given_store(self.held, second)
        command, marker = self.given_never_started_command()
        started = time.monotonic()

        result = self.robolease_run("--devices", "3", "--wait", "10", "--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)
        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual(([self.held, second], []), (self.stored_leases(), self.stored_tickets()))


class DefaultRuntimeAbsent(LeaseTestCase):
    """The spec's default runtime is iOS 27.2; its one slot, and the one listed device, are iOS 26.5,
    held by session-def; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 26.5")], default_runtime="iOS 27.2")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 26.5"))
        self.held = lease(1, "Example Sim 1", 1, runtime="iOS 26.5", clock=CLOCK)
        self.given_store(self.held)

    def test_exits_3_at_once_writing_no_ticket__for_a_bare_acquire_wait_10(self):
        """no device carries the default runtime, so no release can ever grant it: exit 3 at once (D16 "001's D17 ... immediate"; U2 "a default runtime no device carries exit 3")"""
        started = time.monotonic()

        result = self.acquire(OWNER, "--wait", "10")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))


# MARK: - R3 · a bare request whose default runtime is outside the form is tried once (D21)

class DefaultRuntimeOutsideTheForm(LeaseTestCase):
    """The spec's default runtime is `iOS 27.2 (beta)`, outside the runtime form; its one slot and
    the listed device carry it; now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1", runtime=OUT_OF_FORM_DEFAULT)], default_runtime=OUT_OF_FORM_DEFAULT)
        self.given_devices(sim("Example Sim 1", 1, runtime=OUT_OF_FORM_DEFAULT))
        self.held = lease(1, "Example Sim 1", 1, runtime=OUT_OF_FORM_DEFAULT, clock=CLOCK)

    def test_exits_3_at_once_writing_no_ticket__for_a_bare_acquire_wait_10_when_its_slot_is_held(self):
        """a ticket's runtime is held to the form, so this request cannot queue: tried once, exit 3 (D21 "with `--wait` it is tried once and, if exhausted, is exit 3 with no ticket")"""
        self.given_store(self.held)
        started = time.monotonic()

        result = self.acquire(OWNER, "--wait", "10")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def test_exits_3_at_once_writing_no_ticket_and_starting_nothing__for_a_bare_run_wait_10_when_its_slot_is_held(self):
        """the same for a bare run: tried once, exit 3, the command never started (D21 "a bare request whose default is outside the form never waits")"""
        self.given_store(self.held)
        command, marker = self.given_never_started_command()
        started = time.monotonic()

        result = self.robolease_run("--wait", "10", "--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)
        self.assertLess(time.monotonic() - started, AT_ONCE_SECONDS)
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def test_grants_slot_1__for_a_bare_acquire_wait_10_when_its_slot_is_free(self):
        """tried once is still tried: a free slot on the out-of-form default is granted, not refused as exit 2 (D21 "A spec's `default_runtime` has no such rule ... it is tried once")"""
        result = self.acquire(OWNER, "--wait", "10")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, OWNER), (self.printed_lease(result)["slot"], self.printed_lease(result)["owner"]))


if __name__ == "__main__":
    unittest.main()
