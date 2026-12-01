"""Where the tools are (D4): `<sdk>/emulator/emulator` and `<sdk>/platform-tools/adb`, by full
path, never from `PATH`; `<sdk>` is `ANDROID_HOME`, else `ANDROID_SDK_ROOT`, else
`~/Library/Android/sdk`. The tool passes its environment through to the emulator and sets no
`ANDROID_AVD_HOME`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_android import write_decoy
from tests.lease_harness import ANDROID_SLOT, CLOCK, OWNER, AndroidTestCase

AVD_HOME = "/Users/you/.android/avd-example"


class SdkPool(AndroidTestCase):
    """The Formats pool, both slots free, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_formats_pool()
        self.decoy_record = self.scratch / "decoy-calls.txt"

    def given_decoy_sdk(self, root):
        """An SDK at `root` whose two tools record that they ran and exit 1."""
        write_decoy(root / "emulator" / "emulator", self.decoy_record)
        write_decoy(root / "platform-tools" / "adb", self.decoy_record)
        return root

    def decoy_calls(self):
        return self.decoy_record.read_text(encoding="utf-8").splitlines() if self.decoy_record.exists() else []

    def assertGrantedSlot11(self, result):
        """Exit 0 on slot 11, one emulator start recorded by the fake SDK."""
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(ANDROID_SLOT, self.printed_lease(result)["slot"])
        self.assertEqual(1, len(self.android.emulator_starts()))


# MARK: - R12 · the SDK is found by ANDROID_HOME, then ANDROID_SDK_ROOT, then ~/Library/Android/sdk (D4)

class SdkRoot(SdkPool):

    def test_grants_slot_11_through_the_sdk_android_sdk_root_names__with_android_home_unset(self):
        """with `ANDROID_HOME` unset, `ANDROID_SDK_ROOT` finds the SDK and the start is the same (D4 "`ANDROID_HOME`, else `ANDROID_SDK_ROOT`"; U1 "With `ANDROID_HOME` unset and `ANDROID_SDK_ROOT` naming the fake SDK: the same grant")"""
        result = self.acquire_android(OWNER, env=self.env(ANDROID_HOME=None, ANDROID_SDK_ROOT=str(self.android.sdk)))

        self.assertGrantedSlot11(result)

    def test_never_runs_the_sdk_android_sdk_root_names__when_android_home_is_set(self):
        """`ANDROID_HOME` wins over `ANDROID_SDK_ROOT`: the SDK the latter names is never run (D4 "`<sdk>` is `ANDROID_HOME`, else `ANDROID_SDK_ROOT`"; Android's variables page marks `ANDROID_SDK_ROOT` deprecated)"""
        other = self.given_decoy_sdk(self.scratch / "other-sdk")

        result = self.acquire_android(OWNER, env=self.env(ANDROID_SDK_ROOT=str(other)))

        self.assertGrantedSlot11(result)
        self.assertEqual([], self.decoy_calls())

    def test_never_runs_an_sdk_under_the_home_directory__when_android_home_is_set(self):
        """`~/Library/Android/sdk` is only the last resort (D4 "else `~/Library/Android/sdk`")"""
        self.given_decoy_sdk(self.home / "Library" / "Android" / "sdk")

        result = self.acquire_android(OWNER)

        self.assertGrantedSlot11(result)
        self.assertEqual([], self.decoy_calls())

    def test_never_runs_an_adb_or_emulator_found_first_on_path__for_acquire_kind_android_emulator(self):
        """an `adb` and an `emulator` first on `PATH` are never run — an `adb` client of another version restarts the server it reaches (D4 "by full path, never from `PATH`"; U1 "With a different `adb` first on `PATH`: it is never called")"""
        decoys = self.scratch / "decoy-bin"
        write_decoy(decoys / "adb", self.decoy_record)
        write_decoy(decoys / "emulator", self.decoy_record)
        env = self.env()
        env["PATH"] = ":".join([str(decoys), env["PATH"]])

        result = self.acquire_android(OWNER, env=env)

        self.assertGrantedSlot11(result)
        self.assertEqual([], self.decoy_calls())


class SdkUnderHome(SdkPool):
    """No `ANDROID_HOME` and no `ANDROID_SDK_ROOT`: the fake SDK is at `~/Library/Android/sdk`
    under the scratch home."""

    sdk_under_home = True

    def test_grants_slot_11_through_the_sdk_under_the_home_directory__with_neither_variable_set(self):
        """with neither variable set, `~/Library/Android/sdk` is the SDK and the start is the same (D4 "else `~/Library/Android/sdk`"; U1 "With both unset and a fake SDK at `Library/Android/sdk` under the scratch home: the same grant")"""
        result = self.acquire_android(OWNER)

        self.assertGrantedSlot11(result)


# MARK: - R12 · the emulator gets the caller's environment, and no ANDROID_AVD_HOME of the tool's (D4)

class EmulatorEnvironment(SdkPool):

    def test_passes_the_callers_android_avd_home_to_the_listing_and_the_emulator__when_one_is_set(self):
        """the AVD home is whatever the emulator itself reads: the caller's `ANDROID_AVD_HOME` reaches both `-list-avds` and the start (D4 "The AVD home is whatever the emulator itself reads: the tool passes its environment through")"""
        result = self.acquire_android(OWNER, env=self.env(ANDROID_AVD_HOME=AVD_HOME))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({AVD_HOME}, {call["env"]["ANDROID_AVD_HOME"] for call in self.android.emulator_calls()})

    def test_sets_no_android_avd_home_for_the_listing_or_the_emulator__when_the_caller_has_none(self):
        """with none in the caller's environment, neither `-list-avds` nor the start sees one (D4 "and sets no `ANDROID_AVD_HOME`")"""
        result = self.acquire_android(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({None}, {call["env"]["ANDROID_AVD_HOME"] for call in self.android.emulator_calls()})


if __name__ == "__main__":
    unittest.main()
