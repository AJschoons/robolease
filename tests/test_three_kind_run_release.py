"""`run` and `release` in a pool of three kinds (robolease-021 D7, D12; U2 rows 32 to 37): `run
--slot 14` hands its command slot 14's emulator by 010's D16 and stops it by 010's D10 when the
command ends; `--no-shutdown` and `--devices` other than 1 beside `--slot` on an Android slot are
exit 2 with nothing taken. Each kind ends its lease its own way: a simulator is shut down unless
`--no-shutdown`, a device is left alone, an emulator is stopped. `--no-shutdown` is exit 2 for the
whole call when any lease it would give back is Android.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`, on `tests/three_kind_pool.py`'s pool
and the real clock. A run's command is `tests/run_probe.py`, which reports what it saw."""
import unittest

from tests.lease_harness import ANDROID_KIND, device_id
from tests.three_kind_pool import (
    A, LETTERED, ThreeKindTestCase, phone_lease, simulator_lease_on, stop_calls,
)


# MARK: - Row 32 · `run --slot 14` (D7, 010's D16, D10)

class RunBySlot14(ThreeKindTestCase):

    def test_sees_slot_14s_serial_port_slot_and_avd__for_run_slot_14(self):
        """the command sees `ANDROID_SERIAL` `emulator-5606`, `ANDROID_ADB_SERVER_PORT` `5704`, `ROBOLEASE_SERIALS` `emulator-5606`, `ROBOLEASE_SLOTS` `14` and `ROBOLEASE_DEVICE_ID` `Example_AVD_4` — without them its `adb` reaches the default server or no device (D7; 010's D16; row 32)"""
        result = self.robolease_run("--slot", "14", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"ANDROID_SERIAL": "emulator-5606", "ANDROID_ADB_SERVER_PORT": "5704",
                          "ROBOLEASE_SERIALS": "emulator-5606", "ROBOLEASE_SLOTS": "14",
                          "ROBOLEASE_DEVICE_ID": "Example_AVD_4"},
                         self.probe.variables("ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT", "ROBOLEASE_SERIALS",
                                              "ROBOLEASE_SLOTS", "ROBOLEASE_DEVICE_ID"))

    def test_saves_kills_and_kills_server_5704_and_leaves_no_lease__after_run_slot_14(self):
        """when the command ends slot 14 is stopped by 010's D10 — the save and `emu kill` on `-P 5704 -s emulator-5606`, then `kill-server` — and its lease is gone (D12 "An emulator is stopped by 010's D10 and D11"; row 32)"""
        result = self.robolease_run("--slot", "14", "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((stop_calls(14), []), (self.stop_calls_on("5704"), self.stored_leases()))

    def test_exits_with_the_commands_status__for_run_slot_14(self):
        """`run` exits with its command's status, 7 here (002's D13, unchanged by D7; row 32)"""
        result = self.robolease_run("--slot", "14", "--", *self.probe.command("--exit", "7"))

        self.assertEqual(7, result.returncode, result.stderr)


# MARK: - Row 33 · `run --slot 14` with `--no-shutdown` or `--devices 2` (D7)

class RunBySlot14Refused(ThreeKindTestCase):

    def assertRefusedBeforeAnyLease(self, *options):
        result = self.robolease_run("--slot", "14", *options, "--", *self.probe.command())

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual((False, [], []), (self.probe.has_started(), self.stored_leases(), self.android_calls()))

    def test_exits_2_never_running_the_command__for_run_slot_14_no_shutdown(self):
        """an emulator must stop when its lease ends, so `--no-shutdown` is refused before any lease (D7 "on `run` and on `release`, `--no-shutdown` (010's D11)"; row 33)"""
        self.assertRefusedBeforeAnyLease("--no-shutdown")

    def test_exits_2_never_running_the_command__for_run_slot_14_devices_2(self):
        """a slot is one device (D7 "on `run`, `--devices` other than 1"; row 33)"""
        self.assertRefusedBeforeAnyLease("--devices", "2")


# MARK: - Row 34 · `release --slot 14 --no-shutdown` (D7, D12)

class ReleaseSlot14NoShutdown(ThreeKindTestCase):
    """`a` holds slot 14, its emulator `self.pid` running."""

    def setUp(self):
        super().setUp()
        self.mine = self.held_android_lease(14, A)
        self.pid = self.mine["emulator"]["pid"]
        self.given_store(self.mine)

    def test_exits_2_naming_the_flag_and_the_kind__for_release_slot_14_no_shutdown(self):
        """exit 2, standard error carrying `--no-shutdown` and `android-emulator` — the caller would ask for a running emulator with no lease (D7; 010's D11 "exit 2 with the flag and the kind named on standard error"; row 34)"""
        result = self.release(A, "--slot", "14", "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("--no-shutdown", result.stderr)
        self.assertIn(ANDROID_KIND, result.stderr)

    def test_leaves_the_lease_held_and_calls_no_adb__for_release_slot_14_no_shutdown(self):
        """the lease is `held` as it was, no `adb` call is made and the emulator runs (010's D11 "and the store unchanged"; row 34)"""
        self.release(A, "--slot", "14", "--no-shutdown")

        self.assertEqual(([self.mine], [], True),
                         (self.stored_leases(), self.android.adb_calls(), self.android.is_running(self.pid)))


# MARK: - Row 35 · `release --slot 14` beside slot 11 (D12)

class ReleaseSlot14BesideSlot11(ThreeKindTestCase):
    """`a` holds slots 11 and 14, both emulators running."""

    def setUp(self):
        super().setUp()
        self.eleven = self.held_android_lease(11, A)
        self.given_store(self.eleven, self.held_android_lease(14, A))

    def test_stops_slot_14_and_removes_its_lease__for_release_slot_14(self):
        """slot 14's stop calls are recorded on `-P 5704` and its lease is gone (D12; 019's S3 "`release --slot N` gives that one back"; row 35)"""
        result = self.release(A, "--slot", "14")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((stop_calls(14), None), (self.stop_calls_on("5704"), self.stored_lease_on(14)))

    def test_keeps_slot_11_held_with_its_emulator_running__for_release_slot_14(self):
        """slot 11's lease is as it was, no stop call reaches `-P 5701`, and its emulator runs (D12; row 35)"""
        self.release(A, "--slot", "14")

        self.assertEqual(([self.eleven], [], True),
                         (self.stored_leases_of(A), self.stop_calls_on("5701"),
                          self.android.is_running(self.eleven["emulator"]["pid"])))


# MARK: - Row 36 · `release` of a simulator, an emulator and a device together (D12)

class OwnerHoldsThreeKinds(ThreeKindTestCase):
    """`a` holds slots 1, 11 (its emulator running) and 20."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A), self.held_android_lease(11, A), phone_lease(A))

    def test_shuts_slot_1s_device_down_once__for_release(self):
        """one `simctl shutdown` of slot 1's device, and of nothing else (D12 "A simulator is shut down unless `--no-shutdown` is given"; row 36)"""
        result = self.release(A)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_makes_no_call_carrying_slot_20s_udid__for_release(self):
        """no `xcrun` call but a listing names the device's UDID — nothing is done to a device (D12 "A device is left alone: no `simctl` call ever takes a device row's UDID"; 013's D11; row 36). Declared guard: the store refuses a releasing device lease and both release paths pass a device over, so no single edit reaches a call with its UDID; it protects against a device lease handled as a simulator's."""
        self.release(A)

        self.assertEqual([], self.xcrun_calls_naming(LETTERED))

    def test_stops_slot_11_and_leaves_no_lease__for_release(self):
        """slot 11's stop calls are recorded and no lease is left (D12 "An emulator is stopped by 010's D10"; row 36)"""
        self.release(A)

        self.assertEqual((stop_calls(11), []), (self.stop_calls_on("5701"), self.stored_leases()))

    def test_exits_2_changing_nothing_and_calling_nothing__for_release_no_shutdown(self):
        """`--no-shutdown` is refused for the whole call: all three leases as they were, no shutdown, no `adb` call (D12 "`--no-shutdown` is exit 2 for the whole call when any lease the call would give back is Android, whatever else the owner holds"; row 36)"""
        before = self.store_snapshot()

        result = self.release(A, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual((before, [], []), (self.store_snapshot(), self.shutdowns(), self.android.adb_calls()))


# MARK: - Row 37 · `release --no-shutdown` with no Android lease (D12)

class OwnerHoldsASimulatorAndADevice(ThreeKindTestCase):
    """`a` holds slots 1 and 20 only."""

    def setUp(self):
        super().setUp()
        self.given_store(simulator_lease_on(1, A), phone_lease(A))

    def test_gives_both_back_shutting_nothing_down__for_release_no_shutdown(self):
        """with no Android lease the flag works as on `main`: exit 0, no `simctl shutdown`, both leases gone (D12; 013's D11 "`--no-shutdown` is accepted and changes nothing for a device lease"; row 37)"""
        result = self.release(A, "--no-shutdown")

        self.assertEqual((0, [], []), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)


if __name__ == "__main__":
    unittest.main()
