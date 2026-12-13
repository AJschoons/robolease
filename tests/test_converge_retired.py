"""Retired runtimes (D12, D17; D2.3): an installed, available runtime whose name begins `iOS ` and
that no spec row names — a row naming a runtime by its `runtime_id` when it has one, else by its
name, which covers every runtime of that name; a spec with no rows retires nothing. The dry run
lists each by name, the devices on it that carry no row's name by id only with an
`xcrun simctl delete` line, and for one with no device `xcrun simctl runtime delete <image id>`
from `simctl runtime list -j`; it leaves out a line whose value is outside its form; and converge
runs none of those lines.

A retired runtime is not drift: `--check` neither counts nor prints one (017 D8). The dry run's
line for a retired runtime that shares a row's runtime name also holds its identifier when
that is in its form (017 D9). Such a namesake is the same iOS version as the rows', not an older one,
so the dry run prints no line that would remove it or a device on it (040 D1). The `--check` row
for a retired `iOS 26.2` alone is in `test_converge_check`, with the drift.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime, runtime_image
from tests.lease_harness import (
    CLOCK, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID, LeaseTestCase, device_id, lines_with, row, sim,
)

CONVERGE_COMMAND = "robolease-admin converge"
DELETE_COMMAND = "xcrun simctl delete"
RUNTIME_DELETE_COMMAND = "xcrun simctl runtime delete"

RETIRED = "iOS 26.2"
RETIRED_RUNTIME_ID = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
OLDER = "iOS 25.4"
OLDER_RUNTIME_ID = "com.apple.CoreSimulator.SimRuntime.iOS-25-4"
# Image ids as `simctl runtime list -j` keys them, in the fixture-id form.
IMAGE_ID = "00000000-0000-0000-0000-000000000040"
SECOND_IMAGE_ID = "00000000-0000-0000-0000-000000000041"
OLDER_IMAGE_ID = "00000000-0000-0000-0000-000000000042"
# A runtime identifier outside its form: it holds a `;`.
SHELL_RUNTIME_ID = SECOND_RUNTIME_ID + ";reboot"
RETIRED_LINE = "retired:"
# An image id outside D17's form (`[A-Za-z0-9._-]`, 1 to 128): it holds a `;`.
SHELL_IMAGE_ID = "00000000-0000-0000-0000-000000000043;reboot"


def lines_beginning(text, start, *facts):
    """Lines of `text` that begin with `start` once leading blanks are dropped, holding every one of
    `facts` (assumed Q5)."""
    return [line for line in text.splitlines()
            if line.lstrip().startswith(start) and all(fact in line for fact in facts)]


class RetiredPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, matched by `<1>` and `<2>`. A test adds the runtimes, devices and
    runtime images it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.pool = [sim("Example Sim 1", 1), sim("Example Sim 2", 2)]

    def check(self):
        return self.converge("--check")

    def assertSilent(self, result):
        """Exit 0 and nothing on either stream (D10)."""
        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))


# MARK: - R10 · what is retired: an available `iOS ` runtime no row names, by `runtime_id` or else by name (D12, Language)

class WhatIsRetired(RetiredPool):

    def test_prints_nothing_and_exits_0__for_check_with_no_rows_beside_two_available_ios_runtimes(self):
        """a spec with no rows retires nothing — a fresh `init` would otherwise call every runtime on the Mac retired (D12 "A spec with no rows retires nothing")"""
        self.given_spec([])
        self.given_devices(runtimes=[runtime(RUNTIME, RUNTIME_ID), runtime(RETIRED, RETIRED_RUNTIME_ID)])

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_beside_an_available_watchos_runtime_no_row_names(self):
        """only a runtime whose name begins `iOS ` can be retired — a watchOS runtime is never listed as retired (Language "whose name begins `iOS `"; D12)"""
        self.given_devices(*self.pool, runtimes=[runtime("watchOS 12.0", "com.apple.CoreSimulator.SimRuntime.watchOS-12-0")])

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_beside_an_ios_26_2_runtime_the_listing_marks_unavailable(self):
        """an unavailable runtime is not retired — it is not usable, so it is not "installed, available" (Language "An installed, available runtime"; D8 "available when the listing's `isAvailable` for it is true")"""
        self.given_devices(*self.pool, runtimes=[runtime(RETIRED, RETIRED_RUNTIME_ID, available=False)])

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_only_a_skipped_row_names_ios_26_2(self):
        """a row names its runtime even when it is skipped — a row waiting for its model keeps its runtime from being called retired (D12 "that no spec row names"; D8 skipped "is neither drift nor a failure")"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"),
                         row(3, "Example Sim 3", runtime=RETIRED, model="iPhone 99")])
        self.given_devices(*self.pool, runtimes=[runtime(RETIRED, RETIRED_RUNTIME_ID)])

        self.assertSilent(self.check())


