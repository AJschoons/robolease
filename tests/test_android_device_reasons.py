"""Why a declared phone is unavailable (robolease-014 D4, D6, D7, D11; U1 checks 2, 6 and 7): with a
readable listing, by the first that applies, `not connected` when no line's serial equals the row's,
usable when its state is `device`, `not authorized` for `unauthorized`, `offline` for `offline`, and
`not ready` for every other state; in an `acquire` refusal, exit 3 on slot 30's line, and in
`status`, `unavailable` with the reason. The listing's failures are in `test_android_device_listing`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server. Now is the clock seam,
`CLOCK`."""
import unittest

from tests.android_device_pool import (
    FORMATS_ENTRY, FORMATS_FREE, NOT_AUTHORIZED, NOT_CONNECTED, NOT_READY, OFFLINE, PHONE_SERIAL,
    AndroidDeviceTestCase,
)
from tests.fake_adb_server import device_line, usb_line
from tests.lease_harness import CLOCK, OWNER

# The states D6 reads as `not ready` that check 6 names, and the no-permissions text, whose state is
# several words (D6 "for every other state"; research "a no-permissions text").
NOT_READY_STATES = ("authorizing", "bootloader", "recovery", "detached",
                    "no permissions (missing udev rules? user is in the plugdev group); see [example]")


class PhonePool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed and free; slot 30 `Example Phone`, whose line each test sets.
    No store. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()


# MARK: - R6 · no line whose serial equals the row's: not connected (D4, D6; checks 2, 6)

class NotConnected(PhonePool):

    def test_exits_3_with_slot_30_not_connected__for_slot_30_when_the_server_lists_no_device(self):
        """a phone not in the listing is refused with its reason — the person is told to plug it in, not that the pool is busy (D6 "`not connected` when no line has the serial"; check 6 "No line with the serial: exit 3, `slot 30`, `not connected`")"""
        self.given_listed()

        result = self.acquire(OWNER, "--slot", "30")

        self.assertRefusedWithReason(result, NOT_CONNECTED)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_with_slot_30_not_connected__for_a_listed_serial_differing_only_in_letter_case(self):
        """`example0serial1` is not `EXAMPLE0SERIAL1`: serials are compared exactly (D2 "compared exactly, letter case included"; check 2 "A listed serial differing from the row's only in letter case is not the row's device: exit 3, `not connected`")"""
        self.given_listed(usb_line("example0serial1"))

        result = self.acquire(OWNER, "--slot", "30")

        self.assertRefusedWithReason(result, NOT_CONNECTED)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_with_slot_30_not_connected__for_a_listed_serial_that_starts_with_the_rows(self):
        """a line for `EXAMPLE0SERIAL12` is not the row's phone — a prefix match would lease a stranger as slot 30 (D4 "A row's device is the line whose serial equals the row's")"""
        self.given_listed(usb_line(PHONE_SERIAL + "2"))

        result = self.acquire(OWNER, "--slot", "30")

        self.assertRefusedWithReason(result, NOT_CONNECTED)

    def test_exits_3_with_slot_30_not_connected__for_kind_android_device_when_only_undeclared_devices_are_listed(self):
        """a device the spec does not declare is no slot's — an emulator on the default server or another phone is not granted as slot 30 (D4 "A row's device is the line whose serial equals the row's"; D7)"""
        self.given_listed(usb_line("OTHER0PHONE9"), device_line("emulator-5554", "device"))

        result = self.acquire_phone(OWNER)

        self.assertRefusedWithReason(result, NOT_CONNECTED)
        self.assertEqual([], self.stored_leases())

    def test_shows_slot_30_unavailable_not_connected__for_status_json_when_the_server_lists_no_device(self):
        """`status` shows the reason in "Formats"' entry (D11; check 7 "Each reason of check 6 shows as `unavailable` with its text")"""
        self.given_listed()

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_ENTRY, reason=NOT_CONNECTED), entry)


# MARK: - R6 · state `device` is usable, whatever fields follow it (D4, D6)

class Usable(PhonePool):

    def test_shows_slot_30_free__for_a_line_with_the_serial_and_state_device_and_no_other_field(self):
        """only the serial and the state are read, so a line with nothing after the state is usable (D4 "Only the serial and the state are read"; D6 "usable when its state is `device`")"""
        self.given_listed(device_line(PHONE_SERIAL, "device"))

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_FREE, entry)

    def test_shows_slot_30_free__for_the_phones_line_after_another_devices_line(self):
        """the phone's line is found wherever it stands in the body (D4 "one line per device"; "A row's device is the line whose serial equals the row's")"""
        self.given_listed(usb_line("OTHER0PHONE9", "unauthorized"), usb_line(PHONE_SERIAL))

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_FREE, entry)


# MARK: - R6 · unauthorized: not authorized (D6; checks 6, 7)

class NotAuthorized(PhonePool):

    def setUp(self):
        super().setUp()
        self.given_phone_state("unauthorized")

    def test_exits_3_with_slot_30_not_authorized__for_slot_30(self):
        """a phone that has not accepted this Mac's key is refused naming why — the person must tap the prompt (D6 "`not authorized` for `unauthorized`"; check 6 "State `unauthorized`: `not authorized`")"""
        result = self.acquire(OWNER, "--slot", "30")

        self.assertRefusedWithReason(result, NOT_AUTHORIZED)
        self.assertEqual([], self.stored_leases())

    def test_shows_the_formats_entry__for_status_json(self):
        """`status` shows "Formats"' entry exactly: `unavailable`, `not authorized` (Formats; D11; check 7)"""
        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(FORMATS_ENTRY, entry)


# MARK: - R6 · offline: offline (D6; checks 6, 7)

class Offline(PhonePool):

    def setUp(self):
        super().setUp()
        self.given_phone_state("offline")

    def test_exits_3_with_slot_30_offline__for_kind_android_device(self):
        """an offline phone is refused naming `offline` (D6 "`offline` for `offline`"; check 6)"""
        result = self.acquire_phone(OWNER)

        self.assertRefusedWithReason(result, OFFLINE)
        self.assertEqual([], self.stored_leases())

    def test_shows_slot_30_unavailable_offline__for_status_json(self):
        """`status` shows `unavailable`, `offline` (D11; check 7)"""
        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(dict(FORMATS_ENTRY, reason=OFFLINE), entry)


# MARK: - R6 · every other state: not ready (D6; checks 6, 7)

class NotReady(PhonePool):

    def test_exits_3_with_slot_30_not_ready__for_slot_30_in_each_other_state(self):
        """`authorizing`, `bootloader`, `recovery`, `detached` and a no-permissions text are each `not ready` — none is a phone an agent can use (D6 "`not ready` for every other state"; check 6)"""
        for state in NOT_READY_STATES:
            with self.subTest(state=state):
                self.given_phone_state(state)

                result = self.acquire(OWNER, "--slot", "30")

                self.assertRefusedWithReason(result, NOT_READY)
                self.assertEqual([], self.stored_leases())

    def test_shows_slot_30_unavailable_not_ready__for_status_json_in_each_other_state(self):
        """`status` shows `unavailable`, `not ready` for each (D11; check 7 "Each reason of check 6 shows as `unavailable` with its text")"""
        for state in NOT_READY_STATES:
            with self.subTest(state=state):
                self.given_phone_state(state)

                result, entry = self.slot_30()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(dict(FORMATS_ENTRY, reason=NOT_READY), entry)


if __name__ == "__main__":
    unittest.main()
