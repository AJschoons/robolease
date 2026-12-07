"""`robolease acquire` for a physical Android device (robolease-014 D3, D5, D7, D8; U1 checks 2 to
5): a grant by `--kind android-device` and by `--slot 30` in "Formats"' lease shape, its
`adb_server_port` 5037 whatever port the listing was read from; requests of other kinds that never
get the phone and never read the listing; the usage errors of D3; a phone held by another owner;
and a spec with no `android-device` row, exit 4.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server. Now is the clock seam,
`CLOCK`."""
import unittest

from tests.android_device_pool import (
    FORMATS_LEASE, PHONE_KIND, PHONE_SERIAL, PHONE_SLOT, AndroidDeviceTestCase, phone_lease,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    ANDROID_KIND, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, device_id, lease, row, sim, slot_lines_with,
)


class PhonePool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed and free; slot 30 `Example Phone`, listed `device`. No store
    until a test seeds one. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()


# MARK: - R2 · a request by kind or by slot is granted the phone in "Formats"' lease shape (D3, D8; check 2)

class GrantByKindAndSlot(PhonePool):

    def test_prints_and_stores_the_formats_lease__for_kind_android_device(self):
        """`--kind android-device` leases slot 30 in exactly "Formats"' shape — `device_id` and `serial` the serial, `runtime` null, `adb_server_port` 5037 — and stores it (D8; check 2 "exits 0 and prints the lease of \"Formats\"")"""
        result = self.acquire_phone(OWNER, "--cwd", "/work/app")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_LEASE, self.printed_lease(result))
        self.assertEqual([FORMATS_LEASE], self.stored_leases())

    def test_prints_and_stores_the_formats_lease__for_slot_30_on_a_fresh_store(self):
        """`--slot 30` is the same grant as a kind request (D3 "`--slot N` reaches an `android-device` slot as it reaches any slot"; check 2 "`acquire --slot 30 --owner a` on a fresh store prints the same lease")"""
        result = self.acquire(OWNER, "--slot", "30", "--cwd", "/work/app")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_LEASE, self.printed_lease(result))
        self.assertEqual([FORMATS_LEASE], self.stored_leases())

    def test_prints_adb_server_port_5037__when_the_listing_is_read_from_the_seams_port(self):
        """the seam moves only where the listing is read: the lease names the default server, 5037, which is what a holder's `adb -P` must reach (D8 "`adb_server_port`, 5037"; D4 "The port is the constant 5037, with a test seam")"""
        self.assertNotEqual(5037, self.adb_server.port)

        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(5037, self.printed_lease(result).get("adb_server_port"))

    def test_leases_slot_30_and_not_the_free_simulator__for_kind_android_device(self):
        """a phone request sees only phone slots — slot 1 is free and lower, and is still not granted (D3 "A request sees only slots of its kind")"""
        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((30, PHONE_KIND), (self.printed_lease(result).get("slot"),
                                            self.printed_lease(result).get("kind")))

    def test_asks_the_server_for_host_devices_l_and_nothing_else__for_kind_android_device(self):
        """the listing is the default server's answer to `host:devices-l`, and no other service is asked of the server every tool shares (D4 "send `host:devices-l` framed as four hex digits of length and the text"; D10 "Nothing is done to … the server")"""
        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"host:devices-l"}, set(self.adb_server.requests()))

    def test_runs_no_adb__for_a_granted_kind_android_device(self):
        """the grant runs no `adb` process: an `adb` client that finds no server, or one of another version, starts or kills the person's server (D4 "RoboLease runs no `adb` process for this kind"; D10)"""
        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.adb_calls())


# MARK: - R3 · a request of another kind never gets the phone and never reads the listing (D3, D4; check 3)