class RetiredByIdentifier(RetiredPool):
    """Two available runtimes named `iOS 27.2`: `RUNTIME_ID`, holding `<1>`, `<2>` and `Example Sim
    9` (`<9>`, no row's name), and `SECOND_RUNTIME_ID` with no device. `runtime list -j` gives
    `IMAGE_ID` for the first and `SECOND_IMAGE_ID` for the second. Retiring the first would print
    a delete line for `<9>`; retiring the second, a runtime delete line for `SECOND_IMAGE_ID`."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID), sim("Example Sim 2", 2, runtime_id=RUNTIME_ID),
                           sim("Example Sim 9", 9, runtime_id=RUNTIME_ID),
                           runtimes=[runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID)])
        self.fake.set_runtime_list({IMAGE_ID: runtime_image(IMAGE_ID, RUNTIME_ID, "27.2"),
                                    SECOND_IMAGE_ID: runtime_image(SECOND_IMAGE_ID, SECOND_RUNTIME_ID, "27.2")})

    def given_rows_with_runtime_id(self):
        self.given_spec([row(1, "Example Sim 1", runtime_id=RUNTIME_ID), row(2, "Example Sim 2", runtime_id=RUNTIME_ID)])

    def test_prints_no_runtime_delete_line__for_a_dry_run_when_every_row_carries_the_first_runtimes_id(self):
        """a namesake with no device gets no runtime delete line — it is the rows' own iOS version, such as the one Xcode ships for one model, not an old one to reclaim (040 D1, the Owner 2026-12-13 "List, no delete lines")"""
        self.given_rows_with_runtime_id()

        result = self.converge()

        self.assertEqual([], lines_with(result.stdout, RUNTIME_DELETE_COMMAND), result.stdout)
        self.assertNotIn(SECOND_IMAGE_ID, result.stdout)
        self.assertNotIn(device_id(9), result.stdout)

    def test_lists_the_namesake_and_prints_no_delete_line_for_its_device__for_a_dry_run_when_a_device_with_no_rows_name_is_on_it(self):
        """the person's device on a namesake is never offered for deletion — a stock simulator of the rows' own iOS version is not the pool's to remove (040 D1, the Owner 2026-12-13 "List, no delete lines")"""
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID), sim("Example Sim 2", 2, runtime_id=RUNTIME_ID),
                           sim("Example Sim 8", 8, runtime_id=SECOND_RUNTIME_ID),
                           runtimes=[runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID)])
        self.given_rows_with_runtime_id()

        result = self.converge()

        self.assertTrue(lines_beginning(result.stdout, RETIRED_LINE, RUNTIME, SECOND_RUNTIME_ID), result.stdout)
        self.assertEqual([], lines_with(result.stdout, DELETE_COMMAND), result.stdout)
        self.assertNotIn(device_id(8), result.stdout)

    def test_prints_nothing_and_exits_0__for_check_when_every_row_carries_the_first_runtimes_id(self):
        """row 22: a second `iOS 27.2` no row's `runtime_id` names is not drift — every session-start check would nag over a runtime the person keeps on purpose (017 D8; A1 "B")"""
        self.given_rows_with_runtime_id()

        self.assertSilent(self.check())

    def test_lists_the_second_runtime_by_name_and_identifier_and_exits_0__for_a_dry_run_when_every_row_carries_the_first_runtimes_id(self):
        """row 23: the dry run names the namesake by its identifier too — its name alone reads as the runtime the rows use (017 D9)"""
        self.given_rows_with_runtime_id()

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertTrue(lines_beginning(result.stdout, RETIRED_LINE, RUNTIME, SECOND_RUNTIME_ID), result.stdout)

    def test_names_ios_27_2_and_nothing_of_its_identifier__for_a_dry_run_when_the_second_runtimes_identifier_holds_a_semicolon(self):
        """row 27: an identifier outside its form is never printed — other agents read this output (017 D9 "when the identifier passes `ios_simulator.is_identifier`"; D17)"""
        self.given_devices(sim("Example Sim 1", 1, runtime_id=RUNTIME_ID), sim("Example Sim 2", 2, runtime_id=RUNTIME_ID),
                           runtimes=[runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SHELL_RUNTIME_ID)])
        self.fake.set_runtime_list({IMAGE_ID: runtime_image(IMAGE_ID, RUNTIME_ID, "27.2"),
                                    SECOND_IMAGE_ID: runtime_image(SECOND_IMAGE_ID, SHELL_RUNTIME_ID, "27.2")})
        self.given_rows_with_runtime_id()

        result = self.converge()

        self.assertTrue(lines_beginning(result.stdout, RETIRED_LINE, RUNTIME), result.stdout)
        self.assertNotIn(SECOND_RUNTIME_ID, result.stdout)
        self.assertNotIn("reboot", result.stdout)

    def test_lists_neither_runtime_as_retired__for_a_dry_run_when_the_rows_carry_no_runtime_id(self):
        """a row with no `runtime_id` names every runtime of its runtime's name, so neither `iOS 27.2` is retired (D12 "else by its `runtime` name, which covers every runtime with that name"; U2 "Remove the `runtime_id`s: neither is")"""
        result = self.converge()

        self.assertEqual([], lines_with(result.stdout, RUNTIME_DELETE_COMMAND), result.stdout)
        self.assertEqual([], lines_with(result.stdout, DELETE_COMMAND), result.stdout)
        self.assertNotIn(SECOND_IMAGE_ID, result.stdout)
        self.assertNotIn(device_id(9), result.stdout)


