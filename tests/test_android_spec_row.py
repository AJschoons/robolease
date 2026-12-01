"""The Android spec row (D2): `{"slot", "kind": "android-emulator", "name", "console_port",
"adb_server_port"}`, each key in its form, each port on one row only, no `model`, `runtime` or
`runtime_id`; an `ios-simulator` row carries neither port. A row outside the form is 001's D14
error naming the row, exit 5, here from `status`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`."""
import re
import unittest

from tests.lease_harness import (
    ANDROID_KIND, AVD_1, AVD_2, CLOCK, AndroidTestCase, android_row, row, sim, slot_entry,
)


class SpecRowPool(AndroidTestCase):
    """`Example Sim 1` listed as `<1>`, `Example_AVD_1` listed; the spec is each test's."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_devices(sim("Example Sim 1", 1))
        self.given_avds(AVD_1, AVD_2)

    def given_android_rows(self, *rows):
        self.given_spec([row(1, "Example Sim 1")] + list(rows))

    def assertRefusesNamingRow(self, result, *rows):
        """Exit 5, no traceback, and one of `rows`, each (slot, name), on standard error by its slot
        or its name (001's D14; 001's assumed Q47)."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        named = [slot for slot, name in rows
                 if re.search(r"(?<![\w.-])%d(?![\w.])" % slot, result.stderr) or name in result.stderr]
        self.assertTrue(named, result.stderr)

    def assertLoads(self, outcome, slot):
        result, status = outcome
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(ANDROID_KIND, slot_entry(status, slot)["kind"])


# MARK: - R1 · an Android row loads only in D2's form, and is exit 5 naming the row otherwise (D2)

class AndroidRowLoads(SpecRowPool):

    def test_loads_both_rows__for_the_formats_spec(self):
        """the Formats spec loads: `status --json` exits 0 with slot 1 a simulator and slot 11 an emulator — the brief's own example must be a valid pool (D2; Formats; U1 "The Formats spec loads")"""
        self.given_android_rows(android_row(11, AVD_1, 5600, 5701))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("ios-simulator", ANDROID_KIND),
                         (slot_entry(status, 1)["kind"], slot_entry(status, 11)["kind"]))

    def test_loads__for_console_port_5600_and_5682_the_two_ends_of_its_range(self):
        """5600 and 5682 are both in the form — a pool at either end of the emulator's ports must load (D2 "an even whole number from 5600 to 5682"; U1 "`console_port` 5600 and 5682 load")"""
        for console_port in (5600, 5682):
            with self.subTest(console_port=console_port):
                self.given_android_rows(android_row(11, AVD_1, console_port, 5701))

                self.assertLoads(self.status_json(), 11)

    def test_loads__for_adb_server_port_1024_5553_5684_and_65535_the_edges_of_its_form(self):
        """1024 and 65535 are the range's ends, 5553 and 5684 the ports either side of the excluded block — refusing them would refuse a valid pool (D2 "a whole number from 1024 to 65535, not 5037 and not from 5554 to 5683")"""
        for adb_server_port in (1024, 5553, 5684, 65535):
            with self.subTest(adb_server_port=adb_server_port):
                self.given_android_rows(android_row(11, AVD_1, 5600, adb_server_port))

                self.assertLoads(self.status_json(), 11)

    def test_loads__for_a_name_of_64_characters_from_the_whole_form(self):
        """a 64-character name of letters, digits, `.`, `_` and `-` is in the form — the longest valid AVD name must load (D2 "`name` is 1 to 64 characters of `[A-Za-z0-9._-]`")"""
        name = ("Example_AVD-1." + "a" * 64)[:64]
        self.given_android_rows(android_row(11, name, 5600, 5701))

        self.assertLoads(self.status_json(), 11)


