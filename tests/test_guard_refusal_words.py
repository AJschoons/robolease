"""The guard's refusal words (026's V1 to V8, O1; D8, D9): a session that holds a device and is
refused by the `simctl` device rule, the `xcodebuild` destination rule or the `devicectl device`
rule for a segment with a `$` word is told, in one more sentence, that the guard does not read
shell variables and to write the id out. The device variable as a `simctl` word or as an
`xcodebuild` `id=` value is no `$` word. No other reason gains that sentence, and a first-need
refusal names the session id the lease is under.

The sentence's words are the implementer's; only D8's bound is asserted
(`assertShellVariableReason`), and D9's by `assertFirstNeedReason`'s `owner`. Every other reason
is the base's, to the character (`base_refusal`).

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. `SessionHoldsH` and `SessionHoldsP`: a recording `robolease` first on
PATH answers `status --json`. `SessionHoldsNothing`: it runs the checkout's `bin/robolease` on a
scratch spec and store in which slot 1 (`H`) is free and slot 2 (`X`) is leased to another
session, so an `acquire` leases `H`."""
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, BASE_DEVICECTL_DEVICE, BASE_HELD_ONE, BASE_HELD_PHYSICAL_ONE, BASE_OPAQUE, BASE_SIMCTL_DEVICE,
    BASE_SIMCTL_POOL, BASE_XCODEBUILD_DESTINATION, BASE_XCODEBUILD_TEST, DEVICE_KIND, OTHER_OWNER, OWNER, PHONE_SLOT,
    PHONE_UDID, THIRD_OWNER, HookTestCase, base_refusal, base_refusal_holding_nothing, device_id, lease,
    on_request_row, row, sim, status_slot,
)

H = device_id(1)
X = device_id(2)
P = PHONE_UDID
HELD_H = BASE_HELD_ONE % (H, H)
HELD_P = BASE_HELD_PHYSICAL_ONE % (P, P, P)
# V1's command: a device id put in a shell variable, then the variable as the device word.
V1_COMMAND = 'UDID=%s; xcrun simctl spawn "$UDID" launchctl getenv K' % H


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))


class SessionHoldsP(HookTestCase):
    """The session holds slot 20's physical device `P`, and nothing else."""

    def setUp(self):
        super().setUp()
        self.given_status_answer(dict(status_slot(PHONE_SLOT, 0, owner=OWNER), kind=DEVICE_KIND, device_id=P),
                                 status_slot(2, 2, owner=OTHER_OWNER))


