"""The guard leases a simulator at a session's first need (G1 to G5, G9, G14,
G15 (a), D2, D8 with K7, D9 with K3, D10, and two guards at once): when the session holds nothing
and a command of its is refused by a simulator rule, the guard runs one bare `acquire` for the
session, judges the same command again holding the device `acquire` printed, and refuses it with
the C2 reason naming that device, or allows it when it names that device. A pool with nothing to
lease gives the C3 reason and leases nothing.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`: a recording `robolease` first on PATH runs the checkout's `bin/robolease`
against a scratch spec and store unless a test answers a verb itself. The fake `ps` reports no
ancestor, so the guard finds no session process unless a test says otherwise. The words of C2 and
C3 are the implementer's; only their D16 bounds are asserted (`assertFirstNeedReason`,
`assertPoolHadNoneReason`)."""
import json
import os
import subprocess
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, BASE_ADMIN, BASE_SIMCTL_DEVICE, BASE_TOOL_INPUT, BASE_XCODEBUILD_DESTINATION,
    BASE_XCODEBUILD_TEST, DEFAULT_TIME_LIMIT, GUARD_SCRIPT, OTHER_OWNER, OWNER, PYTHON, RUNTIME_VARIABLE, STARTED,
    TIMEOUT, HookTestCase, device_id, lease, on_request_row, options_of, pid_evidence, row, sim, status_slot,
)

H = device_id(1)
X = device_id(2)
ZSH = "zsh"
FIRST_NEED_COMMAND = "xcrun simctl boot booted"


class OneOrdinarySlotFree(HookTestCase):
    """Slots 1 and 2 ordinary, `Example Sim 1` (`H`) and `Example Sim 2` (`X`), and slot 12 on
    request; all listed and shut down. Slot 2 is leased to `session-def`, so slot 1 is the one
    ordinary slot free and `session-abc` holds nothing."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), on_request_row(12, "Example Sim 12")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 12", 12))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def guard_in(self, command, cwd, env=None):
        """The guard on `command` from a payload whose `cwd` is `cwd`, which may be any JSON value."""
        return self.guard(dict(self.bash_payload(command), cwd=cwd), env=env)

    def the_one_acquire(self):
        calls = self.acquire_calls()
        self.assertEqual(1, len(calls), calls)
        return calls[0]

    def slots_leased_to_the_session(self):
        return [entry["slot"] for entry in self.stored_leases_of(OWNER)]


# MARK: - G1 · a command refused by a simulator rule leases slot 1 and is refused with C2

class RefusedAfterTheLease(OneOrdinarySlotFree):

    def test_leases_slot_1_and_refuses_naming_H__for_boot_of_another_sessions_simulator(self):
        """`xcrun simctl boot X`: slot 1 is leased to `session-abc` and the reason is C2 naming `H` — the session's first simulator command is where it gets one (G1; D1)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % X))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)

    def test_leases_slot_1_and_refuses_naming_H__for_boot_booted(self):
        """`xcrun simctl boot booted`: slot 1 leased, C2 naming `H` — `booted` stays refused once a device is held (G1)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot booted"))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)

    def test_leases_slot_1_and_refuses_naming_H__for_xcodebuild_test_with_no_destination(self):
        """`xcodebuild test -scheme App`: slot 1 leased, C2 naming `H` after the `xcodebuild test` rule's sentence (G1)"""
        reason = self.denial_reason(self.guard_command("xcodebuild test -scheme App"))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_XCODEBUILD_TEST, H)

    def test_leases_slot_1_and_refuses_naming_H__for_a_destination_by_name(self):
        """`xcodebuild build -destination 'platform=iOS Simulator,name=iPhone 17'`: slot 1 leased, C2 naming `H` after the destination rule's sentence (G1)"""
        reason = self.denial_reason(
            self.guard_command("xcodebuild build -destination 'platform=iOS Simulator,name=iPhone 17'"))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_XCODEBUILD_DESTINATION, H)

    def test_leases_slot_1_and_refuses_naming_H__for_the_simulator_tool_with_another_udid(self):
        """the simulator tool with `{"udid": X}`: slot 1 leased, C2 naming `H` after the tool rule's sentence (G1)"""
        reason = self.denial_reason(self.guard(self.tool_payload({"udid": X})))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_TOOL_INPUT, H)

    def test_leases_slot_1_and_refuses_naming_H__for_the_simulator_tool_with_a_device(self):
        """the simulator tool with `{"device": "iPhone 17"}`: slot 1 leased, C2 naming `H` — a `device` is refused whatever is held (G1)"""
        reason = self.denial_reason(self.guard(self.tool_payload({"device": "iPhone 17"})))

        self.assertEqual([1], self.slots_leased_to_the_session())
        self.assertFirstNeedReason(reason, BASE_TOOL_INPUT, H)

    def test_runs_one_status_then_one_acquire__and_no_second_status(self):
        """judging `xcrun simctl boot X` takes `status` once and `acquire` once: the second judgment holds the device `acquire` printed and reads nothing again (G1 "Exactly one `acquire`"; D10 "runs no second `status`")"""
        self.guard_command("xcrun simctl boot %s" % X)

        self.assertEqual(["status", "acquire"], [argv[0] for argv in self.robolease_calls()])