class AndroidRowRefused(SpecRowPool):

    def test_exits_5_naming_the_row__for_a_console_port_outside_its_form(self):
        """5599 below the range, 5601 odd, 5684 above it, text, and no key at all are each refused — the port is the serial and the emulator's `-port` (D2 "an even whole number from 5600 to 5682"; U1 "`console_port` 5599, 5601, 5684, `"5600"` and absent")"""
        for label, extra in (("5599", {"console_port": 5599}), ("5601", {"console_port": 5601}),
                             ("5684", {"console_port": 5684}), ('"5600"', {"console_port": "5600"})):
            with self.subTest(label):
                refused = android_row(11, AVD_1, 5600, 5701)
                refused.update(extra)
                self.given_android_rows(refused)

                self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1))
        with self.subTest("absent"):
            absent = android_row(11, AVD_1, 5600, 5701)
            del absent["console_port"]
            self.given_android_rows(absent)

            self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1))

    def test_exits_5_naming_the_row__for_an_adb_server_port_outside_its_form(self):
        """5037 the default server, 5554 and 5683 the ends of the emulators' block, 5600, 1023, 65536, text, and no key are each refused — a pool server on 5037 or among the emulators' ports would reach another person's adb (D2 "from 1024 to 65535, not 5037 and not from 5554 to 5683"; U1 "`adb_server_port` 5037, 5600, 5683, 1023, 65536 and absent")"""
        for adb_server_port in (5037, 5554, 5600, 5683, 1023, 65536, "5701"):
            with self.subTest(adb_server_port=adb_server_port):
                self.given_android_rows(android_row(11, AVD_1, 5600, adb_server_port))

                self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1))
        with self.subTest("absent"):
            absent = android_row(11, AVD_1, 5600, 5701)
            del absent["adb_server_port"]
            self.given_android_rows(absent)

            self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1))

    def test_exits_5_naming_the_row__for_a_name_outside_its_form(self):
        """a name holding a space, of 65 characters, or empty is refused — the name reaches `emulator -avd` and every printed line (D2 "1 to 64 characters of `[A-Za-z0-9._-]`"; U1 "a `name` holding a space, or of 65 characters")"""
        for name in ("Example AVD 1", "a" * 65, ""):
            with self.subTest(name=name):
                self.given_android_rows(android_row(11, name, 5600, 5701))

                self.assertRefusesNamingRow(self.status("--json"), (11, "\0never-on-stderr"))

    def test_exits_5_naming_the_row__for_an_android_row_with_model_runtime_or_runtime_id(self):
        """`model`, `runtime` and `runtime_id` mean nothing for an AVD, so a row carrying one is refused (D2 "The row carries no `model`, `runtime` or `runtime_id`; one that does … is 001's D14 error naming the row"; U1 "an Android row with `model`, with `runtime`")"""
        for extra in ({"model": "Pixel 9"}, {"runtime": "Android 16"},
                      {"runtime_id": "com.example.runtime.Android-16"}):
            with self.subTest(extra=extra):
                self.given_android_rows(android_row(11, AVD_1, 5600, 5701, **extra))

                self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1))

    def test_exits_5_naming_a_row__for_two_android_rows_sharing_a_console_port(self):
        """slots 11 and 12 both on console port 5600 is refused — two emulators cannot take one port (D2 "Each of the two ports is on one row only"; U1 "two Android rows sharing a `console_port`")"""
        self.given_android_rows(android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5600, 5702))

        self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1), (12, AVD_2))

    def test_exits_5_naming_a_row__for_two_android_rows_sharing_an_adb_server_port(self):
        """slots 11 and 12 both behind server 5701 is refused — one slot's `kill-server` would end the other's server (D2 "Each of the two ports is on one row only"; U1 "or an `adb_server_port`")"""
        self.given_android_rows(android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5602, 5701))

        self.assertRefusesNamingRow(self.status("--json"), (11, AVD_1), (12, AVD_2))

    def test_exits_5_naming_the_row__for_a_simulator_row_with_either_port(self):
        """an `ios-simulator` row with `console_port` or `adb_server_port` is refused — a simulator has neither (D2 "An `ios-simulator` row is read as at the base and may carry neither port"; U1 "a simulator row with `console_port`")"""
        for extra in ({"console_port": 5602}, {"adb_server_port": 5702}):
            with self.subTest(extra=extra):
                simulator = row(2, "Example Sim 2")
                simulator.update(extra)
                self.given_android_rows(android_row(11, AVD_1, 5600, 5701), simulator)

                self.assertRefusesNamingRow(self.status("--json"), (2, "Example Sim 2"))

    def test_exits_5__for_a_spec_of_one_android_row_and_no_default_runtime(self):
        """`default_runtime` is still required, Android rows or not (D2 "`default_runtime` stays required"; Out of scope "A spec with Android rows only still needs `default_runtime`")"""
        self.given_json(self.spec_path, {"schema": 1, "devices": [android_row(11, AVD_1, 5600, 5701)]})

        result = self.status("--json")

        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
