"""When the Android rules apply (robolease-011 D11; U2 rules G12, G13): only when `status` shows at
least one `android-emulator` slot. When `status` was read and shows none, or exits 4, a command
naming only `adb`, `emulator` or `avdmanager` runs, whatever its form; when `status` cannot be read
(it exits 5, prints text that is not JSON, is not on PATH, or outlasts its limit) such a command is
refused, as a `simctl` command aimed at a device is. A command that names no judged tool runs
either way.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers as each class
says."""
import unittest

from tests.lease_harness import (
    BASE_HELD_ONE, BASE_SIMCTL_DEVICE, OWNER, HookTestCase, base_refusal, device_id, simulator_status_slot,
)

H = device_id(1)
# Each would be refused on a machine with an emulator slot (G3, G7, A5's opaque rule).
REFUSED_WITH_AN_EMULATOR_SLOT = ("adb devices", "adb shell getprop", "emulator -avd Example_AVD_1",
                                 "avdmanager delete avd -n Example_AVD_1", "/opt/sdk/platform-tools/adb devices",
                                 "sh -c 'adb devices'", "echo $(adb devices)")
FAILURES = ("exit 5", "not JSON", "not on PATH", "too slow")
# Each would be refused, or would run, on a machine with an emulator slot; refused when `status` fails.
REFUSED_WHEN_STATUS_FAILS = ("adb -P 5701 -s emulator-5600 shell getprop", "adb devices",
                             "emulator -avd Example_AVD_1", "avdmanager delete avd -n Example_AVD_1")


# MARK: - G12 · `status` shows no emulator slot, or exits 4

class NoEmulatorSlot(HookTestCase):

    def test_allows_every_android_command__when_status_shows_only_a_simulator_slot(self):
        """`status` showing slot 1's simulator, held by this session, and no `android-emulator` slot: `adb devices`, `adb shell getprop`, `emulator -avd …`, `avdmanager delete avd …`, a path to `adb`, `sh -c 'adb devices'` and `echo $(adb devices)` run — a machine with no Android pool is not policed (G12; D11 "When `status` was read and shows none … a command naming only those tools is allowed")"""
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER))
        for command in REFUSED_WITH_AN_EMULATOR_SLOT:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_every_android_command__when_status_exits_4(self):
        """`status` exiting 4: the same commands run (G12; D11 "or exits 4"). Declared guard: no
        mutation of the Android rules reddens it, since exit 4 returns before any rule; it guards an
        Android rule moved ahead of that return, which would police a machine with no pool."""
        self.given_status_answer(exit_code=4)
        for command in REFUSED_WITH_AN_EMULATOR_SLOT:
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_allows_adb_devices__when_status_shows_no_emulator_slot_and_the_payload_has_no_session_id(self):
        """with no `session_id` and `status` showing only a simulator slot, `adb devices` runs — `status` was read and shows no emulator slot, whoever asks (D11 "When `status` was read and shows none")"""
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER))

        self.assertAllowed(self.guard_command("adb devices", owner=None))

    def test_judges_the_simctl_segment_as_the_base__beside_adb_with_no_emulator_slot(self):
        """`adb devices; xcrun simctl shutdown all`, holding slot 1's simulator `H` and no emulator slot shown, is refused with the base's text for `simctl` holding `H` — the Android tools are let through, not the command (D11 "a command naming only those tools is allowed"; D14 "every existing rule … unchanged") (assumed Q9)"""
        self.given_status_answer(simulator_status_slot(1, 1, owner=OWNER))

        reason = self.denial_reason(self.guard_command("adb devices; xcrun simctl shutdown all"))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (H, H)), reason)


# MARK: - G13 · `status` cannot be read

class StatusFailures(HookTestCase):

    def guard_after(self, failure, command):
        """The guard on `command`, with `robolease status` failing as `failure` names."""
        env = None
        if failure == "exit 5":
            self.given_robolease_answering("", exit_code=5, stderr="robolease: the store is malformed\n")
        elif failure == "not JSON":
            self.given_robolease_answering("slot 11 leased\n", exit_code=0)
        elif failure == "not on PATH":
            env = self.hook_env_without_robolease()
        else:
            self.given_status_limit(0.5)
            self.given_slow_robolease(5)
        return self.guard_command(command, env=env)

    def test_denies_each_android_command__when_status_cannot_be_read(self):
        """`status` exiting 5, printing text that is not JSON, missing from PATH, or too slow: G1's command, `adb devices`, `emulator -avd …` and `avdmanager delete avd …` are refused (G13; D11 "When `status` cannot be read, such a command is refused, as a `simctl` command is")"""
        for failure in FAILURES:
            for command in REFUSED_WHEN_STATUS_FAILS:
                with self.subTest(failure=failure, command=command):
                    self.denial_reason(self.guard_after(failure, command))

    def test_allows_commands_naming_no_android_tool__when_status_cannot_be_read(self):
        """`cat roadblock.txt` and `echo emulator-5600` run when `status` fails — neither names a judged tool as its command (invariant "the guard never refuses a command that names no judged tool"; D15's word test)"""
        for failure in FAILURES:
            for command in ("cat roadblock.txt", "echo emulator-5600"):
                with self.subTest(failure=failure, command=command):
                    self.assertAllowed(self.guard_after(failure, command))


if __name__ == "__main__":
    unittest.main()
