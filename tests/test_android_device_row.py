"""The `android-device` row of the pool spec (robolease-014 D2; U1 check 1): `{"slot", "kind":
"android-device", "name", "serial"}` loads; a `serial` missing, outside 1 to 64 characters of
`[A-Za-z0-9]`, or on two rows, a phone row carrying a key of another kind, and a row of another kind
carrying `serial` are each the base's unreadable-spec error, exit 5, naming the row's slot. Serials
are compared exactly: two that differ only in letter case are two phones.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import (
    PHONE_SERIAL, PHONE_SLOT, AndroidDeviceTestCase, phone_row,
)
from tests.fake_adb_server import usb_line
from tests.lease_harness import (
    ABSENT, AVD_1, CLOCK, MODEL, PHONE_UDID, RUNTIME, RUNTIME_ID, SIM_NAME, android_row, device_row, lines_naming,
    row, sim, slot_entry,
)


class RowPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed; the fake server lists `EXAMPLE0SERIAL1` as `device`. A test
    writes the spec it is about. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_devices(sim(SIM_NAME, 1))
        self.given_listed(usb_line(PHONE_SERIAL))

    def assertRefusesTheSpecNaming(self, slot, result):
        """Exit 5, nothing on standard output, standard error naming `slot` as a whole number, and no
        traceback: the base's unreadable-spec error naming the row."""
        self.assertEqual((5, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(lines_naming(result.stderr, slot), result.stderr)
        self.assertNotIn("Traceback", result.stderr)


# MARK: - R1 · a phone row of slot, kind, name and a serial of 1 to 64 letters and digits loads (D2; check 1)

class PhoneRowLoads(RowPool):

    def test_shows_slot_1_and_slot_30_and_exits_0__for_the_formats_spec(self):
        """the spec of "Formats" loads and `status` lists both rows, slot 30 as `android-device` — a row the reader refuses keeps every phone out of the pool (D2; check 1 "A spec with slot 30's row loads")"""
        self.given_spec([row(1, SIM_NAME), phone_row()])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, PHONE_SLOT], [entry.get("slot") for entry in status["slots"]])
        self.assertEqual("android-device", slot_entry(status, PHONE_SLOT).get("kind"))

    def test_loads__for_a_serial_of_exactly_64_characters(self):
        """64 characters is D2's upper bound, inside it — an off-by-one refuses a legal spec (D2 "1 to 64 characters")"""
        self.given_spec([row(1, SIM_NAME), phone_row(serial="A" * 64)])

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("A" * 64, entry.get("device_id"))

    def test_loads__for_a_serial_of_one_character(self):
        """one character is D2's lower bound, inside it (D2 "1 to 64 characters")"""
        self.given_spec([row(1, SIM_NAME), phone_row(serial="7")])

        result, entry = self.slot_30()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("7", entry.get("device_id"))

    def test_loads_both_rows__for_serials_on_slots_30_and_31_that_differ_only_in_letter_case(self):
        """serials are compared exactly, letter case included — `EXAMPLE0SERIAL1` and `example0serial1` are two phones, unlike two UDIDs (D2 "compared exactly, letter case included"; check 1 "Two rows whose serials differ only in letter case both load")"""
        self.given_spec([row(1, SIM_NAME), phone_row(),
                         phone_row(slot=31, name="Example Phone 2", serial="example0serial1")])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 30, 31], [entry.get("slot") for entry in status["slots"]])


# MARK: - R1 · a serial outside D2's form, or on two rows, is exit 5 naming the slot (D2; check 1)