# MARK: - D2 · `force` and any other value lease on demand too

class AutoVariableOtherThanOff(OneOrdinarySlotFree):

    def test_leases_slot_1_and_refuses_with_C2__when_auto_is_force_or_FORCE_or_on(self):
        """`ROBOLEASE_AUTO` `force`, `FORCE` or `on`: the first need leases as with it unset (D2 "`force`: ... the guard also leases on demand"; K6 "any value but `off` and `force`, letter case ignored")"""
        for value in ("force", "FORCE", "on"):
            with self.subTest(value=value):
                self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

                reason = self.denial_reason(
                    self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env(**{AUTO_VARIABLE: value})))

                self.assertEqual([1], self.slots_leased_to_the_session())
                self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)


# MARK: - G2 · a command naming the device `acquire` leases is allowed

class AllowedAfterTheLease(OneOrdinarySlotFree):

    def test_allows_boot_of_H_after_leasing_it(self):
        """`xcrun simctl boot H`, `H` free: one `acquire`, then nothing printed — the command is aimed at the device the session now holds (G2)"""
        result = self.guard_command("xcrun simctl boot %s" % H)

        self.assertAllowed(result)
        self.assertEqual((1, [1]), (len(self.acquire_calls()), self.slots_leased_to_the_session()))

    def test_allows_the_simulator_tool_with_udid_H_after_leasing_it(self):
        """the simulator tool with `{"udid": H}`, `H` free: one `acquire`, then allowed (G2)"""
        result = self.guard(self.tool_payload({"udid": H}))

        self.assertAllowed(result)
        self.assertEqual((1, [1]), (len(self.acquire_calls()), self.slots_leased_to_the_session()))

    def test_allows_xcodebuild_test_with_destination_id_H_after_leasing_it(self):
        """`xcodebuild test -scheme App -destination id=H`, `H` free: one `acquire`, then allowed (G2)"""
        result = self.guard_command("xcodebuild test -scheme App -destination id=%s" % H)

        self.assertAllowed(result)
        self.assertEqual((1, [1]), (len(self.acquire_calls()), self.slots_leased_to_the_session()))


# MARK: - D8, K7 · the `acquire` line

