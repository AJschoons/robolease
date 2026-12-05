"""What converge reads for Android rows (011's A7, D10, D18; U1 rule C11 and the paragraph after
C12). For a spec with emulator rows and no simulator row, converge, `--apply` and `--check` run no
`xcrun`, print the Android lines, and a failed `simctl` cannot make them exit 4; a spec with a
simulator row is read as at the base, a failed `simctl list` exit 4. A spec with both prints the
simulator lines first, then the Android lines, in slot order within each. `reap` and `bloat_gb` do
nothing new for Android.

Lines are found by what distinguishes them, never by their sentence (the behaviors file, Q5).
Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, with the fake
`xcrun`, the fake SDK and a scratch AVD home, set up by `tests/lease_harness.py`. Now is the clock
seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_2, CLOCK, CREATE_LINE, MODEL, RUNTIME, SIM_NAME, SIM_SLOT, SYSTEM_IMAGE,
    AndroidTestCase, android_row, device_row, lines_with, row, sim, tree_of,
)

SIM_5 = "Example Sim 5"


class AndroidSourcesPool(AndroidTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.android.given_system_image(SYSTEM_IMAGE)
        self.given_avd_home()


# MARK: - R11 · an Android-only spec runs no xcrun, and a failed simctl is not exit 4 (C11, D10, A7)

class AndroidOnlyPool(AndroidSourcesPool):
    """No simulator row: slot 11 `Example_AVD_1` with no AVD and slot 12 `Example_AVD_2` with its
    AVD, both on `SYSTEM_IMAGE`, installed."""

    def setUp(self):
        super().setUp()
        self.given_spec([android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE),
                         android_row(12, AVD_2, 5602, 5702, system_image=SYSTEM_IMAGE)])
        self.given_avd_on_disk(AVD_2, SYSTEM_IMAGE)

    def test_runs_no_xcrun_and_prints_slot_11s_line__for_converge(self):
        """the dry run of an Android-only spec calls no `xcrun` and still prints slot 11's plan, exit 0 — a Mac with no Xcode must converge its emulators (C11 "`xcrun` is never run; the Android lines print"; R11.1)"""
        result = self.converge()

        self.assertEqual((0, []), (result.returncode, self.fake.calls()), result.stdout + result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, "would", kind=CREATE_LINE), result.stdout)

    def test_runs_no_xcrun_and_prints_slot_11s_created_line__for_converge_apply(self):
        """`--apply` calls no `xcrun`, not even to refresh the listing cache, and prints slot 11's "created" line (C11; R11.2)"""
        result = self.converge("--apply")

        self.assertEqual((0, []), (result.returncode, self.fake.calls()), result.stdout + result.stderr)
        self.assertTrue(lines_with(result.stdout, AVD_1, "created", without=("would",)), result.stdout)

    def test_runs_no_xcrun_and_exits_1__for_converge_check(self):
        """`--check` calls no `xcrun` and counts slot 11's AVD to create (C11; C12 "Exit 1 with a summary for C3"; R11.3)"""
        result = self.converge("--check")

        self.assertEqual((1, []), (result.returncode, self.fake.calls()), result.stdout + result.stderr)

    def test_exits_0__for_converge_apply_when_simctl_list_would_fail(self):
        """a `simctl list` that would fail does not make an Android-only converge exit 4 (C11 "a failed `simctl` cannot cause exit 4"; D10; R11.4)"""
        self.fake.set_exit("list", 1)

        result = self.converge("--apply")

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_prints_nothing_and_exits_0__for_converge_check_when_simctl_list_would_fail_and_every_avd_matches(self):
        """with every AVD on its image, `--check` is silent and 0 whatever `simctl` would answer (C11; C12 "silent 0 for … a matching AVD"; R11.5)"""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)
        self.fake.set_exit("list", 1)

        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))

    def test_runs_no_simctl_list__for_converge_on_a_device_row_and_an_android_row(self):
        """a spec with a physical device row and an emulator row, and no simulator row, fetches no simulator listing (D10 "a spec that has an `android-emulator` row and no `ios-simulator` row"; R11.6, held-out)"""
        self.given_spec([device_row(), android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)])

        self.converge()

        self.assertEqual(0, self.list_calls())


# MARK: - R11 · a spec with a simulator row is read as at the base (C11, D10)
# MARK: - R13 · simulator lines first, then Android lines, slot order within each (U1 rules)

class MixedPool(AndroidSourcesPool):

    def test_exits_4_and_writes_no_avd__for_converge_apply_when_simctl_list_fails(self):
        """with a simulator row, a failed `simctl list` is exit 4 as at the base, and no AVD is made — the base says "nothing was created or deleted" (C11; D10 "Every other spec is read as at the base"; R11.7; assumed Q10) Declared guard: a mixed spec planning its Android rows when the simulator listing failed."""
        self.given_spec([row(SIM_SLOT, SIM_NAME),
                         android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)])
        self.fake.set_exit("list", 1)
        before = tree_of(self.avd_home)

        result = self.converge("--apply")

        self.assertEqual((4, before), (result.returncode, tree_of(self.avd_home)), result.stdout + result.stderr)

    def test_prints_the_simulator_line_first_then_the_android_lines_in_slot_order__for_converge(self):
        """slot 5's simulator line comes before Android slots 3 and 4, which come in slot order though the file lists 4 first (U1 rules: "prints the simulator lines as at the base, then the Android lines, in slot order within each"; R13.1)"""
        self.given_spec([android_row(4, AVD_2, 5602, 5702, system_image=SYSTEM_IMAGE), row(5, SIM_5),
                         android_row(3, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)])
        self.given_devices(runtimes=[runtime(RUNTIME)], device_types=[MODEL])

        result = self.converge()

        named = [name for line in result.stdout.splitlines() for name in (SIM_5, AVD_1, AVD_2) if name in line]
        self.assertEqual([SIM_5, AVD_1, AVD_2], named, result.stdout)


# MARK: - R15 · reap and bloat_gb do nothing new for Android (D18)

class NothingNewForAndroid(AndroidSourcesPool):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1` on `SYSTEM_IMAGE`."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim(SIM_NAME, SIM_SLOT))

    def given_mixed_spec(self, **top_level):
        self.given_spec([row(SIM_SLOT, SIM_NAME),
                         android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)], **top_level)

    def test_writes_nothing_in_the_avd_home__for_reap_when_slot_11_has_an_avd_to_create(self):
        """`robolease-admin reap` creates no AVD — only converge makes devices (D18 "`reap` … do[es] nothing new for Android"; R15.1) Declared guard: `reap` reaching converge's create path."""
        self.given_mixed_spec()
        before = tree_of(self.avd_home)

        self.reap()

        self.assertEqual(before, tree_of(self.avd_home))

    def test_prints_no_line_for_slot_11__for_converge_with_bloat_gb(self):
        """`bloat_gb` sizes no AVD: an AVD on its row's image is not named at all (D18 "`bloat_gb` sizes … do nothing new for Android"; C7 "No line"; R15.2)"""
        self.given_mixed_spec(bloat_gb=10)
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)

        result = self.converge()

        self.assertEqual([], lines_with(result.stdout + "\n" + result.stderr, AVD_1))


if __name__ == "__main__":
    unittest.main()