class SerialRefused(RowPool):

    def test_exits_5_naming_slot_30__for_a_phone_row_with_no_serial(self):
        """a phone row must say which phone it is — without a serial no listing line could match it (D2; check 1 "no `serial`")"""
        self.given_spec([row(1, SIM_NAME), phone_row(serial=ABSENT)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_30__for_a_serial_of_65_characters(self):
        """65 characters is past D2's bound (D2 "1 to 64 characters"; check 1 "a `serial` of 65 characters")"""
        self.given_spec([row(1, SIM_NAME), phone_row(serial="A" * 65)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_30__for_an_empty_serial(self):
        """an empty serial is below D2's bound of 1 (D2 "1 to 64 characters")"""
        self.given_spec([row(1, SIM_NAME), phone_row(serial="")])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_30__for_a_serial_holding_each_character_outside_letters_and_digits(self):
        """`-`, `:`, `.`, `_` and a space are each outside `[A-Za-z0-9]` — a wireless `host:port` serial or an emulator's `emulator-5554` is never a row's, and a space could split a command line (D2 "The form leaves out `:` `.` `-` and `_`"; check 1 "holding `-`, `:`, `.` or a space")"""
        for serial in ("EXAMPLE0-SERIAL1", "EXAMPLE0:SERIAL1", "EXAMPLE0.SERIAL1", "EXAMPLE0_SERIAL1",
                       "EXAMPLE0 SERIAL1"):
            with self.subTest(serial=serial):
                self.given_spec([row(1, SIM_NAME), phone_row(serial=serial)])

                self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_30__for_one_serial_on_slots_30_and_31(self):
        """a serial is on one row only — two slots on one phone would grant it twice (D2 "on one row only"; check 1 "the same `serial` on two rows")"""
        self.given_spec([row(1, SIM_NAME), phone_row(), phone_row(slot=31, name="Example Phone 2")])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())


# MARK: - R1 · a phone row's name follows the base's rules for a name (D2)

class NameRefused(RowPool):

    def test_exits_5_naming_slot_30__for_a_phone_row_with_no_name(self):
        """`name` is the spec's own label and required as for any row (D2 "`name` is the spec's own label under the base's rules for a name")"""
        self.given_spec([row(1, SIM_NAME), phone_row(name=ABSENT)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_30__for_a_phone_row_named_as_slot_1(self):
        """a name is unique in the file under the base's rules, the phone's row included (D2 "under the base's rules for a name")"""
        self.given_spec([row(1, SIM_NAME), phone_row(name=SIM_NAME)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())


# MARK: - R1 · a phone row carries no key of another kind, and no other kind carries `serial` (D2; check 1)

class KeysOfAnotherKind(RowPool):

    def test_exits_5_naming_slot_30__for_a_phone_row_carrying_each_key_d2_refuses(self):
        """each of the eight keys D2 names is refused on a phone row — a `udid` would read as an iOS device, a port or image as an emulator's (D2 "The row carries no `udid`, `model`, `runtime`, `runtime_id`, `on_request`, `console_port`, `adb_server_port` or `system_image`"; check 1)"""
        extras = (
            {"udid": PHONE_UDID},
            {"model": MODEL},
            {"runtime": RUNTIME},
            {"runtime_id": RUNTIME_ID},
            {"on_request": True},
            {"console_port": 5600},
            {"adb_server_port": 5701},
            {"system_image": "android-37.0/google_apis_playstore/arm64-v8a"},
        )
        for extra in extras:
            with self.subTest(key=list(extra)[0]):
                self.given_spec([row(1, SIM_NAME), phone_row(**extra)])

                self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_1__for_a_simulator_row_with_serial(self):
        """a simulator row with `serial` is refused naming its own slot (D2 "a row of another kind with `serial`"; check 1)"""
        self.given_spec([dict(row(1, SIM_NAME), serial=PHONE_SERIAL), phone_row(serial="EXAMPLE0SERIAL2")])

        self.assertRefusesTheSpecNaming(1, self.status())

    def test_exits_5_naming_slot_20__for_an_ios_device_row_with_serial(self):
        """an `ios-device` row with `serial` is refused naming its slot (D2; check 1 "`ios-device` … row with `serial`")"""
        self.given_spec([row(1, SIM_NAME), device_row(serial="EXAMPLE0SERIAL2"), phone_row()])

        self.assertRefusesTheSpecNaming(20, self.status())

    def test_exits_5_naming_slot_11__for_an_emulator_row_with_serial(self):
        """an `android-emulator` row with `serial` is refused naming its slot — its serial is `emulator-<console port>`, never declared (D2; check 1 "emulator row with `serial`")"""
        self.given_spec([row(1, SIM_NAME), android_row(11, AVD_1, 5600, 5701, serial="EXAMPLE0SERIAL2"), phone_row()])
        self.given_avds(AVD_1)

        self.assertRefusesTheSpecNaming(11, self.status())


if __name__ == "__main__":
    unittest.main()
