"""A request by slot (robolease-019 D4, D7, D8, D11; rows 13 to 20 and 41): `--slot N` on `acquire`
reaches any slot, simulator or device, ordinary or on request, and the request's kind is the
slot's; its usage errors; a slot held, reserved, unlisted or shared; and the guard reading a lease
taken by slot.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Live waiters run on the real clock and try every 0.1 s."""
import json
import time
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, QUICK_POLL, HookTestCase, LeaseTestCase, OnRequestPool, device_id,
    device_row, lease, reservation, sim, slot_lines_with,
)

AT_ONCE_SECONDS = 4
SHORT_WAIT = "5"
LONG_WAIT = "30"
CWD = "/work/app"


class SlotPool(OnRequestPool, LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_wait_poll(QUICK_POLL)
        self.given_on_request_pool()


# MARK: - Rows 13, 14 · `--slot N` leases slot N, on request or not (D4, D8)

class GrantBySlot(SlotPool):

    def test_prints_the_base_simulator_lease_on_slot_12__for_acquire_slot_12(self):
        """the lease is the base's simulator lease, key for key, on slot 12's device — a new key would break every reader of the store (D8 "no new lease key"; row 13)"""
        self.given_clock(CLOCK)
        expected = lease(12, "Example Sim 12", 12, owner=OWNER, cwd=CWD, acquired_at=CLOCK, renewed_at=CLOCK)

        result = self.acquire(OWNER, "--slot", "12", "--cwd", CWD)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((expected, [expected]), (self.printed_lease(result), self.stored_leases()))

    def test_leases_slot_1__for_acquire_slot_1(self):
        """an ordinary slot can be named too (D4 "`--slot N` reaches any slot"; row 14)"""
        result = self.acquire(OWNER, "--slot", "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_leases_slot_13__for_acquire_kind_ios_simulator_slot_13(self):
        """`--kind` naming the slot's own kind is allowed (D4 "`--kind` naming the slot's own kind is allowed"; row 14)"""
        result = self.acquire(OTHER_OWNER, "--kind", "ios-simulator", "--slot", "13")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(13, self.printed_lease(result)["slot"])


# MARK: - Row 15 · the usage errors of `--slot` (D4)

class SlotUsage(SlotPool):
    """Declared guard for each line also refused at the base: a slot request read loosely — the
    runtime ignored, the kind taken from the flag, a missing slot read as any — would lease a
    device nobody named."""

    def setUp(self):
        super().setUp()
        self.given_on_request_pool(device_row())
        self.given_device_listing(physical_device(PHONE_UDID))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER))

    def test_exits_2_and_leaves_the_store_untouched__for_each_line_d4_refuses(self):
        """`--runtime` with `--slot`, a `--kind` that is not the slot's, a slot with no row, slot 0: each is a usage error and changes nothing (D4; row 15)"""
        lines = (
            ("--slot", "12", "--runtime", "iOS 27.2"),
            ("--kind", "ios-device", "--slot", "12"),
            ("--kind", "ios-simulator", "--slot", "20"),
            ("--slot", "99"),
            ("--slot", "0"),
        )
        for arguments in lines:
            with self.subTest(arguments=arguments):
                before = self.store_snapshot()

                result = self.acquire(OWNER, *arguments)

                self.assertEqual((2, ""), (result.returncode, result.stdout), result.stderr)
                self.assertEqual(before, self.store_snapshot())


# MARK: - Row 17 · a slot held by another owner (D6)

class HeldByAnother(SlotPool):

    def test_exits_3_naming_the_holder_on_slot_12s_line__for_acquire_slot_12(self):
        """the refusal says who holds slot 12, as the base's exhausted message does (D6; row 17)"""
        self.given_store(lease(12, "Example Sim 12", 12, owner=OTHER_OWNER))

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, 12, OTHER_OWNER), result.stderr)


# MARK: - Rows 18, 19 · a slot that cannot be granted now or later (D7)