class OtherRequestsNeverGetThePhone(PhonePool):

    def test_leases_slot_1_and_connects_to_no_adb_server__for_a_bare_acquire(self):
        """a bare `acquire` is a simulator request: slot 1, and the default server is not asked — the session-start hook makes this request (D3; D4 "fetched only … by an `acquire` or `run` of kind `android-device`"; check 3)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, device_id(1)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))
        self.assertEqual(0, self.connections())

    def test_exits_3_leaving_slot_30_free_and_connecting_to_no_adb_server__for_a_bare_acquire_with_slot_1_held(self):
        """with slot 1 held by another owner a bare `acquire` is refused — falling back to the free phone would hand hardware to a request that never asked (D3; check 3 "it is exit 3 and slot 30 stays free")"""
        theirs = lease(1, SIM_NAME, 1, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(theirs)

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([theirs], self.stored_leases())
        self.assertEqual(0, self.connections())

    def test_exits_4_and_connects_to_no_adb_server__for_kind_android_emulator_on_a_spec_with_no_emulator_row(self):
        """an emulator request sees no phone: with no `android-emulator` row it is exit 4, not slot 30 (D3 "`--kind android-emulator` … never get a phone"; check 3 "`acquire --kind android-emulator` on this spec is exit 4")"""
        result = self.acquire(OWNER, "--kind", ANDROID_KIND)

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(0, self.connections())


# MARK: - R4 · D3's usage errors are exit 2 with the store as it was (D3; check 4)

class Usage(PhonePool):
    """A store holding another owner's simulator lease, so a usage error has a store to leave alone."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(1, SIM_NAME, 1, owner=OTHER_OWNER, clock=CLOCK))

    def test_exits_2_and_leaves_the_store_untouched__for_each_line_d3_refuses(self):
        """a runtime asked of a phone, and a kind that is not the slot's, are usage errors — read as another request they would lease the wrong device (D3 "`--runtime` with `--kind android-device` is exit 2", "A request has one kind"; check 4)"""
        lines = (
            ("--kind", PHONE_KIND, "--runtime", "iOS 27.2"),
            ("--kind", ANDROID_KIND, "--slot", "30"),
            ("--kind", PHONE_KIND, "--slot", "1"),
        )
        for arguments in lines:
            with self.subTest(arguments=arguments):
                before = self.store_snapshot()

                result = self.acquire(OWNER, *arguments)

                self.assertEqual((2, ""), (result.returncode, result.stdout), result.stderr)
                self.assertEqual(before, self.store_snapshot())


# MARK: - R5 · a phone held by another owner is exit 3 naming the holder (D7; check 5)

class HeldByAnother(PhonePool):
    """Slot 30 held by `session-def` (a's `b`), its phone listed."""

    def setUp(self):
        super().setUp()
        self.theirs = phone_lease(owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.theirs)

    def test_exits_3_naming_the_holder_on_slot_30s_line__for_slot_30(self):
        """`--slot 30` while another owner holds it is refused naming who holds it, the lease unchanged (D7; check 5 "name the holder as the base's exhausted message does")"""
        result = self.acquire(OWNER, "--slot", "30")

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, PHONE_SLOT, OTHER_OWNER), result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())

    def test_exits_3_naming_the_holder_on_slot_30s_line__for_kind_android_device(self):
        """`--kind android-device` with the only phone held is refused naming the holder, not granted the free simulator (D3, D7; check 5)"""
        result = self.acquire_phone(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(slot_lines_with(result.stderr, PHONE_SLOT, OTHER_OWNER), result.stderr)
        self.assertEqual([self.theirs], self.stored_leases())


# MARK: - R18 · a phone request on a spec with no `android-device` row is exit 4 and reads no listing (D4, D5)

class NoPhoneRow(AndroidDeviceTestCase):

    def test_exits_4_storing_nothing_and_connecting_to_no_adb_server__for_kind_android_device_on_a_simulator_only_spec(self):
        """with no `android-device` row there is no phone to lease — exit 4, and the default server is not asked (D5 "Exit 4 is also the answer when the spec has no `android-device` row"; D4 "fetched only when the spec has an `android-device` row")"""
        self.given_clock(CLOCK)
        self.given_spec([row(1, SIM_NAME)])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_listed(usb_line(PHONE_SERIAL))

        result = self.acquire_phone(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual(([], 0), (self.stored_leases(), self.connections()))


if __name__ == "__main__":
    unittest.main()
