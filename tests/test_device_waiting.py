"""Waiting for a physical device (robolease-013 D8, D12, D13; U2 check 4): a request whose usable
device is held by another owner queues with `--wait` in a ticket of kind `ios-device`, `runtime`
null and `slot` when it named one, and is granted when the device is given back; a request with no
usable device to wait for is exit 3 at once and stores no ticket; a waiter whose device stops being
usable is exit 3 at its next poll; a ticket holds back only slots of its kind, a slot ticket only
its slot; and `status` lists each waiter's `kind` and `slot`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Live waiters run on the real clock and try every 0.1 s (the wait-poll
seam); the queue-order and `status` classes pin now to `CLOCK`, so the tickets they store stay
live."""
import json
import time
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, QUICK_POLL, SECOND_PHONE_NAME, SECOND_PHONE_SLOT, SECOND_PHONE_UDID,
    THIRD_OWNER, TICKET_FORM, TICKET_KEYS, LeaseTestCase, device_lease, device_row, device_ticket, lease,
    lines_naming, now, row, sim, slot_lines_with, ticket,
)

AT_ONCE_SECONDS = 10
LONG_WAIT = "30"
LONGER_WAIT = "60"
NEXT_POLL_SECONDS = 15


class WaitPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed; slot 20 `Example Phone`, its phone usable;
    `session-abc` (a) holds slot 20, alive under a time limit. The real clock; waiters try every
    0.1 s."""

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.mine = device_lease(owner=OWNER)
        self.given_store(self.mine)


# MARK: - R10 · a usable device held by another owner: `--wait` queues a device ticket and is granted on release (D8, D12; check 4)

class DeviceTicket(WaitPool):

    def test_holds_a_ticket_of_kind_ios_device_for_slot_20_with_runtime_null__while_acquire_slot_20_wait_waits(self):
        """the ticket is "Formats"' one: the base's keys with `kind` `ios-device`, `runtime` null, `slot` 20 — a ticket without its slot would hold back every phone (Formats "A stored ticket for `acquire --slot 20 --wait 60`"; D12; check 4)"""
        before = now()

        waiter = self.start_acquire(OTHER_OWNER, "--slot", "20", "--wait", "10")

        held = self.wait_until_queued(waiter, OTHER_OWNER)
        after = now()
        self.assertEqual(TICKET_KEYS | {"kind", "slot"}, set(held))
        self.assertEqual((1, OTHER_OWNER, 1, None, "ios-device", 20),
                         (held["schema"], held["owner"], held["devices"], held["runtime"], held["kind"], held["slot"]))
        self.assertRegex(held["ticket"], TICKET_FORM)
        self.assertIsNow(held["queued_at"], before, after)

    def test_holds_a_ticket_of_kind_ios_device_naming_no_slot__while_acquire_kind_ios_device_wait_waits(self):
        """a kind request's ticket is `ios-device` with `runtime` null and no slot (D12 "carries `slot` when its request named one") (Q1: absent or null)"""
        waiter = self.start_acquire(OTHER_OWNER, "--kind", "ios-device", "--wait", "10")

        held = self.wait_until_queued(waiter, OTHER_OWNER)

        self.assertEqual(("ios-device", None, None), (held.get("kind"), held.get("runtime"), held.get("slot")))

    def test_is_granted_slot_20_and_leaves_no_ticket__when_the_holder_releases(self):
        """the waiter gets the phone once its holder gives it back, and its ticket is gone (D8 "with `--wait` it queues as the base does"; check 4 "is granted when `a` releases")"""
        waiter = self.start_acquire(OTHER_OWNER, "--slot", "20", "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OTHER_OWNER)

        released = self.release(OWNER)

        self.assertEqual(0, released.returncode, released.stderr)
        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        printed = json.loads(self.output_of(waiter)[0])
        self.assertEqual((20, OTHER_OWNER), (printed["slot"], printed["owner"]))
        self.assertEqual([], self.stored_tickets())


# MARK: - R12 · a simulator waiter's new ticket says its kind (D12; "All units")

class SimulatorTicket(WaitPool):

    def test_holds_a_ticket_of_kind_ios_simulator__while_a_bare_acquire_wait_waits(self):
        """a bare request's ticket is `ios-simulator`, with no slot (D12 "A stored ticket gains `kind`") (Q1: slot absent or null)"""
        self.given_store(self.mine, lease(1, "Example Sim 1", 1, owner=OTHER_OWNER))

        waiter = self.start_acquire(THIRD_OWNER, "--wait", "10")

        held = self.wait_until_queued(waiter, THIRD_OWNER)
        self.assertEqual(("ios-simulator", None), (held.get("kind"), held.get("slot")))


# MARK: - R9 · no usable device to wait for: exit 3 at once, `--wait` or not, and no ticket (D8; check 4)

class RefusedAtOnce(WaitPool):

    def acquire_timed(self, *args):
        started = time.monotonic()
        result = self.acquire(OTHER_OWNER, *args)
        return result, time.monotonic() - started

    def test_exits_3_at_once_storing_no_ticket__for_acquire_slot_20_wait_when_the_unheld_phone_is_disconnected(self):
        """waiting for a phone to be plugged in is not waiting for a busy pool: exit 3 now, naming why, no ticket (D8 "exit 3 at once, `--wait` or not"; check 4 "exit 3 at once and stores no ticket") (Q10)"""
        self.given_store()
        self.given_device_listing(physical_device(PHONE_UDID, connection_state="disconnected"))

        result, seconds = self.acquire_timed("--slot", "20", "--wait", LONG_WAIT)

        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr.lower(), 20, "not connected"), result.stderr)
        self.assertEqual([], self.stored_tickets())

    def test_exits_3_at_once_storing_no_ticket__for_acquire_slot_20_wait_when_the_held_phone_is_disconnected(self):
        """a held phone that is not usable is nothing to wait for either (D8 "none usable held by another owner"; check 4 "Slot 20 held by `a` and not connected … exit 3 at once") (Q10)"""
        self.given_device_listing(physical_device(PHONE_UDID, connection_state="disconnected"))

        result, seconds = self.acquire_timed("--slot", "20", "--wait", LONG_WAIT)

        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([], [self.mine]), (self.stored_tickets(), self.stored_leases()))


