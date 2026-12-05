"""The AVD home (011's D4, D9; U1 rule C10): `$ANDROID_AVD_HOME` when set and not empty, else
`$ANDROID_USER_HOME/avd`, else `~/.android/avd`. Converge creates in it, and the listing reads it:
one source for both.

Every command runs as `bin/robolease-admin` or `bin/robolease` under `tests.support.scratch_env`,
whose `HOME` is the scratch home, with the fake SDK, set up by `tests/lease_harness.py`. Each test
sets or unsets both variables itself. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, AVD_HOME_VARIABLE, CLOCK, SIM_NAME, SIM_SLOT, SYSTEM_IMAGE, USER_HOME_VARIABLE,
    AndroidTestCase, android_row, row, sim, slot_entry,
)


class AvdHomeOrder(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1` with `system_image`
    `SYSTEM_IMAGE`, installed; three candidate homes, none made: `<scratch>/avd-a` for
    `ANDROID_AVD_HOME`, `<scratch>/user/avd` under `ANDROID_USER_HOME`, and the scratch home's
    `.android/avd`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_spec([row(SIM_SLOT, SIM_NAME),
                         android_row(ANDROID_SLOT, AVD_1, 5600, 5701, system_image=SYSTEM_IMAGE)])
        self.android.given_system_image(SYSTEM_IMAGE)
        self.avd_a = self.scratch / "avd-a"
        self.user = self.scratch / "user"
        self.user_avd = self.user / "avd"
        self.home_avd = self.home / ".android" / "avd"

    def env_with(self, avd_home, user_home):
        """`env()` with `ANDROID_AVD_HOME` and `ANDROID_USER_HOME` as given, None unsetting each."""
        return self.env(**{AVD_HOME_VARIABLE: avd_home, USER_HOME_VARIABLE: user_home})

    def homes_holding_the_avd(self):
        """Which of the three candidate homes hold `Example_AVD_1.ini`, by name."""
        candidates = (("avd-a", self.avd_a), ("user/avd", self.user_avd), ("~/.android/avd", self.home_avd))
        return [label for label, home in candidates if self.avd_ini(AVD_1, home).exists()]

    def test_creates_the_avd_in_android_avd_home__when_it_and_android_user_home_are_set(self):
        """`ANDROID_AVD_HOME` wins over `ANDROID_USER_HOME` — an AVD made elsewhere is one the emulator does not find (D4 "`$ANDROID_AVD_HOME` when set and not empty"; C10; R10.1)"""
        self.converge("--apply", env=self.env_with(str(self.avd_a), str(self.user)))

        self.assertEqual(["avd-a"], self.homes_holding_the_avd())

    def test_creates_the_avd_in_android_user_home_avd__when_android_avd_home_is_empty(self):
        """an empty `ANDROID_AVD_HOME` counts as unset (D4 "That an empty `ANDROID_AVD_HOME` counts as unset is this brief's rule"; C10 "set empty"; R10.2)"""
        self.converge("--apply", env=self.env_with("", str(self.user)))

        self.assertEqual(["user/avd"], self.homes_holding_the_avd())

    def test_creates_the_avd_in_android_user_home_avd__when_android_avd_home_is_unset(self):
        """with no `ANDROID_AVD_HOME`, the AVD goes in `$ANDROID_USER_HOME/avd` (D4 "else `$ANDROID_USER_HOME/avd`"; C10 "unset with `ANDROID_USER_HOME` set"; R10.3)"""
        self.converge("--apply", env=self.env_with(None, str(self.user)))

        self.assertEqual(["user/avd"], self.homes_holding_the_avd())

    def test_creates_the_avd_in_home_android_avd__when_neither_is_set(self):
        """with neither variable, the AVD goes in `~/.android/avd` (D4 "else `~/.android/avd`"; C10 "neither"; R10.4)"""
        self.converge("--apply", env=self.env_with(None, None))

        self.assertEqual(["~/.android/avd"], self.homes_holding_the_avd())

    def test_creates_the_avd_in_home_android_avd__when_android_avd_home_is_empty_and_android_user_home_unset(self):
        """an empty `ANDROID_AVD_HOME` and no `ANDROID_USER_HOME` fall through to `~/.android/avd` (D4; R10.5, held-out)"""
        self.converge("--apply", env=self.env_with("", None))

        self.assertEqual(["~/.android/avd"], self.homes_holding_the_avd())

    def test_shows_slot_11_free__in_status_json_when_its_avd_is_in_android_user_home_avd(self):
        """the listing reads the same home converge writes — an AVD converge made must be leasable (D9 "One source for converge and the lease"; D4; R10.6, held-out)"""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE, home=self.user_avd)

        _, status = self.status_json(env=self.env_with(None, str(self.user)))

        self.assertEqual("free", slot_entry(status, ANDROID_SLOT)["state"])

    def test_shows_slot_11_missing__in_status_json_when_its_avd_is_only_in_home_android_avd_and_android_avd_home_is_set(self):
        """with `ANDROID_AVD_HOME` set, an AVD only in `~/.android/avd` is not listed (D4's order; D9; R10.7, held-out) Declared guard: the listing searching every candidate home instead of the one D4 picks."""
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE, home=self.home_avd)
        self.given_avd_home(self.avd_a)

        _, status = self.status_json(env=self.env_with(str(self.avd_a), None))

        self.assertEqual("missing", slot_entry(status, ANDROID_SLOT)["state"])


if __name__ == "__main__":
    unittest.main()
