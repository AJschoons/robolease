"""The `on_request` key of a spec row (robolease-019 D2, D9; rows 1 to 3): an `ios-simulator` row
may carry it as `true` or `false`, and `status --json` then marks an on-request slot alone; any other
value, and the key on an `ios-device` row, is the unreadable-spec error naming the row.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import unittest

from tests.lease_harness import LeaseTestCase, device_row, on_request_row, row, sim


class RowPool(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 12", 12))

    def entry_of(self, report, slot):
        return next(entry for entry in report["slots"] if entry["slot"] == slot)


# MARK: - Row 1 · true marks an on-request slot; false is an ordinary slot (D2, D9)

class TrueAndFalse(RowPool):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), on_request_row(2, "Example Sim 2", on_request=False),
                         on_request_row(12, "Example Sim 12")])

    def test_marks_slot_12_on_request__for_status_json(self):
        """slot 12's entry carries `"on_request": true` — without it a reader cannot tell which slots only `--slot` reaches (D9; row 1)"""
        result, report = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIs(True, self.entry_of(report, 12).get("on_request"))

    def test_gives_slot_2_no_on_request_key__when_its_row_says_false(self):
        """a row with `false` is ordinary, and its entry is the base's, with no key — a `false` key would change an ordinary slot's entry (D2 "absent or `false` is an ordinary slot"; D9; row 1)"""
        result, report = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn("on_request", self.entry_of(report, 2))


# MARK: - Row 2 · any other value is exit 5 naming the row (D2)

class OtherValues(RowPool):

    def test_exits_5_naming_slot_12__for_on_request_yes_1_or_null(self):
        """a value that is not a JSON true or false is an unreadable spec naming slot 12 — read loosely, `"yes"` or `1` would silently pick a meaning (D2 "Any other value is the unreadable-spec error naming the row"; row 2)"""
        for value in ("yes", 1, None):
            with self.subTest(value=value):
                self.given_spec([row(1, "Example Sim 1"), on_request_row(12, "Example Sim 12", on_request=value)])

                result = self.status()

                self.assertEqual(5, result.returncode, result.stdout)
                self.assertIn("slot 12", result.stderr)


# MARK: - Row 3 · an ios-device row carrying the key, any value, is exit 5 (D2)

class OnADeviceRow(RowPool):

    def test_exits_5_naming_slot_20__for_a_device_row_with_on_request_true_or_false(self):
        """a device row carries no `on_request`, even `false` — a device is always asked for explicitly already (D2 "An `ios-device` row that carries the key, with any value, is the same error"; row 3)"""
        for value in (True, False):
            with self.subTest(value=value):
                self.given_spec([row(1, "Example Sim 1"), device_row(on_request=value)])

                result = self.status()

                self.assertEqual(5, result.returncode, result.stdout)
                self.assertIn("slot 20", result.stderr)


if __name__ == "__main__":
    unittest.main()