class SessionHoldsNothing(HookTestCase):
    """Slots 1 and 2 ordinary, `Example Sim 1` (`H`) and `Example Sim 2` (`X`), and slot 12 on
    request; all listed and shut down. Slot 2 is leased to `session-def`, so slot 1 is the one
    ordinary slot free and `session-abc` holds nothing."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), on_request_row(12, "Example Sim 12")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 12", 12))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def slots_leased_to(self, owner):
        return [entry["slot"] for entry in self.stored_leases_of(owner)]


# MARK: - D8 · a device named by a shell variable, while a device is held (V1 to V3)

class ShellVariableWhileHoldingH(SessionHoldsH):

    def test_refuses_with_the_simctl_rule_naming_H_then_the_shell_variable_sentence__for_spawn_of_a_variable(self):
        """V1: `UDID=H; xcrun simctl spawn "$UDID" launchctl getenv K` is refused by the `simctl` rule, names `H` as at the base, then says to write the id out, then the rules sentence — an agent told only "name a held device" retries with another variable (D8) (assumed Qc)"""
        reason = self.denial_reason(self.guard_command(V1_COMMAND))

        self.assertShellVariableReason(reason, BASE_SIMCTL_DEVICE, HELD_H)

    def test_refuses_with_the_destination_rule_then_the_shell_variable_sentence__for_a_destination_id_by_variable(self):
        """V2: `xcodebuild test -scheme S -destination "id=$SIM_ID"` is refused by the destination rule, with D8's sentence (D8) (assumed Qc)"""
        reason = self.denial_reason(self.guard_command('xcodebuild test -scheme S -destination "id=$SIM_ID"'))

        self.assertShellVariableReason(reason, BASE_XCODEBUILD_DESTINATION, HELD_H)

    def test_refuses_with_the_shell_variable_sentence__for_a_variable_in_single_quotes(self):
        """V10 (derived): `xcrun simctl boot '$UDID'` is refused with D8's sentence — the guard cannot tell `'$X'` from `"$X"`, and both count (D8) (assumed Qc)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot '$UDID'"))

        self.assertShellVariableReason(reason, BASE_SIMCTL_DEVICE, HELD_H)


class ShellVariableWhileHoldingP(SessionHoldsP):

    def test_refuses_with_the_devicectl_rule_naming_P_then_the_shell_variable_sentence__for_a_device_by_variable(self):
        """V3: holding the physical device `P`, `xcrun devicectl device process launch --device "$PHONE" app` is refused by the `devicectl device` rule, names `P` as at the base, then D8's sentence (D8) (assumed Qc)"""
        reason = self.denial_reason(
            self.guard_command('xcrun devicectl device process launch --device "$PHONE" app'))

        self.assertShellVariableReason(reason, BASE_DEVICECTL_DEVICE, HELD_P)

    def test_refuses_with_the_shell_variable_sentence__for_devicectl_aimed_at_the_device_variable(self):
        """V11 (derived): holding `P`, `xcrun devicectl device reboot --device $ROBOLEASE_DEVICE_ID` is refused with D8's sentence — only the `simctl` and `xcodebuild` rules exempt the device variable (D8 "For the `simctl` and `xcodebuild` rules") (assumed Qc)"""
        reason = self.denial_reason(self.guard_command("xcrun devicectl device reboot --device $ROBOLEASE_DEVICE_ID"))

        self.assertShellVariableReason(reason, BASE_DEVICECTL_DEVICE, HELD_P)


# MARK: - D8 · where the reason gains nothing (V4, V6 to V8, V12, V13)

class NoShellVariableSentence(SessionHoldsH):

    def test_refuses_with_the_base_reason_to_the_character__when_the_segment_holds_no_dollar(self):
        """V4: `xcrun simctl boot X` and `xcrun simctl shutdown all` are refused with the base's reason, to the character — no `$` in the segment (D8; D16)"""
        for command in ("xcrun simctl boot %s" % X, "xcrun simctl shutdown all"):
            with self.subTest(command=command):
                self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, HELD_H),
                                 self.denial_reason(self.guard_command(command)))

    def test_allows_boot_of_the_device_variable(self):
        """V6: `xcrun simctl boot $ROBOLEASE_DEVICE_ID` runs while `H` is held, as at the base (D8 "The rule does not change")"""
        self.assertAllowed(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID"))

    def test_refuses_with_the_unreadable_rules_base_reason__for_a_variable_set_by_a_substitution(self):
        """V7: `UDID=$(./pick); xcrun simctl spawn "$UDID" ls` is refused with the unreadable rule's base reason and no D8 sentence (D8 "not the unreadable rule's")"""
        reason = self.denial_reason(self.guard_command('UDID=$(./pick); xcrun simctl spawn "$UDID" ls'))

        self.assertEqual(base_refusal(BASE_OPAQUE, HELD_H), reason)

    def test_refuses_with_the_base_reason_to_the_character__for_boot_of_the_device_variable_and_all(self):
        """V8: `xcrun simctl boot $ROBOLEASE_DEVICE_ID all` is refused by the `simctl` rule with the base's reason, to the character — the device variable is no `$` word (D8)"""
        reason = self.denial_reason(self.guard_command("xcrun simctl boot $ROBOLEASE_DEVICE_ID all"))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, HELD_H), reason)

    def test_refuses_with_the_base_reason_to_the_character__for_a_destination_id_of_the_device_variable_beside_X(self):
        """V9 (derived): `xcodebuild test -destination id=$ROBOLEASE_DEVICE_ID -destination id=X` is refused by the destination rule with the base's reason, to the character — the device variable as an `id=` value is no `$` word (D8)"""
        reason = self.denial_reason(self.guard_command(
            "xcodebuild test -destination id=$ROBOLEASE_DEVICE_ID -destination id=%s" % X))

        self.assertEqual(base_refusal(BASE_XCODEBUILD_DESTINATION, HELD_H), reason)

    def test_refuses_with_the_base_reason_to_the_character__when_the_dollar_word_is_in_another_segment(self):
        """V12 (derived): `echo $HOME; xcrun simctl boot X` is refused with the base's reason, to the character — the `$` word is not in the refused segment (D8 "a word of the refused segment holds a `$`")"""
        reason = self.denial_reason(self.guard_command("echo $HOME; xcrun simctl boot %s" % X))

        self.assertEqual(base_refusal(BASE_SIMCTL_DEVICE, HELD_H), reason)

    def test_refuses_with_the_base_reason_to_the_character__when_another_rule_refuses_a_segment_with_a_dollar_word(self):
        """V13 (derived): `xcrun simctl delete $UDID` (the pool rule) and `xcodebuild test -scheme $SCHEME` (the `xcodebuild test` rule) are refused with the base's reason, to the character — only three rules gain the sentence (D8 "the refusing rule is the `simctl` device rule, the `xcodebuild` destination rule or the `devicectl device` rule")"""
        for command, rule in (("xcrun simctl delete $UDID", BASE_SIMCTL_POOL),
                              ("xcodebuild test -scheme $SCHEME", BASE_XCODEBUILD_TEST)):
            with self.subTest(command=command):
                self.assertEqual(base_refusal(rule, HELD_H), self.denial_reason(self.guard_command(command)))