class AcquireLine(OneOrdinarySlotFree):

    def test_runs_acquire_with_only_the_owner_and_the_payloads_folder__when_no_process_or_runtime(self):
        """`acquire --owner session-abc --cwd <payload's cwd>` and nothing else: no `--slot`, `--kind`, `--inherit` or `--wait` (D8; G1 "D8's line")"""
        folder = self.given_folder("OrchardApp")

        self.guard_in(FIRST_NEED_COMMAND, str(folder))

        self.assertEqual({"--owner": OWNER, "--cwd": str(folder)}, options_of(self.the_one_acquire()))

    def test_passes_the_payloads_folder_made_absolute__when_its_cwd_is_relative(self):
        """a `cwd` of `OrchardApp/Sources/..` is the guard's working folder's `OrchardApp` (D8 "the payload's `cwd` made absolute")"""
        folder = self.given_folder("OrchardApp", "Sources")

        self.guard_in(FIRST_NEED_COMMAND, os.path.join("OrchardApp", "Sources", ".."))

        self.assertEqual(str(folder.parent), options_of(self.the_one_acquire()).get("--cwd"))

    def test_passes_the_guards_working_folder__when_the_payload_has_no_cwd(self):
        """no `cwd` in the payload: `--cwd` is the guard's working folder (D8 "else the guard's working folder"; K7 "missing")"""
        self.guard_command(FIRST_NEED_COMMAND)

        self.assertEqual(str(self.work), options_of(self.the_one_acquire()).get("--cwd"))

    def test_passes_the_guards_working_folder__when_the_cwd_is_empty(self):
        """a `cwd` of `""`: `--cwd` is the guard's working folder (K7 "empty")"""
        self.guard_in(FIRST_NEED_COMMAND, "")

        self.assertEqual(str(self.work), options_of(self.the_one_acquire()).get("--cwd"))

    def test_passes_the_guards_working_folder__when_the_cwd_is_not_text(self):
        """a `cwd` of `5`: `--cwd` is the guard's working folder (K7 "not text")"""
        self.guard_in(FIRST_NEED_COMMAND, 5)

        self.assertEqual(str(self.work), options_of(self.the_one_acquire()).get("--cwd"))

    def test_passes_the_guards_working_folder__when_the_cwd_holds_a_nul(self):
        """a `cwd` of `/x\\u0000y`: `--cwd` is the guard's working folder (K7 "holds a NUL")"""
        self.guard_in(FIRST_NEED_COMMAND, "/x\u0000y")

        self.assertEqual(str(self.work), options_of(self.the_one_acquire()).get("--cwd"))


# MARK: - G3, G4 · the session's process

class SessionProcess(OneOrdinarySlotFree):

    def setUp(self):
        super().setUp()
        self.ps.set_default_start(STARTED)

    def test_passes_owner_pid_and_records_pid_evidence__when_the_walk_finds_claude(self):
        """the guard's ancestors `zsh` then `claude`: the line carries `--owner-pid <claude's pid>` and the lease records pid evidence for it — a dead session's device is reaped (G3; D1)"""
        claude_pid = self.given_ancestors(ZSH, "claude")[1]

        self.guard_command(FIRST_NEED_COMMAND)

        self.assertEqual((str(claude_pid), pid_evidence(claude_pid, STARTED)),
                         (options_of(self.the_one_acquire()).get("--owner-pid"), self.lease_held_by(OWNER)["evidence"]))

    def test_passes_no_owner_pid_and_records_a_time_limit_and_refuses_with_C2__when_no_ancestor_is_the_session(self):
        """the ancestors `zsh`, `login`, `Terminal`: no `--owner-pid`, the lease has time-limit evidence, and the refusal is G1's (G4)"""
        self.given_ancestors(ZSH, "login", "Terminal")

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertNotIn("--owner-pid", options_of(self.the_one_acquire()))
        self.assertEqual(DEFAULT_TIME_LIMIT, self.lease_held_by(OWNER)["evidence"])
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)

    def test_passes_no_owner_pid_and_records_a_time_limit_and_refuses_with_C2__when_ps_fails(self):
        """`ps` failing for the `claude` ancestor ends the walk: no `--owner-pid`, time-limit evidence, G1's refusal (G4 "or `ps` fails")"""
        pids = self.given_ancestors(ZSH, "claude")
        self.ps.set_failing(pids[1])

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertNotIn("--owner-pid", options_of(self.the_one_acquire()))
        self.assertEqual(DEFAULT_TIME_LIMIT, self.lease_held_by(OWNER)["evidence"])
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)


