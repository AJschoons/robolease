"""Where the guard takes no first-need lease (G6 to G8, G10 to G12, G15 (b),
D9, D14): a command refused by a rule that is not a simulator rule, a command the guard allows, a
session that holds a device, `ROBOLEASE_AUTO=off`, and a `status` the guard cannot read are
answered with no `acquire`; an `acquire` that cannot run, fails, outlasts its limit
or prints a lease the guard cannot use leaves the refusal for a session holding nothing.

Each row's answer is the refusal text built from the guard's constants (`tests/lease_harness.py`,
`base_refusal`). Every guard runs as `/usr/bin/python3
<script>` under `tests.support.scratch_env`, set up by `tests/lease_harness.py`: a recording
`robolease` first on PATH runs the checkout's `bin/robolease` against a scratch spec and store
unless a test answers a verb itself, so an `acquire` a row forbids would lease slot 1."""
import json
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, BASE_ADMIN, BASE_DEVICECTL_DEVICE, BASE_HELD_ONE, BASE_HELD_PHYSICAL_ONE, BASE_KILL,
    BASE_OPAQUE, BASE_SIMCTL_DEVICE, BASE_SIMCTL_POOL, DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_UDID,
    HookTestCase, base_refusal, base_refusal_holding_nothing, device_id, lease, on_request_row, row, sim,
    status_slot,
)

H = device_id(1)
X = device_id(2)
P = PHONE_UDID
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

    def assertNothingLeased(self):
        """No `acquire` ran and `session-abc` holds no lease."""
        self.assertEqual(([], []), (self.acquire_calls(), self.stored_leases_of(OWNER)))


# MARK: - G6 · refused by a rule that is not a simulator rule

