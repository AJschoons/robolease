"""What `robolease-admin converge` does for an Android row with no AVD of its name (011's D5, D7,
D8; U1 rules C3 to C6): with its image installed, the dry run says it would create the AVD from
that image and writes nothing, and `--apply` writes `<name>.avd/config.ini` and `<name>.ini` in the
AVD home, says so, and the slot is then listed and free; the `config.ini` names the image, the CPU
its last part implies and `hw.sdCard=no`. A row whose image is not installed, or whose image's last
part is neither `arm64-v8a` nor `x86_64`, is skipped; a row with no image and no AVD is reported.
Each exits 0.

Lines are found by what distinguishes them, never by their sentence (the behaviors file, Q5).
Every command runs as `bin/robolease-admin` (and `bin/robolease`) under
`tests.support.scratch_env`, with the fake SDK and a scratch AVD home, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, CLOCK, CREATE_LINE, OTHER_SYSTEM_IMAGE, SIM_NAME, SIM_SLOT, SKIPPED_LINE,
    SYSTEM_IMAGE, X86_SYSTEM_IMAGE, AndroidTestCase, android_row, ini_values, lines_naming, lines_with, row, sim,
    slot_entry, tree_of,
)

ARMEABI_SYSTEM_IMAGE = "android-37.0/google_apis/armeabi-v7a"
MISSING_SYSTEM_IMAGE = "android-35.0/google_apis/arm64-v8a"


class AndroidCreatePool(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1` on 5600 behind 5701 with
    `system_image` `SYSTEM_IMAGE`, installed; the AVD home made and empty."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_slot_11(system_image=SYSTEM_IMAGE)
        self.android.given_system_image(SYSTEM_IMAGE)
        self.given_avd_home()

    def given_slot_11(self, **extra):
        self.given_spec([row(SIM_SLOT, SIM_NAME), android_row(ANDROID_SLOT, AVD_1, 5600, 5701, **extra)])

    def written_config(self):
        return ini_values(self.avd_folder(AVD_1) / "config.ini")


# MARK: - R3 · the dry run says it would create the AVD from its image; --apply creates it (C3, C4)

class DryRunCreate(AndroidCreatePool):

    def test_prints_one_would_create_line_for_slot_11_naming_its_image_and_exits_0__for_converge(self):
        """one line, naming slot 11, `Example_AVD_1` and its image, says it would create it, and the dry run exits 0 — a plan that hides the image leaves the person guessing what will boot (C3 "One line that it would create the AVD from that image; exit 0"; R3.1; assumed Q5)"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        named = lines_with(result.stdout, AVD_1)
        self.assertEqual(1, len(named), result.stdout)
        self.assertEqual(named, lines_with(named[0], "would", SYSTEM_IMAGE, kind=CREATE_LINE))
        self.assertEqual(named, lines_naming(named[0], ANDROID_SLOT))

    def test_writes_nothing_in_the_avd_home__for_converge(self):
        """the dry run leaves the AVD home as it was (C3 "nothing written"; R3.2)"""
        before = tree_of(self.avd_home)

        self.converge()

        self.assertEqual(before, tree_of(self.avd_home))

    def test_makes_no_avd_home__for_converge_when_the_avd_home_does_not_exist(self):
        """a dry run does not even make the AVD home (C3 "nothing written"; R3.3, held-out)"""
        absent = self.scratch / "no-avd-home-yet"

        self.converge(env=self.env(ANDROID_AVD_HOME=str(absent)))

        self.assertIsNone(tree_of(absent))


class ApplyCreate(AndroidCreatePool):

    def test_writes_the_avd_folders_config_ini_and_its_ini_in_the_avd_home__for_converge_apply(self):
        """`--apply` writes both files of the AVD in the AVD home (C4 "`<name>.avd/config.ini` and `<name>.ini` exist under the AVD home"; R3.4)"""
        self.converge("--apply")

        self.assertEqual((True, True), ((self.avd_folder(AVD_1) / "config.ini").is_file(),
                                        self.avd_ini(AVD_1).is_file()))

    def test_prints_a_created_line_for_slot_11_and_exits_0__for_converge_apply(self):
        """a "created" line names slot 11 and `Example_AVD_1`, and `--apply` exits 0 (C4 "a \\"created\\" line"; C3–C7 exit 0; R3.5; assumed Q5)"""
        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        created = lines_with(result.stdout, AVD_1, "created", without=("would",))
        self.assertEqual(1, len(created), result.stdout)
        self.assertEqual(created, lines_naming(created[0], ANDROID_SLOT))

    def test_shows_slot_11_free_on_example_avd_1__in_status_json_after_converge_apply(self):
        """the AVD converge made is listed and leasable — an AVD the lease does not see is one the person must make again (C4 "the row's slot is then listed and free"; R3.6; assumed Q12)"""
        self.converge("--apply")

        _, status = self.status_json()

        self.assertEqual(("free", AVD_1), (slot_entry(status, ANDROID_SLOT)["state"],
                                           slot_entry(status, ANDROID_SLOT)["device_id"]))

    def test_creates_both_avds__for_converge_apply_with_two_rows_to_create(self):
        """each row with no AVD is created, each with its own "created" line (C4, per row; R3.7, held-out)"""
        self.given_spec([row(SIM_SLOT, SIM_NAME),
                         android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE),
                         android_row(12, AVD_2, 5602, 5702, system_image=SYSTEM_IMAGE)])

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((True, True), (self.avd_ini(AVD_1).is_file(), self.avd_ini(AVD_2).is_file()))
        self.assertEqual((1, 1), (len(lines_with(result.stdout, AVD_1, "created", without=("would",))),
                                  len(lines_with(result.stdout, AVD_2, "created", without=("would",)))))


