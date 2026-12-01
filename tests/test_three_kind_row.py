"""The row, in a pool of three kinds (robolease-021 D8, D20; U2 rows 1 to 3): an `android-emulator`
row may carry `"on_request"`, JSON `true` or `false`, and `status --json` then marks that slot alone;
any other value is the unreadable-spec error naming the row. A row carries only its own kind's
fields: `udid` on a row that is no `ios-device` row, `console_port` or `adb_server_port` on a row
that is no `android-emulator` row, and `runtime_id` on a row that is no simulator row are each that
error naming the row.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s
pool."""
import unittest

from tests.lease_harness import RUNTIME_ID, SECOND_PHONE_UDID, android_row, device_row, row, slot_entry
from tests.three_kind_pool import AVD_4, LETTERED, ThreeKindTestCase, names_the_row, pool_rows


def pool_with(slot, replacement):
    """The pool's rows with `slot`'s row replaced by `replacement`."""
    return [replacement if entry["slot"] == slot else entry for entry in pool_rows()]


# MARK: - Row 1 · `on_request: true` marks slot 14; an ordinary Android slot has no key (D8, D5)

class OnRequestAndroidRow(ThreeKindTestCase):

    def test_marks_slot_14_on_request__for_status_json_on_the_pool(self):
        """slot 14's entry carries `"on_request": true` — without it a reader cannot tell which Android slot only `--slot` reaches (D8 "`on_request` on an Android row … JSON `true` or `false`"; D5 "an on-request entry keeps `\\"on_request\\": true`"; row 1)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIs(True, slot_entry(status, 14).get("on_request"))

    def test_gives_slot_11_no_on_request_key__for_status_json_on_the_pool(self):
        """an ordinary Android slot's entry has no `on_request` key (D5 "an ordinary entry has no `on_request` key"; row 1)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("on_request", slot_entry(status, 11))


# MARK: - Row 2 · any other value of `on_request` is exit 5 naming slot 14 (D8)

class OtherOnRequestValues(ThreeKindTestCase):

    def assertRefusesNamingSlot14(self, value):
        self.given_spec(pool_with(14, android_row(14, AVD_4, 5606, 5704, on_request=value)))

        result = self.status()

        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(names_the_row(result.stderr, 14, AVD_4), result.stderr)

    def test_exits_5_naming_slot_14__for_on_request_the_text_yes(self):
        """`"yes"` is not a JSON true — read loosely it would pick a meaning nobody wrote (D8 "any other value is the unreadable-spec error naming the row"; row 2)"""
        self.assertRefusesNamingSlot14("yes")

    def test_exits_5_naming_slot_14__for_on_request_the_number_1(self):
        """`1` is not a JSON true (D8 "any other value is the unreadable-spec error naming the row"; row 2)"""
        self.assertRefusesNamingSlot14(1)

    def test_exits_5_naming_slot_14__for_on_request_null(self):
        """`null` is neither `true` nor `false` nor absent (D8 "absent or `false` is an ordinary slot; any other value is the unreadable-spec error"; row 2)"""
        self.assertRefusesNamingSlot14(None)


# MARK: - Row 3 · a row carries only its own kind's fields (D20)

class ForeignFields(ThreeKindTestCase):

    def assertRefusesNamingRow(self, slot, name, replacement):
        self.given_spec(pool_with(slot, replacement))

        result = self.status()

        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(names_the_row(result.stderr, slot, name), result.stderr)

    def test_exits_5_naming_slot_11__for_an_android_row_with_udid(self):
        """`udid` is a device row's field — on an Android row it would be read by no one, or by the wrong kind (D20 "`udid` on a row that is no `ios-device` row … the unreadable-spec error naming the row"; row 3)"""
        self.assertRefusesNamingRow(11, "Example_AVD_1",
                                    android_row(11, "Example_AVD_1", 5600, 5701, udid=SECOND_PHONE_UDID))

    def test_exits_5_naming_slot_20__for_a_device_row_with_console_port(self):
        """`console_port` is an Android row's field (D20 "`console_port` or `adb_server_port` on a row that is no `android-emulator` row"; row 3)"""
        self.assertRefusesNamingRow(20, "Example Phone", device_row(udid=LETTERED, console_port=5608))

    def test_exits_5_naming_slot_2__for_a_simulator_row_with_adb_server_port(self):
        """`adb_server_port` is an Android row's field (D20; row 3)"""
        simulator = dict(row(2, "Example Sim 2"), adb_server_port=5706)

        self.assertRefusesNamingRow(2, "Example Sim 2", simulator)

    def test_exits_5_naming_slot_12__for_an_android_row_with_runtime_id(self):
        """`runtime_id` is a simulator row's field (D20 "`model`, `runtime` or `runtime_id` on a row that is no simulator row"; row 3)"""
        self.assertRefusesNamingRow(12, "Example_AVD_2",
                                    android_row(12, "Example_AVD_2", 5602, 5702, runtime_id=RUNTIME_ID))


if __name__ == "__main__":
    unittest.main()
