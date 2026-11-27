"""The guard on `killall`, `pkill`, `robolease` and `robolease-admin` (D12; rows 17 to 20):
killing a process named for the simulator is refused, the maintainer's `robolease-admin` is
refused, and `robolease` runs, `robolease run -- …` included.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's device leased to this session, slot 2's to another."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, HookTestCase, status_slot


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))


# MARK: - D12 · killing the simulator (rows 17, 18)

class KillingProcesses(SessionHoldsH):

    def test_denies_killall_and_pkill_of_a_simulator_process(self):
        """`killall Simulator`, `pkill -f Simulator` and `killall -9 com.apple.CoreSimulator.CoreSimulatorService` are refused — each stops every session's devices (D12; row 17)"""
        for command in ("killall Simulator", "pkill -f Simulator",
                        "killall -9 com.apple.CoreSimulator.CoreSimulatorService"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))

    def test_allows_killall_of_another_process(self):
        """`killall Finder` runs (D12; row 18). Declared guard: it names no judged tool, so D6 allows it before D12 is reached and no one compiling edit reddens it; it protects against a `killall` rule that refuses every kill once D6 is widened"""
        self.assertAllowed(self.guard_command("killall Finder"))


# MARK: - D12 · the two commands (rows 19, 20)

class TheTwoCommands(SessionHoldsH):

    def test_allows_robolease__status_and_run(self):
        """`robolease status` and `robolease run -- xcodebuild test -scheme App` run — `run` leases the device it hands the command (D12; row 19)"""
        for command in ("robolease status", "robolease run -- xcodebuild test -scheme App"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))

    def test_denies_robolease_admin(self):
        """`robolease-admin converge --apply` is refused — it is the maintainer's (D12, ask 4; row 20)"""
        self.denial_reason(self.guard_command("robolease-admin converge --apply"))


if __name__ == "__main__":
    unittest.main()