class RefusedByAnotherRule(OneOrdinarySlotFree):

    def test_refuses_as_at_the_base_with_no_acquire__for_text_the_guard_cannot_read(self):
        """`bash -c 'xcrun simctl boot booted'`: the opaque-text refusal with the `acquire` line, and no `acquire` (G6)"""
        reason = self.denial_reason(self.guard_command("bash -c 'xcrun simctl boot booted'"))

        self.assertEqual(base_refusal_holding_nothing(BASE_OPAQUE, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__for_a_pool_changing_simctl_subcommand(self):
        """`xcrun simctl delete unavailable`: the pool rule's refusal, and no `acquire` (G6)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl delete unavailable"))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_POOL, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__for_a_devicectl_device_command(self):
        """`xcrun devicectl device reboot --device P`: the `devicectl device` refusal, and no `acquire` — a physical device is never leased at first need (G6; Out of scope)"""
        reason = self.denial_reason(self.guard_command("xcrun devicectl device reboot --device %s" % P))

        self.assertEqual(base_refusal_holding_nothing(BASE_DEVICECTL_DEVICE, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__for_killall_simulator(self):
        """`killall Simulator`: the kill rule's refusal, and no `acquire` (G6)"""
        reason = self.denial_reason(self.guard_command("killall Simulator"))

        self.assertEqual(base_refusal_holding_nothing(BASE_KILL, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__for_robolease_admin(self):
        """`robolease-admin reap`: the admin rule's refusal, and no `acquire` (G6)"""
        reason = self.denial_reason(self.guard_command("robolease-admin reap"))

        self.assertEqual(base_refusal_holding_nothing(BASE_ADMIN, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__for_robolease_admin_then_boot_booted(self):
        """`robolease-admin reap; xcrun simctl boot booted`: the first refusing segment is `robolease-admin`'s, so the refusal and no `acquire` (G15 (b), K2)"""
        reason = self.denial_reason(self.guard_command("robolease-admin reap; xcrun simctl boot booted"))

        self.assertEqual(base_refusal_holding_nothing(BASE_ADMIN, OWNER), reason)
        self.assertNothingLeased()


# MARK: - G7 · a command the guard allows

class Allowed(OneOrdinarySlotFree):

    def test_allows_with_no_acquire__for_list_build_with_no_destination_a_generic_destination_and_ls(self):
        """`xcrun simctl list`, `xcodebuild build -scheme App`, `xcodebuild build -scheme App -destination generic/platform=iOS` and `ls -la` run, and no `acquire` (G7)"""
        for command in ("xcrun simctl list", "xcodebuild build -scheme App",
                        "xcodebuild build -scheme App -destination generic/platform=iOS", "ls -la"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))
        self.assertNothingLeased()


# MARK: - G8, D14 · a session that holds a device

class HoldsASimulator(OneOrdinarySlotFree):
    """`session-abc` holds slot 1 (`H`); slot 2 is `session-def`'s; slot 3 is free, so a first-need
    lease would have a slot to take."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER), lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def test_refuses_boot_booted_naming_H_as_at_the_base_with_no_acquire(self):
        """holding `H`, with slot 3 free, `xcrun simctl boot booted` is refused naming `H`, and no `acquire` (G8)"""
        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (H, H)), reason)
        self.assertEqual([], self.acquire_calls())

    def test_allows_boot_of_the_device_variable_with_no_acquire(self):
        """holding `H`, `xcrun simctl boot $ROBOLEASE_DEVICE_ID` runs — the variable counts while a simulator is held (G8; D11)"""
        self.assertAllowed(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))
        self.assertEqual([], self.acquire_calls())


class HoldsAPhysicalDevice(OneOrdinarySlotFree):
    """`status` alone is answered: slot 20's phone `P` leased to `session-abc`, slot 1 free; `acquire`
    would run the checkout's `robolease` and lease slot 1."""

    @staticmethod
    def phone_slot(owner):
        return dict(status_slot(20, 0, owner=owner), kind=DEVICE_KIND, device_id=P)

    def test_refuses_boot_booted_naming_the_phone_as_at_the_base_with_no_acquire__when_only_a_phone_is_held(self):
        """holding only `P`, `xcrun simctl boot booted` is refused naming `P`, and no first-need lease (D14; G8)"""
        self.given_status_answer_only(status_slot(1, 1), status_slot(2, 2, owner=OTHER_OWNER), self.phone_slot(OWNER))

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_PHYSICAL_ONE % (P, P, P)), reason)
        self.assertNothingLeased()

    def test_refuses_boot_booted_naming_both_as_at_the_base_with_no_acquire__when_a_simulator_and_a_phone_are_held(self):
        """holding `X` and `P`, `xcrun simctl boot booted` is refused naming both, and no `acquire` (G8 "or both")"""
        self.given_status_answer_only(status_slot(1, 1), status_slot(2, 2, owner=OWNER), self.phone_slot(OWNER))

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, BASE_HELD_ONE % (X, X) + BASE_HELD_PHYSICAL_ONE % (P, P, P)),
                         reason)
        self.assertEqual([], self.acquire_calls())


# MARK: - G10 · `ROBOLEASE_AUTO=off`

class AutoOff(OneOrdinarySlotFree):

    def test_refuses_with_the_acquire_line_and_runs_no_acquire__when_auto_is_off_OFF_or_Off(self):
        """`ROBOLEASE_AUTO` `off`, `OFF` or `Off`: `boot booted` is refused with the `acquire` line, and nothing is leased (G10; D2 "`off`: nothing is leased automatically")"""
        for value in ("off", "OFF", "Off"):
            with self.subTest(value=value):
                reason = self.denial_reason(
                    self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env(**{AUTO_VARIABLE: value})))

                self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertNothingLeased()


# MARK: - G11 · an `acquire` that leases nothing the guard can use