# MARK: - R11 · the dry run lists each retired runtime, its devices by id, and the lines to remove them; converge runs none (D12, D17)

class RetiredInTheDryRun(RetiredPool):
    """`iOS 26.2` is available and no row names it. `runtime list -j` gives `IMAGE_ID` for it, and
    `SECOND_IMAGE_ID` for iOS 27.2's runtime, which is not retired."""

    def given_retired(self, *devices, image_id=IMAGE_ID):
        self.given_devices(*(self.pool + list(devices)), runtimes=[runtime(RETIRED, RETIRED_RUNTIME_ID)])
        self.fake.set_runtime_list({image_id: runtime_image(image_id, RETIRED_RUNTIME_ID, "26.2"),
                                    SECOND_IMAGE_ID: runtime_image(SECOND_IMAGE_ID, RUNTIME_ID, "27.2")})

    def device_on_retired(self):
        return sim("Example Sim 9", 9, runtime=RETIRED, runtime_id=RETIRED_RUNTIME_ID)

    def test_names_ios_26_2_and_a_line_beginning_xcrun_simctl_delete_with_its_device_id__for_a_dry_run(self):
        """a retired runtime's device with no row's name is listed by id on a delete line for the person to run — converge itself never deletes it (D12 "by id only, with one `xcrun simctl delete` line"; U2; assumed Q5)"""
        self.given_retired(self.device_on_retired())

        result = self.converge()

        self.assertIn(RETIRED, result.stdout)
        self.assertTrue(lines_beginning(result.stdout, DELETE_COMMAND, device_id(9)), result.stdout)

    def test_never_prints_the_devices_name__for_a_dry_run_when_a_device_with_no_rows_name_is_on_a_retired_runtime(self):
        """the person's device is printed by its id and never its name — a name is free text anyone can set, and other agents read this output (D6 "by its id and never its name"; D17; U2 "the device's own name appears nowhere in the output")"""
        self.given_retired(self.device_on_retired())

        result = self.converge()

        self.assertNotIn("Example Sim 9", result.stdout + "\n" + result.stderr)

    def test_prints_no_runtime_delete_line__for_a_dry_run_when_the_retired_runtime_still_has_a_device(self):
        """a runtime with a device on it gets no runtime delete line — removing it would strand the device (D12 "for a retired runtime with no device, `xcrun simctl runtime delete`")"""
        self.given_retired(self.device_on_retired())

        result = self.converge()

        self.assertEqual([], lines_with(result.stdout, RUNTIME_DELETE_COMMAND), result.stdout)

    def test_prints_xcrun_simctl_runtime_delete_with_the_image_id_of_ios_26_2__for_a_dry_run_when_no_device_is_on_it(self):
        """a retired runtime with no device gets the runtime delete line for its own image, found by its identifier — another image's id would remove a runtime still in use (D12 "the image id being the key … whose `runtimeIdentifier` is that runtime's `identifier`"; U2)"""
        self.given_retired()

        result = self.converge()

        self.assertTrue(lines_with(result.stdout, RUNTIME_DELETE_COMMAND, IMAGE_ID), result.stdout)
        self.assertEqual([], lines_with(result.stdout, SECOND_IMAGE_ID), result.stdout)

    def test_prints_no_runtime_delete_line_and_still_names_ios_26_2__for_a_dry_run_when_its_image_id_holds_a_semicolon(self):
        """an image id outside its form never reaches a printed command — a person pasting it would run what follows the `;` (D17 "A value outside its form is left out, and a command line that would need it is not printed"; U2)"""
        self.given_retired(image_id=SHELL_IMAGE_ID)

        result = self.converge()

        self.assertEqual([], lines_with(result.stdout, RUNTIME_DELETE_COMMAND), result.stdout)
        self.assertNotIn("reboot", result.stdout)
        self.assertIn(RETIRED, result.stdout)

    def test_names_ios_26_2_without_its_identifier_and_exits_0__for_a_dry_run(self):
        """row 25: a retired runtime whose name no row uses is printed by name alone, with no identifier (017 D9)"""
        self.given_retired()

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertTrue(lines_beginning(result.stdout, RETIRED_LINE, RETIRED), result.stdout)
        self.assertNotIn(RETIRED_RUNTIME_ID, result.stdout)

    def test_exits_1_naming_the_row_to_create_and_not_ios_26_2__for_check_when_slot_2s_device_is_not_listed(self):
        """row 26: beside real drift, `--check` names the drift and still leaves the retired runtime out (017 D8 "does not print one")"""
        self.pool = [sim("Example Sim 1", 1)]
        self.given_retired()

        result = self.check()

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn("Example Sim 2", result.stdout)
        self.assertIn(CONVERGE_COMMAND, result.stdout)
        self.assertNotIn(RETIRED, result.stdout)

    def test_records_no_delete_and_no_runtime_delete__for_apply_or_check_beside_two_retired_runtimes(self):
        """converge prints the removal lines and runs none of them, in any mode — removing a runtime or the person's device is theirs to do (D12 "Converge runs none of those lines"; Out of scope "deleting a retired runtime or any device on one"; U2 "No such call is recorded")"""
        self.given_devices(*(self.pool + [self.device_on_retired()]),
                           runtimes=[runtime(RETIRED, RETIRED_RUNTIME_ID), runtime(OLDER, OLDER_RUNTIME_ID)])
        self.fake.set_runtime_list({IMAGE_ID: runtime_image(IMAGE_ID, RETIRED_RUNTIME_ID, "26.2"),
                                    OLDER_IMAGE_ID: runtime_image(OLDER_IMAGE_ID, OLDER_RUNTIME_ID, "25.4")})

        self.converge("--apply")
        self.check()

        self.assertEqual(([], []), (self.deletes(), self.runtime_deletes()))

    # MARK: - R12 · a retired runtime alone leaves plain converge's exit status 0 (D9)

    def test_exits_0__for_a_dry_run_when_the_only_finding_is_a_retired_runtime(self):
        """plain converge exits 1 only for what D9 lists, and a retired runtime is not on it (D9 "Exit 1 when anything is waiting, duplicated, ambiguous or failed; else 0"; assumed Q3)"""
        self.given_retired()

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()