class NoDeviceOfItsOwn(SlotPool):

    def assertRefusedAtOnce(self, call):
        began = time.monotonic()
        result = call()
        seconds = time.monotonic() - began
        self.assertEqual(3, result.returncode, result.stderr)
        self.assertLess(seconds, AT_ONCE_SECONDS)
        self.assertIn("slot 12", result.stderr)
        self.assertEqual([], self.stored_tickets())

    def test_exits_3_at_once_with_no_ticket__for_acquire_slot_12_wait_when_its_device_is_not_listed(self):
        """waiting for a device to exist is not waiting for a busy pool (D7; row 18)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 13", 13))

        self.assertRefusedAtOnce(lambda: self.acquire(OWNER, "--slot", "12", "--wait", SHORT_WAIT))

    def test_exits_3_at_once_with_no_ticket__for_acquire_slot_12_wait_when_two_devices_carry_its_name(self):
        """a slot whose name two devices carry has no device of its own to grant (D7 "shared with another row"; row 18)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 12", 12), sim("Example Sim 12", 14))

        self.assertRefusedAtOnce(lambda: self.acquire(OWNER, "--slot", "12", "--wait", SHORT_WAIT))

    def test_exits_4__for_acquire_slot_12_when_no_pool_simulator_is_listed(self):
        """with no pool simulator listed at all it is exit 4, as a bare `acquire` is at the base (D7; row 19)"""
        self.given_devices(sim("Someone Else", 30))

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual(4, result.returncode, result.stderr)


# MARK: - Rows 20, 41 · a reserved slot: exit 3, and waited for under `--wait` (D4, D6)

class Reserved(SlotPool):

    def test_exits_3__for_acquire_slot_12_when_it_is_reserved(self):
        """a reservation keeps slot 12 from a slot request too (D6 "held, releasing or reserved is exit 3"; row 20)"""
        self.given_store(reservations=[reservation(12)])

        result = self.acquire(OWNER, "--slot", "12")

        self.assertEqual((3, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_is_granted_slot_12__when_unreserve_frees_it_during_a_wait(self):
        """`--wait` queues for the reserved slot and is granted once it is unreserved (D6; row 20)"""
        self.given_store(reservations=[reservation(12)])
        waiter = self.start_acquire(OWNER, "--slot", "12", "--wait", LONG_WAIT)
        self.wait_until_queued(waiter, OWNER)

        self.unreserve("--slot", "12")

        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        self.assertEqual(12, json.loads(self.output_of(waiter)[0])["slot"])


class ReservedDevice(SlotPool):
    """Declared guard where it passes at the base: it pins what U13 built for a reserved, usable
    device (its F1), which a rewrite of the slot path could lose by refusing at once."""

    def setUp(self):
        super().setUp()
        self.given_on_request_pool(device_row())
        self.given_device_listing(physical_device(PHONE_UDID))
        self.given_store(reservations=[reservation(20)])

    def test_exits_3__for_acquire_slot_20_when_the_usable_device_is_reserved(self):
        """a reserved device is not granted (D4 "a reserved device that is usable is exit 3"; row 41)"""
        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_queues_a_device_ticket_for_slot_20_and_is_granted__when_unreserve_frees_it(self):
        """the waiter's ticket is `ios-device`, slot 20, runtime null, and it is granted on unreserve (D4 "waited for under `--wait`"; row 41)"""
        waiter = self.start_acquire(OWNER, "--slot", "20", "--wait", LONG_WAIT)
        held = self.wait_until_queued(waiter, OWNER)

        self.unreserve("--slot", "20")

        self.assertEqual(("ios-device", 20, None), (held.get("kind"), held.get("slot"), held.get("runtime")))
        self.assertEqual(0, self.wait_for_exit(waiter), self.output_of(waiter)[1])
        self.assertEqual(20, json.loads(self.output_of(waiter)[0])["slot"])


# MARK: - Row 16 · the guard reads a lease taken by slot as any held simulator (D11)

class GuardReadsASlotLease(OnRequestPool, HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_on_request_pool()
        self.acquire(OWNER, "--slot", "12")
        self.acquire(OTHER_OWNER, "--slot", "13")

    def test_allows_boot_of_slot_12s_device__for_the_session_that_took_it_by_slot(self):
        """the session that leased slot 12 by `--slot` may boot it (D11; row 16)"""
        self.assertAllowed(self.guard_command("xcrun simctl boot %s" % device_id(12)))

    def test_refuses_boot_of_slot_13s_device__held_by_another_session(self):
        """slot 13, leased by slot to another session, stays refused (D11; row 16)"""
        self.denial_reason(self.guard_command("xcrun simctl boot %s" % device_id(13)))


if __name__ == "__main__":
    unittest.main()
