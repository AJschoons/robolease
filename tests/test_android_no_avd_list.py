"""No command lists AVDs through the emulator (011's A3, D9; U3 rule L8): `acquire`, `run`, `release`
and `reap` on a spec with an `android-emulator` row start no `emulator -list-avds` process. The AVD
home's `.ini` files are the membership source; a `-list-avds` takes seconds and is what U1 replaced.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`, with
the fake `xcrun`, the fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the clock
seam, `CLOCK`. The pool is the Formats spec: slot 1 `Example Sim 1` and slot 11 `Example_AVD_1` on
console port 5600 behind adb server 5701, both listed. A listing is any call to the fake `emulator`
whose arguments hold `-list-avds`, whatever else they hold (assumed Q10)."""
import unittest

from tests.lease_harness import CLOCK, OTHER_OWNER, OWNER, AndroidRunTestCase

LIST_AVDS = "-list-avds"


class NoListingPool(AndroidRunTestCase):
    """The Formats pool, both slots listed and free, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()

    def avd_listings(self):
        """Every `emulator` call the tool made whose arguments hold `-list-avds`."""
        return [call for call in self.android.emulator_calls() if LIST_AVDS in call["argv"]]


# MARK: - L8 · acquire, run, release and reap start no `emulator -list-avds` (A3, D9)

class RequestsList(NoListingPool):

    def test_starts_no_emulator_list_avds__for_acquire_kind_android_emulator(self):
        """`acquire --kind android-emulator` is granted and starts no `emulator -list-avds` — the slot is known from the AVD home (L8 "`acquire` … No `emulator -list-avds` process is started (A3)"; D9 "The membership source is the AVD home's `.ini` files"; L8.1)"""
        result = self.acquire_android(OWNER)

        self.assertEqual((0, []), (result.returncode, self.avd_listings()), result.stderr)

    def test_starts_no_emulator_list_avds__for_a_bare_acquire(self):
        """a bare `acquire`, a simulator request on a spec with an emulator row, starts none either (L8 "on a spec with emulator rows | Any"; L8.2)"""
        result = self.acquire(OWNER)

        self.assertEqual((0, []), (result.returncode, self.avd_listings()), result.stderr)

    def test_starts_no_emulator_list_avds__for_run_kind_android_emulator(self):
        """`run --kind android-emulator -- /usr/bin/true` exits 0 and starts no `emulator -list-avds` (L8 "`run`"; L8.3)"""
        result = self.run_android("--", "/usr/bin/true")

        self.assertEqual((0, []), (result.returncode, self.avd_listings()), result.stderr)


class HeldLeaseEnds(NoListingPool):
    """`session-abc` holds slot 11, its emulator running."""

    def setUp(self):
        super().setUp()
        held, _ = self.given_held_android_lease(owner=OWNER)
        self.given_store(held)

    def test_starts_no_emulator_list_avds__for_release(self):
        """`release` of the Android lease exits 0 and starts no `emulator -list-avds` (L8 "`release`"; D18 "`release` … do nothing new for Android"; L8.4)"""
        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.avd_listings()), result.stderr)

    def test_starts_no_emulator_list_avds__for_reap(self):
        """`robolease-admin reap` exits 0 and starts no `emulator -list-avds` (L8 "`reap`"; D18; L8.5)"""
        result = self.reap()

        self.assertEqual((0, []), (result.returncode, self.avd_listings()), result.stderr)

    def test_starts_no_emulator_list_avds__for_another_owners_android_request(self):
        """`session-def`'s `acquire --kind android-emulator`, refused for a busy pool, starts none either (L8 "`acquire` … Any"; L8.6)"""
        self.acquire_android(OTHER_OWNER)

        self.assertEqual([], self.avd_listings())


if __name__ == "__main__":
    unittest.main()
