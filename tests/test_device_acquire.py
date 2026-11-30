"""`robolease acquire` for a physical device (robolease-013 D3, D5, D6, D8, D9; U1 checks 2 to 6):
a grant by `--kind ios-device` and by `--slot 20` in "Formats"' lease shape; a bare request that
never gets hardware and runs no `devicectl`; the usage errors of `--kind` and `--slot`; a device
held by another owner; a device with no physical entry, `not connected`; and a spec with no device
row, exit 4. The device listing's failures are in `test_device_listing`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import physical_device, simulated_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_SLOT, PHONE_UDID, LeaseTestCase, device_id, device_lease, device_row, lease,
    row, sim, slot_lines_with,
)

# The lease of "Formats" (D9), as `acquire --owner session-abc --cwd /work/app` at CLOCK prints it.
FORMATS_LEASE = {"schema": 1, "slot": 20, "kind": "ios-device", "device_id": "00000000-1111111111111111",
                 "name": "Example Phone", "runtime": None, "owner": "session-abc",
                 "evidence": {"type": "ttl", "seconds": 43200}, "cwd": "/work/app", "acquired_at": 1795000000,
                 "renewed_at": 1795000000, "state": "held", "releasing_at": None}


class PhoneAndSimPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed and free; slot 20 `Example Phone`, its device
    listed paired, Developer Mode on and connected. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

    def refusal_lines(self, result):
        """Standard error, lowered: the brief fixes tokens, not their case."""
        return result.stderr.lower()


# MARK: - R4 · a request by kind or by slot is granted the device in "Formats"' lease shape (D3, D9; check 2)

class GrantByKindAndSlot(PhoneAndSimPool):

    def test_prints_and_stores_the_formats_lease__for_kind_ios_device(self):
        """`--kind ios-device` leases slot 20 in exactly the shape of "Formats", runtime null, and stores that lease — a key more or less breaks every reader of the store (D9; check 2)"""
        result = self.acquire(OWNER, "--kind", "ios-device", "--cwd", "/work/app")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_LEASE, self.printed_lease(result))
        self.assertEqual([FORMATS_LEASE], self.stored_leases())

    def test_prints_and_stores_the_formats_lease__for_slot_20_on_a_fresh_store(self):
        """`--slot 20` leases that slot in the same shape — a slot request is the same grant as a kind request (D3, D9; check 2)"""
        result = self.acquire(OWNER, "--slot", "20", "--cwd", "/work/app")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_LEASE, self.printed_lease(result))
        self.assertEqual([FORMATS_LEASE], self.stored_leases())

    def test_records_the_udid_as_the_listing_writes_it__for_a_lower_case_row_and_an_upper_case_listing(self):
        """the row's udid matches the listing's in any case, and the lease carries the listing's spelling — `devicectl --device` and the guard compare with what the listing wrote (D2, D4, D9; check 2)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="aaaaaaaa-bbbbbbbbbbbbbbbb")])
        self.given_device_listing(physical_device("AAAAAAAA-BBBBBBBBBBBBBBBB"))

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("AAAAAAAA-BBBBBBBBBBBBBBBB", self.printed_lease(result).get("device_id"))

    def test_leases_slot_20_and_not_the_free_simulator__for_kind_ios_device(self):
        """a device request sees only device slots — slot 1 is free and lower, and is still not granted (D3 "A request sees only slots of its kind")"""
        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((20, "ios-device"), (self.printed_lease(result).get("slot"),
                                              self.printed_lease(result).get("kind")))


# MARK: - R5 · a request without --kind ios-device or --slot never gets hardware and runs no devicectl (D3, D4; check 3)