# MARK: - R11 · a waiter whose device stops being usable is exit 3 at its next poll (D8; check 4)

class WaiterLosesItsDevice(WaitPool):

    def test_exits_3_not_connected_removing_its_ticket_and_keeping_as_lease__when_the_held_phone_disconnects(self):
        """once the phone is gone there is nothing left to wait for: exit 3 `not connected` at the next poll, ticket removed, holder untouched (D8 "a waiter whose request has no usable device left at a later poll is exit 3 at that poll"; check 4)"""
        waiter = self.start_acquire(OTHER_OWNER, "--slot", "20", "--wait", LONGER_WAIT)
        self.wait_until_queued(waiter, OTHER_OWNER)

        self.given_device_listing(physical_device(PHONE_UDID, connection_state="disconnected"))

        self.assertEqual(3, self.wait_for_exit(waiter, timeout=NEXT_POLL_SECONDS))
        self.assertTrue(slot_lines_with(self.output_of(waiter)[1].lower(), 20, "not connected"), self.output_of(waiter))
        self.assertEqual(([], [self.mine]), (self.stored_tickets(), self.stored_leases()))


# MARK: - R12 · a ticket holds back only slots of its kind, a slot ticket only its slot (D12; check 4)

class QueueByKind(LeaseTestCase):
    """Slot 1 the simulator, listed; slots 20 and 21 phones, both usable. Now = CLOCK, so a ticket
    stored at CLOCK is live with no waiter behind it. `session-ghi` (c) owns the ticket ahead."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row(),
                         device_row(SECOND_PHONE_SLOT, SECOND_PHONE_NAME, SECOND_PHONE_UDID)])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID), physical_device(SECOND_PHONE_UDID))
        self.held_20 = device_lease(owner=OTHER_OWNER, clock=CLOCK)

    def test_grants_slot_1__for_a_bare_acquire_behind_a_device_ticket(self):
        """a phone waiter does not hold back a simulator request (D12 "A ticket holds back only slots of its kind"; check 4 "A device ticket ahead does not hold back a bare `acquire`")"""
        self.given_store(waiters=[device_ticket("c-1", THIRD_OWNER)])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_grants_slot_20__for_acquire_slot_20_behind_a_ticket_with_no_kind(self):
        """a ticket stored with no `kind` waits for simulators and does not hold back a phone (D12 "one stored without it is `ios-simulator`"; check 4 "a simulator ticket ahead does not hold back `acquire --slot 20`", "A stored ticket with no `kind` waits for simulators")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK),
                         waiters=[ticket("c-1", THIRD_OWNER)])

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(20, self.printed_lease(result)["slot"])

    def test_grants_slot_21__for_acquire_slot_21_behind_a_slot_20_ticket(self):
        """a ticket for slot 20 holds back slot 20 alone (D12 "a slot ticket only its slot"; check 4 "a ticket for slot 20 ahead does not hold back `acquire --slot 21`")"""
        self.given_store(self.held_20, waiters=[device_ticket("c-1", THIRD_OWNER, slot=20)])

        result = self.acquire(OWNER, "--slot", "21")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(21, self.printed_lease(result)["slot"])

    def test_exits_3_leaving_slot_21_free__for_acquire_slot_21_behind_a_kind_ios_device_ticket(self):
        """a waiter for any phone is ahead of a later request for slot 21 — jumping it would starve the queue (D12; check 4 "and a `--kind ios-device` ticket ahead does")"""
        ahead = device_ticket("c-1", THIRD_OWNER)
        self.given_store(self.held_20, waiters=[ahead])

        result = self.acquire(OWNER, "--slot", "21")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(([self.held_20], [ahead]), (self.stored_leases(), self.stored_tickets()))

    def test_exits_3_leaving_slot_21_free__for_acquire_slot_21_behind_a_slot_21_ticket(self):
        """a ticket for slot 21 holds back slot 21 (D12 "a slot ticket only its slot")"""
        self.given_store(self.held_20, waiters=[device_ticket("c-1", THIRD_OWNER, slot=21)])

        result = self.acquire(OWNER, "--slot", "21")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([self.held_20], self.stored_leases())


