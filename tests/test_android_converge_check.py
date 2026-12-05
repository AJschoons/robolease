"""`robolease-admin converge --check` and Android rows (011's D7; U1 rule C12): an AVD to create and
a lone `<name>.ini` or `<name>.avd` are drift, exit 1 with a summary; a skipped row, a row with no
image, an AVD on the row's image and one on another image are not, silent with exit 0, as a
retired runtime is not today. `--check` writes nothing.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, with the fake SDK
and a scratch AVD home, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, CLOCK, OTHER_SYSTEM_IMAGE, SIM_NAME, SIM_SLOT, SYSTEM_IMAGE, AndroidTestCase, android_row,
    row, sim, tree_of,
)

ARMEABI_SYSTEM_IMAGE = "android-37.0/google_apis/armeabi-v7a"
MISSING_SYSTEM_IMAGE = "android-35.0/google_apis/arm64-v8a"


class AndroidCheckPool(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`, so the simulators match; slot 11 `Example_AVD_1`
    with `system_image` `SYSTEM_IMAGE`, installed, as is `OTHER_SYSTEM_IMAGE`; the AVD home made
    and empty. A test changes the one thing its row is about."""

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

    def check(self):
        return self.converge("--check")

    def assertSilent(self, result):
        """Exit 0 and nothing on either stream (C12 "silent 0")."""
        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))


# MARK: - R12 · an AVD to create and a lone path are drift; --check writes nothing (C12)

class CheckDrift(AndroidCheckPool):

    def test_exits_1_naming_slot_11__for_check_when_its_avd_is_to_create(self):
        """an AVD converge would create is drift, named — a session-start check that misses it leaves a slot with no device (C12 "Exit 1 with a summary for C3"; R12.1; assumed Q11)"""
        result = self.check()

        self.assertEqual(1, result.returncode, result.stdout + result.stderr)
        self.assertIn(AVD_1, result.stdout)

    def test_writes_nothing__for_check_when_its_avd_is_to_create(self):
        """`--check` creates nothing (C12 "`--check` writes nothing"; R12.2)"""
        before = tree_of(self.avd_home)

        self.check()

        self.assertEqual(before, tree_of(self.avd_home))

    def test_exits_1_naming_slot_11_and_writes_nothing__for_check_when_its_ini_stands_alone(self):
        """a lone `.ini` is drift, named, and left as it is (C12 "Exit 1 with a summary … for C8's lone path"; R12.3; assumed Q11)"""
        self.given_lone_avd_ini(AVD_1)
        before = tree_of(self.avd_home)

        result = self.check()

        self.assertEqual((1, True, before), (result.returncode, AVD_1 in result.stdout, tree_of(self.avd_home)),
                         result.stdout + result.stderr)


# MARK: - R12 · a skipped row, a row with no image and an existing AVD are not drift (C12, D7)

class CheckSilent(AndroidCheckPool):

    def test_prints_nothing_and_exits_0__for_check_when_slot_11s_image_is_not_installed(self):
        """a row whose image this machine lacks is not drift — it would nag on every Mac without that image (C12 "silent 0 for a skipped row"; D7 "Neither counts for `--check`"; R12.4)"""
        self.given_slot_11(system_image=MISSING_SYSTEM_IMAGE)

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_slot_11_names_no_image_and_has_no_avd(self):
        """a row with no image and no AVD is not drift (C12 "a row with no image"; D7; R12.5)"""
        self.given_slot_11()

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_slot_11s_avd_is_on_its_image(self):
        """an AVD on the row's image is not drift (C12 "a matching AVD"; R12.6) Declared guard: `--check` counting a matching AVD as drift."""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_slot_11s_avd_is_on_another_image(self):
        """an AVD on another image is not drift — converge never replaces it, so a check that counts it can never be quiet (C12 "and a differing one, as a retired runtime does not count today"; A2; R12.7) Declared guard: `--check` counting a reported-only AVD as drift, so a session-start check nags forever."""
        self.given_avd_on_disk(AVD_1, OTHER_SYSTEM_IMAGE)

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_slot_11s_image_is_armeabi_v7a(self):
        """an image with no CPU converge knows is a skip, and a skip is not drift (C12 "a skipped row"; D8 "any other last part is a skip"; R12.8, held-out)"""
        self.given_slot_11(system_image=ARMEABI_SYSTEM_IMAGE)
        self.android.given_system_image(ARMEABI_SYSTEM_IMAGE)

        self.assertSilent(self.check())


if __name__ == "__main__":
    unittest.main()
