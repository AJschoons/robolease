"""Converge and an AVD that is already there (011's A2, D5, D6; U1 rules C7, C8). An AVD of a row's
name is never changed: no line when its `image.sysdir.1` is the row's image or the row names none,
one line with the AVD's two paths when it differs, exit 0. A `<name>.ini` or `<name>.avd` standing
alone is in the way: nothing is written or removed, a line names the path, exit 1, dry run and
`--apply` alike.

Lines are found by what distinguishes them, never by their sentence (the behaviors file, Q5).
Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, with the fake SDK
and a scratch AVD home, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, CLOCK, OTHER_SYSTEM_IMAGE, SIM_NAME, SIM_SLOT, SYSTEM_IMAGE, AndroidTestCase, android_row,
    both_streams, lines_with, row, sim, tree_of,
)

COMMANDS = ((), ("--apply",))


class ExistingAvdPool(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1` with `system_image`
    `SYSTEM_IMAGE`, installed, as is `OTHER_SYSTEM_IMAGE`; the AVD home made. Each test puts what
    it is about in the AVD home."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_slot_11(system_image=SYSTEM_IMAGE)
        self.android.given_system_image(SYSTEM_IMAGE)
        self.android.given_system_image(OTHER_SYSTEM_IMAGE)
        self.given_avd_home()

    def given_slot_11(self, **extra):
        self.given_spec([row(SIM_SLOT, SIM_NAME), android_row(ANDROID_SLOT, AVD_1, 5600, 5701, **extra)])

    def two_path_lines(self, text):
        """The lines holding both `<home>/Example_AVD_1.ini` and `<home>/Example_AVD_1.avd`."""
        return lines_with(text, str(self.avd_ini(AVD_1)), str(self.avd_folder(AVD_1)))


# MARK: - R7 · an existing AVD is never changed, and is reported only when its image differs (C7, A2, D6)

class ExistingAvd(ExistingAvdPool):

    def test_prints_no_line_for_slot_11_changes_nothing_and_exits_0__when_its_avd_is_on_the_rows_image(self):
        """an AVD on the row's image is the row's device: no line, no change, exit 0 — reporting it would teach the person to ignore the report (C7 "No line when its `image.sysdir.1` is the row's image … exit 0; no file changed"; R7.1; assumed Q3)"""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)
        before = tree_of(self.avd_home)
        for arguments in COMMANDS:
            with self.subTest(arguments=arguments):
                result = self.converge(*arguments)

                self.assertEqual((0, [], before), (result.returncode, lines_with(both_streams(result), AVD_1),
                                                   tree_of(self.avd_home)), result.stdout + result.stderr)

    def test_prints_no_line_for_slot_11_changes_nothing_and_exits_0__when_the_row_names_no_image(self):
        """a row with no image takes whatever AVD has its name (C7 "or the row names none"; R7.2) Declared guard: an image check run against a row that names none, reporting every hand-made AVD."""
        self.given_slot_11()
        self.given_avd_on_disk(AVD_1, OTHER_SYSTEM_IMAGE)
        before = tree_of(self.avd_home)
        for arguments in COMMANDS:
            with self.subTest(arguments=arguments):
                result = self.converge(*arguments)

                self.assertEqual((0, [], before), (result.returncode, lines_with(both_streams(result), AVD_1),
                                                   tree_of(self.avd_home)), result.stdout + result.stderr)

    def test_prints_one_line_with_the_avds_two_paths_and_exits_0__for_converge_when_its_avd_is_on_another_image(self):
        """an AVD on another image is reported with its `.ini` and its folder, for the person to remove, exit 0 — it holds their apps and sign-ins, so converge never removes it (C7 "one report line with the AVD's two paths when it differs; exit 0"; A2; R7.3; assumed Q5)"""
        self.given_avd_on_disk(AVD_1, OTHER_SYSTEM_IMAGE)

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, len(self.two_path_lines(result.stdout)), result.stdout)

    def test_prints_the_two_paths_changes_nothing_and_exits_0__for_converge_apply_when_its_avd_is_on_another_image(self):
        """`--apply` reports it the same and changes no file of it (C7 "no file changed either way"; D6 "Converge never deletes or edits an existing AVD"; R7.4)"""
        self.given_avd_on_disk(AVD_1, OTHER_SYSTEM_IMAGE)
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual((0, 1, before), (result.returncode, len(self.two_path_lines(result.stdout)),
                                          tree_of(self.avd_home)), result.stdout + result.stderr)

    def test_prints_the_two_paths_and_changes_nothing__when_its_avd_has_no_config_ini(self):
        """an AVD whose image cannot be read is reported as one on another image, and left alone (C7; D6; R7.5; assumed Q4)"""
        self.given_avd_on_disk(AVD_1, config=False)
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual((0, 1, before), (result.returncode, len(self.two_path_lines(result.stdout)),
                                          tree_of(self.avd_home)), result.stdout + result.stderr)


# MARK: - R8 · a lone .ini or .avd is in the way: named, nothing changed, exit 1 (C8, D5)

class PathInTheWay(ExistingAvdPool):

    def test_names_the_lone_ini_changes_nothing_and_exits_1__when_only_its_ini_exists(self):
        """a lone `.ini` is named, left as it is, and is exit 1 — writing the folder under it would finish an AVD someone else half-made (C8 "Nothing written or removed; a line says which path is in the way; exit 1"; D5 "It overwrites nothing"; R8.1; assumed Q5)"""
        lone = self.given_lone_avd_ini(AVD_1)
        before = tree_of(self.avd_home)
        for arguments in COMMANDS:
            with self.subTest(arguments=arguments):
                result = self.converge(*arguments)

                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                self.assertTrue(lines_with(both_streams(result), str(lone)), both_streams(result))
                self.assertEqual(before, tree_of(self.avd_home))

    def test_names_the_ini_changes_nothing_and_exits_1__when_its_ini_is_a_folder_beside_a_whole_avd_folder(self):
        """an `.ini` that is not a regular file is not listed, so the AVD beside it is not the lease's and is named in the way, exit 1 — converge reporting it matched would hide a slot that stays `missing` (D9 "One source for converge and the lease"; C8; R8.4)"""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)
        ini = self.avd_ini(AVD_1)
        ini.unlink()
        ini.mkdir()
        before = tree_of(self.avd_home)
        for arguments in COMMANDS:
            with self.subTest(arguments=arguments):
                result = self.converge(*arguments)

                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                self.assertTrue(lines_with(both_streams(result), str(ini)), both_streams(result))
                self.assertEqual(before, tree_of(self.avd_home))

    def test_names_the_lone_avd_folder_changes_nothing_and_exits_1__when_only_its_avd_folder_exists(self):
        """a lone `.avd` folder is named, left as it is, and is exit 1 (C8; D5; R8.2; assumed Q5)"""
        lone = self.given_lone_avd_folder(AVD_1)
        before = tree_of(self.avd_home)
        for arguments in COMMANDS:
            with self.subTest(arguments=arguments):
                result = self.converge(*arguments)

                self.assertEqual(1, result.returncode, result.stdout + result.stderr)
                self.assertTrue(lines_with(both_streams(result), str(lone)), both_streams(result))
                self.assertEqual(before, tree_of(self.avd_home))

    def test_names_the_lone_ini_and_exits_1__when_the_row_names_no_image(self):
        """a lone path is in the way whatever the row names (C8's Given names no image; R8.3, held-out; assumed Q6)"""
        self.given_slot_11()
        lone = self.given_lone_avd_ini(AVD_1)

        result = self.converge()

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertTrue(lines_with(both_streams(result), str(lone)), both_streams(result))


if __name__ == "__main__":
    unittest.main()