# MARK: - R13 · `status` lists each waiter's kind and slot; a device waiter's line shows no runtime (D13; check 4)

class WaitingInStatus(LeaseTestCase):
    """Slot 1 the simulator and slot 20 the phone, both listed; `session-def` holds slot 20. Three
    tickets, stored out of queue order: `run-4242` for a simulator with no `kind` (CLOCK - 20),
    `session-ghi` for slot 20 (CLOCK - 10), `session-abc` for any phone (CLOCK - 5). Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK), waiters=[
            device_ticket("c-3", OWNER, queued_at=CLOCK - 5),
            device_ticket("b-2", THIRD_OWNER, slot=20, queued_at=CLOCK - 10),
            ticket("a-1", "run-4242", queued_at=CLOCK - 20),
        ])

    def test_lists_kind_and_slot_on_each_waiting_entry__for_status_json(self):
        """each entry is the base's four facts plus `kind` and `slot` — null where the ticket named no slot (D13 "Each `waiting` entry gains `kind` and `slot`"; D12 "one stored without it is `ios-simulator`"; check 4) (Q2)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([
            {"owner": "run-4242", "devices": 1, "runtime": "iOS 27.2", "queued_at": CLOCK - 20,
             "kind": "ios-simulator", "slot": None},
            {"owner": "session-ghi", "devices": 1, "runtime": None, "queued_at": CLOCK - 10,
             "kind": "ios-device", "slot": 20},
            {"owner": "session-abc", "devices": 1, "runtime": None, "queued_at": CLOCK - 5,
             "kind": "ios-device", "slot": None},
        ], status.get("waiting"))

    def test_prints_kind_and_slot_and_no_runtime_on_the_device_waiters_line__for_text_status(self):
        """a person sees which phone a waiter wants, and no `runtime 'None'` (D13 "a device waiter's line shows its kind and slot and no runtime")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        lines = [line for line in result.stdout.splitlines() if THIRD_OWNER in line]
        self.assertEqual(1, len(lines), result.stdout)
        self.assertIn("ios-device", lines[0])
        self.assertTrue(lines_naming(lines[0], 20), lines[0])
        self.assertNotIn("runtime", lines[0])
        self.assertNotIn("None", lines[0])
        self.assertNotIn("null", lines[0])

    def test_exits_5_and_leaves_the_store__for_status_when_a_device_ticket_carries_a_runtime(self):
        """a device ticket's runtime is null (D12 "An `ios-device` ticket's `runtime` is null"); one stored with a runtime is the base's unreadable store, exit 5, file untouched"""
        bad = dict(device_ticket("d-4", THIRD_OWNER), runtime="iOS 27.2")
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK), waiters=[bad])
        before = self.store_path.read_bytes()

        result = self.status()

        self.assertEqual((5, before), (result.returncode, self.store_path.read_bytes()), result.stderr)


if __name__ == "__main__":
    unittest.main()