# MARK: - D8, D9 · a session that holds nothing (V5, O1)

class HoldingNothing(SessionHoldsNothing):

    def test_refuses_with_the_base_reason_for_holding_nothing__for_V1s_command_when_auto_is_off(self):
        """V5: holding nothing, `ROBOLEASE_AUTO=off`, V1's command is refused with the base's reason for a session that holds nothing, to the character, and nothing is leased (D8 "not one for a session that holds nothing")"""
        reason = self.denial_reason(self.guard_command(V1_COMMAND, env=self.hook_env(**{AUTO_VARIABLE: "off"})))

        self.assertEqual(base_refusal_holding_nothing(BASE_SIMCTL_DEVICE, OWNER), reason)
        self.assertEqual(([], []), (self.acquire_calls(), self.slots_leased_to(OWNER)))

    def test_leases_H_and_refuses_with_the_first_need_reason_and_no_shell_variable_sentence__for_V1s_command(self):
        """V5: holding nothing, on demand, V1's command leases slot 1 and is refused with the first-need reason naming `H`, without D8's sentence (D8 "not a first-need reason") (assumed Qd)"""
        reason = self.denial_reason(self.guard_command(V1_COMMAND))

        self.assertEqual([1], self.slots_leased_to(OWNER))
        self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H)
        self.assertNotRegex(reason, r"(?i)\bvariables?\b")

    def test_leases_H_and_refuses_with_the_first_need_reason_naming_H_and_the_session_id__for_boot_X(self):
        """O1: holding nothing, on demand, `xcrun simctl boot X` from session `session-abc`, and from `session-ghi`, leases slot 1 and is refused with the first-need reason naming `H` and that session id — so `robolease release --owner <id>` can be run (D9) (assumed Qe)"""
        for owner in (OWNER, THIRD_OWNER):
            with self.subTest(owner=owner):
                self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

                reason = self.denial_reason(self.guard_command("xcrun simctl boot %s" % X, owner=owner))

                self.assertEqual([1], self.slots_leased_to(owner))
                self.assertFirstNeedReason(reason, BASE_SIMCTL_DEVICE, H, owner=owner)

    def test_leases_H_and_allows_boot_of_H(self):
        """O1: holding nothing, on demand, `xcrun simctl boot H` leases slot 1 and runs — a command aimed at the leased device is still allowed (D9 changes only the reason; 025's G2)"""
        result = self.guard_command("xcrun simctl boot %s" % H)

        self.assertAllowed(result)
        self.assertEqual((1, [1]), (len(self.acquire_calls()), self.slots_leased_to(OWNER)))


if __name__ == "__main__":
    unittest.main()
