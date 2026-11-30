"""The `ios-device` row of the pool spec (robolease-013 D2; U1 check 1): `{"slot", "kind":
"ios-device", "name", "udid"}` loads; a `udid` missing, outside 1 to 64 characters of
`[A-Za-z0-9-]`, or on two rows in any letter case, a device row carrying `model`, `runtime` or
`runtime_id`, and a simulator row carrying `udid` are each the base's unreadable-spec error, exit 5,
naming the row's slot.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import physical_device
from tests.lease_harness import (
    ABSENT, CLOCK, MODEL, PHONE_SLOT, PHONE_UDID, RUNTIME, RUNTIME_ID, LeaseTestCase, device_row, lines_naming,
    row, sim, slot_entry,
)


class RowPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed; the phone with `PHONE_UDID` listed, paired,
    Developer Mode on, connected. A test writes the spec it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(physical_device(PHONE_UDID))

    def assertRefusesTheSpecNaming(self, slot, result):
        """Exit 5, nothing on standard output, standard error naming `slot` as a whole number, and
        no traceback: the base's unreadable-spec error naming the row (`spec._row`)."""
        self.assertEqual((5, ""), (result.returncode, result.stdout), result.stderr)
        self.assertTrue(lines_naming(result.stderr, slot), result.stderr)
        self.assertNotIn("Traceback", result.stderr)


# MARK: - R1 · a device row of slot, kind, name and a udid of 1 to 64 characters loads (D2; check 1)

class DeviceRowLoads(RowPool):

    def test_shows_slot_1_and_slot_20_and_exits_0__for_the_formats_spec(self):
        """the spec of "Formats" loads and `status` lists both rows — a device row the reader refuses keeps every phone out of the pool (D2; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row()])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, PHONE_SLOT], [entry.get("slot") for entry in status["slots"]])
        self.assertEqual("ios-device", slot_entry(status, PHONE_SLOT).get("kind"))

    def test_loads__for_a_udid_of_exactly_64_characters(self):
        """a 64-character udid is inside D2's bound — an off-by-one refuses a legal spec (D2 "1 to 64 characters")"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="a" * 64)])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("a" * 64, slot_entry(status, PHONE_SLOT).get("device_id"))

    def test_loads__for_a_udid_of_one_character(self):
        """a one-character udid is inside D2's bound — the lower edge of "1 to 64" (D2)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="a")])

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("a", slot_entry(status, PHONE_SLOT).get("device_id"))


# MARK: - R2 · a device row without a udid in D2's form is exit 5 naming its slot (D2; check 1)

class DeviceRowUdidRefused(RowPool):

    def test_exits_5_naming_slot_20__for_a_device_row_with_no_udid(self):
        """a device row must say which device it is — without a udid nothing could match it (D2; check 1 "no `udid`")"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid=ABSENT)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_a_udid_of_65_characters(self):
        """65 characters is past D2's bound — a udid that long is not one, and is printed to other callers (D2; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="a" * 65)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_a_udid_with_a_space(self):
        """a space is outside `[A-Za-z0-9-]` — a udid with one could split a command line it is put on (D2; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="00000000 1111111111111111")])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_an_empty_udid(self):
        """an empty udid is below D2's bound of 1 — it would match no device and name none (D2 "1 to 64 characters")"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="")])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_one_udid_on_slots_20_and_21(self):
        """a udid is on one row only — two slots on one phone would grant it twice (D2 "on one row only"; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(),
                         device_row(slot=21, name="Example Phone 2", udid=PHONE_UDID)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_udids_on_slots_20_and_21_that_differ_only_in_letter_case(self):
        """udids are compared without letter case — `aaaa…` and `AAAA…` are one phone (D2 "compared without regard to letter case"; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(udid="aaaaaaaa-bbbbbbbbbbbbbbbb"),
                         device_row(slot=21, name="Example Phone 2", udid="AAAAAAAA-BBBBBBBBBBBBBBBB")])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())


# MARK: - R3 · a device row carries no simulator key, and a simulator row no udid (D2; check 1)

class RowKeysOfTheOtherKind(RowPool):

    def test_exits_5_naming_slot_20__for_a_device_row_with_model(self):
        """a device row carries no `model` — the brief settles that a phone is named by udid alone (D2 "carries no `model`"; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(model=MODEL)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_a_device_row_with_runtime(self):
        """a device row carries no `runtime` — a runtime on it would read as a simulator row (D2; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(runtime=RUNTIME)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_20__for_a_device_row_with_runtime_id(self):
        """a device row carries no `runtime_id` (D2; check 1)"""
        self.given_spec([row(1, "Example Sim 1"), device_row(runtime_id=RUNTIME_ID)])

        self.assertRefusesTheSpecNaming(PHONE_SLOT, self.status())

    def test_exits_5_naming_slot_1__for_a_simulator_row_with_udid(self):
        """a simulator row with `udid` is refused naming its own slot — the key would be read as a phone's (D2 "a simulator row with `udid`"; check 1)"""
        simulator = dict(row(1, "Example Sim 1"), udid=PHONE_UDID)
        self.given_spec([simulator, device_row()])

        self.assertRefusesTheSpecNaming(1, self.status())


if __name__ == "__main__":
    unittest.main()