class BareRequestsNeverGetHardware(PhoneAndSimPool):

    def test_leases_slot_1_and_runs_no_devicectl__for_a_bare_acquire_with_both_free(self):
        """a bare `acquire` is a simulator request — the session-start hook would otherwise take a phone (D3; check 3)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, device_id(1)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))
        self.assertEqual([], self.devicectl_calls())

    def test_leases_slot_1__for_an_explicit_kind_ios_simulator(self):
        """`--kind ios-simulator` is the bare request named — the default must be the kind it names (D3 "`ios-simulator` when absent")"""
        result = self.acquire(OWNER, "--kind", "ios-simulator")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))
        self.assertEqual([], self.devicectl_calls())

    def test_exits_3_leaves_slot_20_free_and_runs_no_devicectl__for_a_bare_acquire_with_the_simulator_held(self):
        """with slot 1 held by another owner a bare `acquire` is refused — falling back to the free phone would hand hardware to a request that never asked (D3; check 3)"""
        theirs = lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([theirs], self.stored_leases())
        self.assertEqual([], self.devicectl_calls())

    def test_exits_4_and_runs_no_devicectl__for_a_bare_acquire_on_a_spec_with_only_slot_20(self):
        """a spec with no simulator row has nothing for a bare request — exit 4, not a phone (D3; check 3)"""
        self.given_spec([device_row()])

        result = self.acquire(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual([], self.devicectl_calls())


# MARK: - R6 · --kind takes ios-simulator or ios-device; --slot a whole number naming a device slot, alone (D3; check 4)

class KindAndSlotUsage(PhoneAndSimPool):
    """A store holding another owner's simulator lease, so a usage error has a store to leave alone."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))

    def test_exits_2_and_leaves_the_store_untouched__for_each_line_d3_refuses(self):
        """each of check 4's lines is a usage error with the store as it was — a wrong kind or slot quietly read as another would lease the wrong device (D3; check 4)"""
        lines = (
            ("--kind", "tv"),
            ("--slot", "0"),
            ("--slot", "x"),
            ("--slot", "1"),
            ("--slot", "99"),
            ("--kind", "ios-simulator", "--slot", "20"),
            ("--slot", "20", "--runtime", "iOS 27.2"),
            ("--kind", "ios-device", "--runtime", "iOS 27.2"),
        )
        for arguments in lines:
            with self.subTest(arguments=arguments):
                before = self.store_snapshot()

                result = self.acquire(OWNER, *arguments)

                self.assertEqual((2, ""), (result.returncode, result.stdout), result.stderr)
                self.assertEqual(before, self.store_snapshot())


# MARK: - R7 · a device held by another owner is exit 3 naming the holder (D8; check 5)

class HeldByAnother(PhoneAndSimPool):
    """Slot 20 held by `session-def`."""

    def setUp(self):
        super().setUp()
        self.theirs = device_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.theirs)

    def test_exits_3_naming_the_holder_on_slot_20s_line__for_slot_20(self):
        """`--slot 20` while another owner holds it is refused naming who holds it, the lease unchanged — the caller is told whom to ask (D8; check 5 "as the base's exhausted message does")"""
        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, PHONE_SLOT, OTHER_OWNER), result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_exits_3_naming_the_holder_on_slot_20s_line__for_kind_ios_device(self):
        """`--kind ios-device` with the only device held is refused naming the holder, not granted the free simulator (D3, D8; check 5)"""
        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, PHONE_SLOT, OTHER_OWNER), result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())


# MARK: - R8 · a declared device with no physical entry is `not connected`: exit 3 naming the slot (D4, D6, D8; check 6)

class NotConnected(PhoneAndSimPool):

    def assertRefusedNotConnected(self, result):
        """Exit 3, nothing on standard output, a line of standard error with `slot 20` and `not
        connected` (D8 "each slot of the request on a line with its state and reason"), no lease."""
        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue([line for line in self.refusal_lines(result).splitlines()
                         if "slot 20" in line and "not connected" in line], result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_with_slot_20_not_connected__for_slot_20_when_no_device_is_listed(self):
        """a phone not in the listing is refused with its reason — the person is told to plug it in, not that the pool is busy (D6 "`not connected` when no physical entry has its UDID"; check 6)"""
        self.given_device_listing()

        self.assertRefusedNotConnected(self.acquire(OWNER, "--slot", "20"))

    def test_exits_3_with_slot_20_not_connected__when_only_a_simulated_entry_carries_the_udid(self):
        """an entry with `reality` `simulated` is not a device, even with the row's udid — a simulator would be leased as the phone (D4 "Only entries whose `properties.hardware.reality` is `physical` are devices"; check 6)"""
        self.given_device_listing(simulated_device(PHONE_UDID))

        self.assertRefusedNotConnected(self.acquire(OWNER, "--slot", "20"))

    def test_exits_3_with_slot_20_not_connected__for_kind_ios_device_when_another_phone_is_listed(self):
        """a physical device the spec does not declare is no slot's — `--kind ios-device` is refused with slot 20's reason, not granted the stranger (D4 "a row's device is the one whose udid equals the row's"; D8)"""
        self.given_device_listing(physical_device("22222222-3333333333333333"))

        self.assertRefusedNotConnected(self.acquire(OWNER, "--kind", "ios-device"))


# MARK: - R9 · a device request on a spec with no device row is exit 4 and runs no devicectl (D4, D5)

class NoDeviceRow(LeaseTestCase):

    def test_exits_4_runs_no_devicectl_and_stores_nothing__for_kind_ios_device_on_a_simulator_only_spec(self):
        """with no `ios-device` row there is no device to lease — exit 4, and the listing is not fetched (D5 "Exit 4 is also the answer when the spec has no `ios-device` row"; D4 "fetched only when the spec has an `ios-device` row")"""
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual([], self.devicectl_calls())


if __name__ == "__main__":
    unittest.main()