# MARK: - R4 · the config.ini names the image, the CPU and hw.sdCard=no; the .ini points at the folder (D8)

class ConfigWritten(AndroidCreatePool):

    def test_names_the_rows_image_as_image_sysdir_1__in_the_written_config_ini(self):
        """`image.sysdir.1` is `system-images/android-37.0/google_apis_playstore/arm64-v8a/`, Android's own form — another image boots another system (D8 "it names the row's image (`image.sysdir.1`)"; R4.1; assumed Q1)"""
        self.converge("--apply")

        self.assertEqual("system-images/android-37.0/google_apis_playstore/arm64-v8a/",
                         self.written_config().get("image.sysdir.1"))

    def test_writes_abi_type_arm64_v8a_and_hw_cpu_arch_arm64__for_an_arm64_v8a_image(self):
        """an `arm64-v8a` image gets `hw.cpu.arch` `arm64` and `abi.type` `arm64-v8a` — the wrong CPU does not boot (D8 "`arm64-v8a` → `arm64`"; R4.2; assumed Q2)"""
        self.converge("--apply")

        config = self.written_config()
        self.assertEqual(("arm64-v8a", "arm64"), (config.get("abi.type"), config.get("hw.cpu.arch")))

    def test_writes_abi_type_and_hw_cpu_arch_x86_64__for_an_x86_64_image(self):
        """an `x86_64` image gets `x86_64` for both (D8 "`x86_64` → `x86_64`"; R4.3; assumed Q2)"""
        self.given_slot_11(system_image=X86_SYSTEM_IMAGE)
        self.android.given_system_image(X86_SYSTEM_IMAGE)

        self.converge("--apply")

        config = self.written_config()
        self.assertEqual(("x86_64", "x86_64"), (config.get("abi.type"), config.get("hw.cpu.arch")))

    def test_writes_hw_sdcard_no__in_the_written_config_ini(self):
        """`hw.sdCard` is `no` (D8 "`hw.sdCard=no`"; R4.4)"""
        self.converge("--apply")

        self.assertEqual("no", self.written_config().get("hw.sdCard"))

    def test_points_path_at_the_avd_folder__in_the_written_ini(self):
        """`Example_AVD_1.ini`'s `path` is the AVD's folder — an `.ini` pointing elsewhere is listed and cannot start (Language "AVD: `<name>.ini` and the folder `<name>.avd/`"; R4.5)"""
        self.converge("--apply")

        self.assertEqual(str(self.avd_folder(AVD_1)), ini_values(self.avd_ini(AVD_1)).get("path"))


# MARK: - R5 · a row whose image is not installed, or not an arm64-v8a or x86_64 image, is skipped (C5, D7, D8)

class ImageAbsent(AndroidCreatePool):
    """Slot 11 on `android-35.0/google_apis/arm64-v8a`, not installed; `SYSTEM_IMAGE` and
    `OTHER_SYSTEM_IMAGE` are."""

    def setUp(self):
        super().setUp()
        self.given_slot_11(system_image=MISSING_SYSTEM_IMAGE)
        self.android.given_system_image(OTHER_SYSTEM_IMAGE)

    def test_prints_a_skipped_line_naming_slot_11_and_its_image_and_exits_0__for_converge(self):
        """a row whose image is not installed is skipped, named with that image, exit 0 — the person learns which image to install, and a missing image is not the pool's failure (C5 "A skipped line naming the row and the image; … exit 0"; D7; R5.1; assumed Q5)"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, MISSING_SYSTEM_IMAGE, kind=SKIPPED_LINE),
                        result.stdout)

    def test_prints_a_skipped_line_writes_nothing_and_exits_0__for_converge_apply(self):
        """`--apply` skips it too and writes nothing (C5 "`converge`, `--apply` … nothing written; exit 0"; R5.2)"""
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, kind=SKIPPED_LINE), result.stdout)
        self.assertEqual(before, tree_of(self.avd_home))

    def test_prints_a_skipped_line_writes_nothing_and_exits_0__for_converge_apply_on_an_armeabi_v7a_image(self):
        """an installed image whose last part is neither `arm64-v8a` nor `x86_64` is a skip, not a failure — converge cannot say which CPU it needs (D8 "any other last part is a skip"; D7; R5.3)"""
        self.given_slot_11(system_image=ARMEABI_SYSTEM_IMAGE)
        self.android.given_system_image(ARMEABI_SYSTEM_IMAGE)
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, kind=SKIPPED_LINE), result.stdout)
        self.assertEqual(before, tree_of(self.avd_home))


# MARK: - R6 · a row with no image and no AVD is reported, and nothing is written (C6, D7)

class NoImageNoAvd(AndroidCreatePool):
    """Slot 11 with no `system_image` and no AVD."""

    def setUp(self):
        super().setUp()
        self.given_slot_11()

    def test_prints_a_line_that_slot_11_has_no_avd_and_names_no_image_and_exits_0__for_converge(self):
        """the row is named as having no AVD and no image, not as one converge would create, exit 0 — the person learns the key to add (C6 "A line that the row has no AVD and names no image … exit 0"; D7 "reported as not created"; R6.1; assumed Q5)"""
        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, "image", without=("would",)), result.stdout)

    def test_writes_nothing_and_exits_0__for_converge_apply(self):
        """with no image there is nothing to create from (C6 "`--apply` writes nothing; exit 0"; R6.2) Declared guard: `--apply` inventing an AVD for a row that names no image."""
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual((0, before), (result.returncode, tree_of(self.avd_home)), result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
