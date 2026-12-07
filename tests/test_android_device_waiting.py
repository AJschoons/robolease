"""Waiting for a physical Android device (robolease-014 D7, D12; U1 check 10): a request whose usable
phone is held by another owner queues with `--wait` in a ticket of kind `android-device`, `runtime`
null and `slot` when it named one, and is granted when the phone is given back; a request with no
usable phone to wait for is exit 3 at once and stores no ticket; a waiter whose phone stops being
usable is exit 3 at its next poll; and a phone ticket holds back no request of another kind.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server. Live waiters run on the real
clock and try every 0.1 s (the wait-poll seam); the queue classes pin now to `CLOCK`, so the tickets
they store stay live."""
import json
import time
import unittest

from tests.android_device_pool import (
    NOT_CONNECTED, PHONE_KIND, PHONE_SERIAL, AndroidDeviceTestCase, phone_lease, phone_row, phone_ticket,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    ANDROID_KIND, AVD_1, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, THIRD_OWNER, TICKET_FORM, TICKET_KEYS, android_row,
    now, row, sim, slot_lines_with,
)

AT_ONCE_SECONDS = 10
# The `--wait` of a waiter a test expects to be granted or to see refused at a later poll: long enough
# that a slow machine is not read as a refusal (assumed Q3).
LONG_WAIT = "30"
LONGER_WAIT = "60"
NEXT_POLL_SECONDS = 15


class WaitPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed; slot 30 `Example Phone`, listed `device`; `session-abc` (a)
    holds slot 30, alive under a time limit. The real clock."""

    def setUp(self):
        super().setUp()
        self.given_phone_pool()
        self.mine = phone_lease(owner=OWNER)
        self.given_store(self.mine)


# MARK: - R13 · a usable phone held by another owner: `--wait` queues a phone ticket and is granted on release (D7, D12; check 10)

class PhoneTicket(WaitPool):

    def test_holds_a_ticket_of_kind_android_device_for_slot_30_with_runtime_null__while_acquire_slot_30_wait_5_waits(self):
        """the ticket is the base's keys with `kind` `android-device`, `runtime` null, `slot` 30 — a ticket without its slot would hold back every phone (D12 "An `android-device` ticket's `runtime` is null and it carries `slot` when its request named one"; check 10 "queues a ticket with `kind` `android-device`, `runtime` null, `slot` 30")"""
        before = now()

        waiter = self.start_acquire(OTHER_OWNER, "--slot", "30", "--wait", "5")

        held = self.wait_until_queued(waiter, OTHER_OWNER)
        after = now()
        self.assertEqual(TICKET_KEYS | {"kind", "slot"}, set(held))
        self.assertEqual((1, OTHER_OWNER, 1, None, PHONE_KIND, 30),
                         (held["schema"], held["owner"], held["devices"], held["runtime"], held["kind"], held["slot"]))
        self.assertRegex(held["ticket"], TICKET_FORM)
        self.assertIsNow(held["queued_at"], before, after)

    def test_holds_a_ticket_of_kind_android_device_naming_no_slot__while_acquire_kind_android_device_wait_waits(self):
        """a kind request's ticket is `android-device` with `runtime` null and no slot (D12 "carries `slot` when its request named one") (assumed Q1: absent or null)"""
        waiter = self.start_acquire_phone(OTHER_OWNER, "--wait", "10")

        held = self.wait_until_queued(waiter, OTHER_OWNER)

        self.assertEqual((PHONE_KIND, None, None), (held.get("kind"), held.get("runtime"), held.get("slot")))

    def test_is_granted_slot_30_and_leaves_no_ticket__when_the_holder_releases(self):
        """the waiter gets the phone once its holder gives it back, and its ticket is gone (D7 "with `--wait` it queues"; check 10 "and is granted when `a` releases") (assumed Q3)"""
        waiter = self.start_acquire(OTHER_OWNER, "--slot", "30", "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OTHER_OWNER)

        released = self.release(OWNER)

        self.assertEqual(0, released.returncode, released.stderr)
        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        printed = json.loads(self.output_of(waiter)[0])
        self.assertEqual((30, OTHER_OWNER, PHONE_SERIAL), (printed["slot"], printed["owner"], printed["serial"]))
        self.assertEqual([], self.stored_tickets())


# MARK: - R13 · no usable phone to wait for: exit 3 at once, `--wait` or not, and no ticket (D7; check 10)

class RefusedAtOnce(WaitPool):

    def acquire_timed(self, *args):
        started = time.monotonic()
        result = self.acquire(OTHER_OWNER, *args)
        return result, time.monotonic() - started

    def test_exits_3_at_once_storing_no_ticket__for_acquire_slot_30_wait_when_the_unheld_phone_is_not_connected(self):
        """waiting for a phone to be plugged in is not waiting for a busy pool: exit 3 now, naming why, no ticket (D7 "exit 3 at once, `--wait` or not"; check 10 "Not connected and unheld: the same call is exit 3 at once with no ticket")"""
        self.given_store()
        self.given_listed()

        result, seconds = self.acquire_timed("--slot", "30", "--wait", LONG_WAIT)

        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertRefusedWithReason(result, NOT_CONNECTED)
        self.assertEqual([], self.stored_tickets())

    def test_exits_3_at_once_storing_no_ticket__for_acquire_slot_30_wait_when_the_held_phone_is_not_connected(self):
        """a held phone that is not usable is nothing to wait for either (D7 "and none usable held by another owner")"""
        self.given_listed()

        result, seconds = self.acquire_timed("--slot", "30", "--wait", LONG_WAIT)

        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual(([], [self.mine]), (self.stored_tickets(), self.stored_leases()))


# MARK: - R13 · a waiter whose phone stops being usable is exit 3 at its next poll (D7)

class WaiterLosesItsPhone(WaitPool):

    def test_exits_3_not_connected_removing_its_ticket_and_keeping_as_lease__when_the_held_phone_leaves_the_listing(self):
        """once the phone is gone there is nothing left to wait for: exit 3 `not connected` at the next poll, ticket removed, holder untouched (D7 "a waiter whose request has no usable device left at a later poll is exit 3 at that poll")"""
        waiter = self.start_acquire(OTHER_OWNER, "--slot", "30", "--wait", LONGER_WAIT)
        self.wait_until_queued(waiter, OTHER_OWNER)

        self.given_listed()

        self.assertEqual(3, self.wait_for_exit(waiter, timeout=NEXT_POLL_SECONDS))
        self.assertTrue(slot_lines_with(self.output_of(waiter)[1].lower(), 30, NOT_CONNECTED), self.output_of(waiter))
        self.assertEqual(([], [self.mine]), (self.stored_tickets(), self.stored_leases()))


# MARK: - R13 · a phone ticket holds back no request of another kind (D12; check 10)

class QueueByKind(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed; slot 11 `Example_AVD_1` on 5600 behind 5701, in the AVD home;
    slot 30 `Example Phone`, listed `device` and held by `session-def`. `session-ghi` (c) owns a ticket
    of kind `android-device` naming no slot, ahead, stored at CLOCK. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME), android_row(11, AVD_1, 5600, 5701), phone_row()])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1)
        self.given_listed(usb_line(PHONE_SERIAL))
        self.given_store(phone_lease(owner=OTHER_OWNER, clock=CLOCK),
                         waiters=[phone_ticket("c-1", THIRD_OWNER)])

    def test_grants_slot_1__for_a_bare_acquire_behind_a_phone_ticket(self):
        """a phone waiter does not hold back a simulator request (D12 "It holds back only slots of its kind"; check 10 "A device ticket ahead does not hold back a bare `acquire`")"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_grants_slot_11__for_acquire_kind_android_emulator_behind_a_phone_ticket(self):
        """a phone waiter does not hold back an emulator request — the two Android kinds are separate queues (D12; check 10 "or `--kind android-emulator`")"""
        result = self.acquire(OWNER, "--kind", ANDROID_KIND)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(11, self.printed_lease(result)["slot"])


if __name__ == "__main__":
    unittest.main()