# MARK: - G5 · the wanted runtime

class WantedRuntime(OneOrdinarySlotFree):

    def test_passes_runtime__when_robolease_runtime_is_ios_27_2(self):
        """`ROBOLEASE_RUNTIME=iOS 27.2` becomes `--runtime "iOS 27.2"` (G5; D8 "`--runtime <value>` when `ROBOLEASE_RUNTIME` is set and not empty")"""
        self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env(**{RUNTIME_VARIABLE: "iOS 27.2"}))

        self.assertEqual("iOS 27.2", options_of(self.the_one_acquire()).get("--runtime"))

    def test_passes_no_runtime__when_robolease_runtime_is_empty(self):
        """an empty `ROBOLEASE_RUNTIME` passes no `--runtime` (D8 "set and not empty")"""
        self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env(**{RUNTIME_VARIABLE: ""}))

        self.assertNotIn("--runtime", options_of(self.the_one_acquire()))


# MARK: - G14 · the device variable does not stand for the new lease (D10)

class DeviceVariableAfterTheLease(OneOrdinarySlotFree):

    def test_leases_slot_1_and_refuses_with_C2__for_boot_of_the_bare_device_variable(self):
        """`xcrun simctl boot $ROBOLEASE_DEVICE_ID`: one `acquire`, then refused with C2 naming `H` — the variable expands to nothing in the agent's shell after a lease the guard took (G14; D10)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)

    def test_leases_slot_1_and_refuses_with_C2__for_boot_of_the_braced_device_variable(self):
        """`xcrun simctl boot ${ROBOLEASE_DEVICE_ID}`: as the bare word (G14; Language "Device variable")"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot ${ROBOLEASE_DEVICE_ID}"))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)


# MARK: - G15 (a) · several segments: the rule that refuses the command after the lease (K2)

class SeveralSegments(OneOrdinarySlotFree):

    def test_leases_and_refuses_with_C2_after_the_simctl_rule__for_boot_booted_then_robolease_admin(self):
        """`xcrun simctl boot booted; robolease-admin reap`: one `acquire`; judged again, the first refusing segment is still `boot booted`, so C2 follows the `simctl` rule's sentence (K2 (a))"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot booted; robolease-admin reap"))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)

    def test_leases_and_refuses_with_C2_after_the_admin_rule__for_boot_of_H_then_robolease_admin(self):
        """`xcrun simctl boot H; robolease-admin reap`: one `acquire`; judged again, `boot H` is allowed and `robolease-admin` refuses, so C2 follows the admin rule's sentence (K2 (a) "the sentence of the rule that refuses it then")"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot %s; robolease-admin reap" % H))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertFirstNeedReason(reason, BASE_ADMIN, H)


# MARK: - K3 · a slot that is starting or releasing is not held

class NotYetOrNoLongerHeld(OneOrdinarySlotFree):

    def test_runs_one_acquire__when_status_shows_the_sessions_only_slot_starting_or_releasing(self):
        """`status` showing slot 3 `starting` or `releasing` for `session-abc` and nothing else of its: the session holds nothing, so `boot booted` runs one `acquire` (K3 "A `starting` or `releasing` slot is not held"; D9)"""
        for state in ("starting", "releasing"):
            with self.subTest(state=state):
                before = len(self.acquire_calls())
                self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))
                self.given_status_answer_only(status_slot(1, 1), status_slot(2, 2, owner=OTHER_OWNER),
                                              status_slot(3, 3, owner=OWNER, state=state))

                self.guard_command(FIRST_NEED_COMMAND)

                self.assertEqual(1, len(self.acquire_calls()) - before)


