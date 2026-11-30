"""The queue for a slot (robolease-019 D6; rows 28 to 32): a simulator slot request that waits holds
a ticket of kind `ios-simulator` with `slot` N and the row's runtime; a slot ticket holds back its
own slot and no other; a bare ticket holds back the ordinary slots of its runtime and never an
on-request one; kinds do not hold each other back.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. The live waiter runs on the real clock; the stored-ticket classes pin now
to `CLOCK`, so a ticket stored at CLOCK stays live with no waiter behind it."""
import json
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, QUICK_POLL, THIRD_OWNER, LeaseTestCase, OnRequestPool, device_lease,
    device_row, device_ticket, lease, lines_with, slot_ticket, ticket,
)

LONG_WAIT = "30"


def theirs(slot, clock=None):
    return lease(slot, "Example Sim %d" % slot, slot, owner=OTHER_OWNER, clock=clock)


# MARK: - Row 28 · a waiting slot request's ticket, in the store and in `status` (D6, A2)

class SlotWaiter(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)
        self.given_on_request_pool()
        self.given_store(theirs(12))

    def test_holds_a_simulator_ticket_for_slot_12_with_its_rows_runtime__while_acquire_slot_12_wait_waits(self):
        """the ticket is `ios-simulator`, `slot` 12, `runtime` "iOS 27.2" — the row's runtime text, `null` staying a device's (D6; A2 (a); row 28)"""
        waiter = self.start_acquire(OWNER, "--slot", "12", "--wait", LONG_WAIT)

        held = self.wait_until_queued(waiter, OWNER)

        self.assertEqual(("ios-simulator", 12, "iOS 27.2"), (held.get("kind"), held.get("slot"), held.get("runtime")))

    def test_lists_the_waiter_with_kind_and_slot__for_status_json(self):
        """`status --json` shows who waits for which slot (D6; row 28)"""
        waiter = self.start_acquire(OWNER, "--slot", "12", "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OWNER)

        result, report = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([(OWNER, "ios-simulator", 12)],
                         [(entry["owner"], entry["kind"], entry["slot"]) for entry in report["waiting"]])

    def test_is_granted_slot_12__when_b_releases_it(self):
        """the waiter gets slot 12 once its holder gives it back (D6 "granted when the slot frees"; row 28)"""
        waiter = self.start_acquire(OWNER, "--slot", "12", "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OWNER)

        self.release(OTHER_OWNER)

        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        self.assertEqual(12, json.loads(self.output_of(waiter)[0])["slot"])


class StoredTicketPool(OnRequestPool, LeaseTestCase):
    """The pool at `CLOCK`; `session-ghi` (c) owns the ticket ahead."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_on_request_pool()


# MARK: - Rows 29, 30 · a slot ticket holds back its own slot and no other (D6)

class SlotTicketAhead(StoredTicketPool):

    def test_exits_3__for_acquire_slot_12_behind_a_ticket_for_slot_12(self):
        """a later request for the same slot stands behind the ticket (D6 "A slot ticket holds back its own slot"; row 29)"""
        self.given_store(waiters=[slot_ticket("c-1", THIRD_OWNER, 12)])

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual((3, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_counts_one_request_ahead_for_this_slot__for_acquire_slot_12_behind_a_ticket_for_slot_12(self):
        """held-out: the refusal counts the queued request ahead, as a bare refusal does (D6; row 29)"""
        self.given_store(waiters=[slot_ticket("c-1", THIRD_OWNER, 12)])

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stderr, "1 queued request(s) ahead", "this slot"), result.stderr)

    def test_lists_the_waiter_for_slot_12__for_status_text(self):
        """held-out: the text form names the waiter's slot, as the JSON form does (D6; row 28)"""
        self.given_store(waiters=[slot_ticket("c-1", THIRD_OWNER, 12)])

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, "waiting:", THIRD_OWNER, "slot 12"), result.stdout)

    def test_grants_slot_1__for_a_bare_acquire_behind_a_ticket_for_slot_12(self):
        """a ticket for slot 12 holds back no ordinary slot, though it carries their runtime (D6 "and no other"; Landmines `free_in_choice_order`; row 29)"""
        self.given_store(waiters=[slot_ticket("c-1", THIRD_OWNER, 12)])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_exits_3__for_a_bare_acquire_behind_a_ticket_for_slot_1_with_slot_2_held(self):
        """a slot ticket holds back its slot from bare requests too (D6 "from slot requests and bare requests alike"; row 30)"""
        self.given_store(theirs(2, CLOCK), waiters=[slot_ticket("c-1", THIRD_OWNER, 1)])

        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)

    def test_grants_slot_2__for_a_bare_acquire_behind_a_ticket_for_slot_1_with_slot_2_free(self):
        """the ticket for slot 1 leaves slot 2 to the bare request (D6; row 30)"""
        self.given_store(waiters=[slot_ticket("c-1", THIRD_OWNER, 1)])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(2, self.printed_lease(result)["slot"])


# MARK: - Row 31 · a bare ticket holds back ordinary slots, never an on-request one (D6)

class BareTicketAhead(StoredTicketPool):

    def setUp(self):
        super().setUp()
        self.given_store(theirs(2, CLOCK), waiters=[ticket("c-1", THIRD_OWNER)])

    def test_exits_3__for_acquire_slot_1_behind_a_bare_ticket(self):
        """a bare waiter ahead keeps the free ordinary slot from a later slot request (D6 "from a later slot request for one of them"; row 31)"""
        result = self.acquire(OWNER, "--slot", "1")

        self.assertEqual(3, result.returncode, result.stderr)

    def test_grants_slot_12__for_acquire_slot_12_behind_a_bare_ticket(self):
        """a bare waiter never holds back an on-request slot (D6 "it never holds back an on-request slot"; row 31)"""
        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(12, self.printed_lease(result)["slot"])


# MARK: - Row 32 · kinds do not hold each other back (D6)

class KindsApart(StoredTicketPool):

    def setUp(self):
        super().setUp()
        self.given_on_request_pool(device_row())
        self.given_device_listing(physical_device(PHONE_UDID))

    def test_grants_slot_12__behind_a_ticket_for_device_slot_20(self):
        """a device waiter does not hold back a simulator slot (D6 "Kinds do not hold each other back"; row 32)"""
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK), waiters=[device_ticket("c-1", THIRD_OWNER, slot=20)])

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(12, self.printed_lease(result)["slot"])

    def test_grants_slot_20__behind_a_ticket_for_slot_12(self):
        """a simulator slot waiter does not hold back a device slot (D6; row 32)"""
        self.given_store(theirs(12, CLOCK), waiters=[slot_ticket("c-1", THIRD_OWNER, 12)])

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(20, self.printed_lease(result)["slot"])


if __name__ == "__main__":
    unittest.main()
