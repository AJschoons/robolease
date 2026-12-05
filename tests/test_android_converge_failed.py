"""A create that cannot be written (011's D5; U1 rule C9): a failed line, no `<name>.ini` left,
exit 1, and only paths this run made removed, so a half-made AVD is never listed. An AVD home that
does not exist is made, with its parents.

The write is made to fail part-way with a macOS access-control entry on the AVD home that refuses
every new file in it and still lets a folder be made (`given_refusing_new_files`): `<name>.avd/`
and its `config.ini` can be written, `<name>.ini` cannot.

Lines are found by what distinguishes them, never by their sentence (the behaviors file, Q5).
Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, with the fake SDK
and a scratch AVD home, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import os
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, CLOCK, FAILED_LINE, SIM_NAME, SIM_SLOT, SYSTEM_IMAGE, AndroidTestCase,
    android_row, both_streams, lines_with, row, sim, tree_of,
)


class FailedCreatePool(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1` with `system_image`
    `SYSTEM_IMAGE`, installed; no AVD of its name."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_spec([row(SIM_SLOT, SIM_NAME),
                         android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)])
        self.android.given_system_image(SYSTEM_IMAGE)

    def failed_lines(self, result):
        return lines_with(both_streams(result), AVD_1, kind=FAILED_LINE)


# MARK: - R9 · a write that fails leaves no .ini and removes only what this run made (C9, D5)

class FailedWrite(FailedCreatePool):

    def test_prints_a_failed_line_leaves_nothing_and_exits_1__when_the_avd_home_cannot_be_written(self):
        """an AVD home that may not be written is a failed create, exit 1, and the home is as it was (C9 "A failed line; no `<name>.ini` left; exit 1"; R9.1; assumed Q5)"""
        self.given_avd_home()
        self.given_unwritable(self.avd_home)
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertTrue(self.failed_lines(result), both_streams(result))
        self.assertEqual((False, before), (self.avd_ini(AVD_1).exists(), tree_of(self.avd_home)))

    def test_removes_only_the_avd_folder_it_made__when_the_ini_cannot_be_written(self):
        """the folder this run made is removed and `Example_AVD_2`, there before, is untouched — a half-made AVD left behind is in the way of every later converge, and removing another would lose the person's apps (C9 "no `<name>.ini` left … only paths this run made are removed"; D5 "A create that fails removes only what this run made"; R9.2)"""
        self.given_avd_on_disk(AVD_2, SYSTEM_IMAGE)
        self.given_refusing_new_files(self.avd_home)
        before = tree_of(self.avd_home)

        self.converge("--apply")

        self.assertEqual((False, False, before), (os.path.lexists(str(self.avd_ini(AVD_1))),
                                                  os.path.lexists(str(self.avd_folder(AVD_1))), tree_of(self.avd_home)))

    def test_prints_a_failed_line_and_exits_1__when_the_ini_cannot_be_written(self):
        """a create that fails part-way is reported as failed, exit 1 — the person would otherwise believe the AVD made (C9 "A failed line; … exit 1"; R9.3; assumed Q5)"""
        self.given_avd_home()
        self.given_refusing_new_files(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertTrue(self.failed_lines(result), both_streams(result))


class MissingAvdHome(FailedCreatePool):

    def test_makes_the_avd_home_with_its_parents_and_creates_the_avd_in_it__for_converge_apply(self):
        """an AVD home not there yet, nor its parents, is made, and the AVD created in it, exit 0 — a fresh machine has no `~/.android/avd` (C9 "An AVD home that does not exist is made, with its parents"; R9.4)"""
        home = self.scratch / "made" / "deeper" / "avd"

        result = self.converge("--apply", env=self.env(ANDROID_AVD_HOME=str(home)))

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual((True, True), (self.avd_ini(AVD_1, home).is_file(),
                                        (self.avd_folder(AVD_1, home) / "config.ini").is_file()))

    def test_prints_a_failed_line_and_exits_1__when_the_avd_homes_parent_cannot_be_written(self):
        """an AVD home that cannot be made is a failed create, exit 1, and nothing is made (C9 "A failed line; … exit 1"; R9.5, held-out; assumed Q5)"""
        locked = self.scratch / "locked"
        locked.mkdir()
        self.given_unwritable(locked)

        result = self.converge("--apply", env=self.env(ANDROID_AVD_HOME=str(locked / "avd")))

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertTrue(self.failed_lines(result), both_streams(result))
        self.assertEqual([], tree_of(locked))


if __name__ == "__main__":
    unittest.main()