# MARK: - G9 · nothing to lease: C3, nothing leased, and the next command asks again (K1)

class NothingToLease(HookTestCase):
    """Slots 1 and 2 ordinary, both leased to `session-def`; slot 12 on request and free: `acquire`
    exits 3."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), on_request_row(12, "Example Sim 12")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 12", 12))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER), lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def test_refuses_with_C3_and_leases_nothing__when_every_ordinary_slot_is_leased(self):
        """`xcrun simctl boot booted` with only an on-request slot free: refused with C3, and `session-abc` holds nothing — a bare `acquire` never takes an on-request slot (G9; D3; D16 C3 with K1)"""
        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertEqual([], self.stored_leases_of(OWNER))
        self.assertPoolHadNoneReason(reason, BASE_SIMCTL_DEVICE)

    def test_runs_acquire_again__when_the_same_command_is_sent_after_a_c3_refusal(self):
        """after one C3 refusal, the same command runs `acquire` a second time — the guard neither waits nor remembers (G9 "The same command sent again runs `acquire` again"; D3)"""
        self.guard_command(FIRST_NEED_COMMAND)

        self.guard_command(FIRST_NEED_COMMAND)

        self.assertEqual(2, len(self.acquire_calls()))


class NoDeviceOnTheWantedRuntime(OneOrdinarySlotFree):

    def test_refuses_with_C3_and_leases_nothing__when_robolease_runtime_names_a_runtime_no_pool_device_has(self):
        """`ROBOLEASE_RUNTIME=iOS 26.5` with slot 1 free on iOS 27.2: `acquire` exits 3, the reason is C3 and nothing is leased (K1 "a wanted runtime no pool device has")"""
        reason = self.denial_reason(
            self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env(**{RUNTIME_VARIABLE: "iOS 26.5"})))

        self.assertEqual(1, len(self.acquire_calls()))
        self.assertEqual([], self.stored_leases_of(OWNER))
        self.assertPoolHadNoneReason(reason, BASE_SIMCTL_DEVICE)


# MARK: - Two guards of one session at once leave one slot leased

class TwoGuardsAtOnce(HookTestCase):
    """Slots 1 and 2 ordinary, both free: a guard that leased twice would get both."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store()

    def start_guard(self, command):
        process = subprocess.Popen([PYTHON, str(GUARD_SCRIPT)], cwd=str(self.work), env=self.hook_env(),
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, process)
        process.stdin.write(json.dumps(self.bash_payload(command)))
        process.stdin.close()
        return process

    @staticmethod
    def output_of(process):
        """(standard output, standard error) of a started guard, once it has exited."""
        stdout, stderr = process.stdout.read(), process.stderr.read()
        process.wait(timeout=TIMEOUT)
        return stdout, stderr

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.kill()
        process.wait()
        for stream in (process.stdout, process.stderr):
            if stream is not None and not stream.closed:
                stream.close()

    def test_leaves_one_slot_leased_and_both_reasons_name_it__for_two_guards_judging_boot_booted_at_once(self):
        """two guards of `session-abc` started together on `xcrun simctl boot booted` leave one slot leased to it, and both refusals name that slot's device — asking again as the same owner renews the same lease (Two-at-once paragraph; D8 a bare `acquire`)"""
        first, second = self.start_guard(FIRST_NEED_COMMAND), self.start_guard(FIRST_NEED_COMMAND)
        outputs = [self.output_of(process) for process in (first, second)]

        leased = self.stored_leases_of(OWNER)
        self.assertEqual(1, len(leased), leased)
        for (stdout, stderr), process in zip(outputs, (first, second)):
            with self.subTest(pid=process.pid):
                reason = self.denial_reason(subprocess.CompletedProcess([], process.returncode, stdout, stderr))
                self.assertIn(leased[0]["device_id"], reason)


if __name__ == "__main__":
    unittest.main()