class AcquireUnusable(OneOrdinarySlotFree):

    def test_refuses_as_at_the_base__when_acquire_exits_5_or_2(self):
        """`acquire` exiting 5 or 2: the refusal with the `acquire` line (G11 "exits with anything but 0 or 3")"""
        for code in (5, 2):
            with self.subTest(exit=code):
                self.given_answer_for("acquire", "", exit_code=code, stderr="robolease: example failure\n")

                reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

                self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)

    def test_refuses_as_at_the_base_and_prints_none_of_it__when_acquire_prints_a_lease_the_guard_cannot_use(self):
        """`acquire` exiting 0 with `granted`, `[]`, or a lease whose `device_id` is `$(touch pwned)`: the refusal, and none of that text printed (G11 "prints a lease the guard cannot use"; Invariant "only text inside the forms reaches ... a reason")"""
        outside = dict(lease(1, "Example Sim 1", 1, owner=OWNER), device_id="$(touch pwned)")
        for line in ("granted", "[]", json.dumps(outside)):
            with self.subTest(line=line):
                self.given_answer_for("acquire", line + "\n")

                result = self.guard_command(FIRST_NEED_COMMAND)

                self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), self.denial_reason(result))
                self.assertNotIn("pwned", result.stdout)

    def test_refuses_as_at_the_base_naming_no_device__when_acquire_outlasts_its_limit(self):
        """`acquire` answering a lease on `H` after 5 seconds, its limit 0.5: the refusal, and `H` named nowhere — the guard prints no device it did not read from a lease line (G11 "outlasts D12's limit"; D12; hotspot "the guard's `acquire` cut off at its limit")"""
        self.given_acquire_limit(0.5)
        self.given_answer_for("acquire", json.dumps(lease(1, "Example Sim 1", 1, owner=OWNER)) + "\n",
                              delay=5)

        result = self.guard_command(FIRST_NEED_COMMAND)

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), self.denial_reason(result))
        self.assertNotIn(H, result.stdout)

    def test_refuses_as_at_the_base__when_acquire_cannot_run(self):
        """`status` answered, then no `robolease` left on PATH for `acquire`: the refusal (G11 "`acquire` cannot run")"""
        self.given_status_answer_only(status_slot(1, 1), status_slot(2, 2, owner=OTHER_OWNER), gone_after=True)

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND, env=self.hook_env_without_checkout_robolease()))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)


# MARK: - G12, D9 · a `status` that cannot be read, or a session id outside the owner form

class StatusUnreadable(OneOrdinarySlotFree):

    def test_refuses_as_at_the_base_with_no_acquire__when_status_exits_5_or_1(self):
        """`status` exiting 5 or 1, `acquire` free to lease slot 1: the refusal, and nothing leased — "cannot say" is not "holds nothing" (G12; D9; hotspot `held_ids`)"""
        for code in (5, 1):
            with self.subTest(exit=code):
                self.given_answer_for("status", "", exit_code=code, stderr="robolease: example failure\n")

                reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

                self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__when_status_prints_a_report_that_cannot_be_read(self):
        """`status` exiting 0 with `slot 1 free`, or an object with no `slots` list: the refusal, and nothing leased (G12 "`status` cannot be read"; D9 "`status` was read with exit 0")"""
        for printed in ("slot 1 free\n", json.dumps({"schema": 1}) + "\n", json.dumps({"slots": "none"}) + "\n"):
            with self.subTest(printed=printed):
                self.given_answer_for("status", printed)

                reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

                self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__when_status_outlasts_its_limit(self):
        """`status` answering after 5 seconds, its limit 0.5: the refusal, and nothing leased (G12 "outlasts its limit")"""
        self.given_status_limit(0.5)
        self.given_answer_for("status", json.dumps({"schema": 1, "slots": [status_slot(1, 1)]}) + "\n", delay=5)

        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertNothingLeased()

    def test_refuses_as_at_the_base_with_no_acquire__when_the_session_id_is_outside_the_owner_form(self):
        """`session abc`, with the real `status` and slot 1 free: the refusal naming no `acquire` line, and no `acquire` (G12 "the payload's session id is not in the owner form"; D9)"""
        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND, owner="session abc"))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE), reason)
        self.assertEqual([], self.acquire_calls())

    def test_refuses_as_at_the_base_with_no_acquire__when_the_payload_has_no_session_id(self):
        """no `session_id`, with the real `status` and slot 1 free: the refusal naming no `acquire` line, and no `acquire` (G12; D9 "the session id is in the owner form")"""
        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND, owner=None))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE), reason)
        self.assertEqual([], self.acquire_calls())


if __name__ == "__main__":
    unittest.main()
