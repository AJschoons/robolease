"""What the guard reads before it judges (D4, D5, D6; rows 25, 33, 34): a command that names no
judged tool runs with no `robolease` call; `ROBOLEASE_GUARD=off` lets everything run and reads
nothing; a payload with no command text in it lets the call run.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH. It answers `status --json`
with no slot held by this session, so a command the guard judges would be refused."""
import json
import unittest

from tests.lease_harness import GUARD_VARIABLE, OTHER_OWNER, HookTestCase, status_slot


class NothingHeld(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(2, 2, owner=OTHER_OWNER))


# MARK: - D6 · no judged tool named (row 25)

class NoJudgedToolNamed(NothingHeld):

    def test_allows_a_command_naming_no_judged_tool__with_no_robolease_call(self):
        """`ls -la` runs and `robolease` is never called — the guard runs before every shell command and must not pay for `status` each time (D6; row 25)"""
        result = self.guard_command("ls -la")

        self.assertAllowed(result)
        self.assertEqual([], self.robolease_calls())

    def test_calls_robolease_status_json_once__for_a_command_naming_a_judged_tool(self):
        """`xcrun SIMCTL list` (the word in capitals) is read: one `robolease status --json` call — the four words are matched with letter case ignored (D6, D7)"""
        self.guard_command("xcrun SIMCTL list")

        self.assertEqual([["status", "--json"]], self.robolease_calls())


# MARK: - D5 · the off switch (row 33)

class OffSwitch(NothingHeld):

    def test_allows_everything_and_calls_nothing__with_the_switch_off_in_either_case(self):
        """`ROBOLEASE_GUARD=off` or `OFF` in the guard's environment lets `xcrun simctl shutdown all` run, with no `robolease` call (D5; row 33)"""
        for value in ("off", "OFF"):
            with self.subTest(value=value):
                result = self.guard_command("xcrun simctl shutdown all", env=self.hook_env(**{GUARD_VARIABLE: value}))

                self.assertAllowed(result)
                self.assertEqual([], self.robolease_calls())

    def test_judges_as_usual__with_the_switch_set_to_anything_else(self):
        """`ROBOLEASE_GUARD=on` leaves the guard on (D5 "any other value: the guard is on")"""
        self.denial_reason(self.guard_command("xcrun simctl shutdown all", env=self.hook_env(**{GUARD_VARIABLE: "on"})))

    def test_judges_as_usual__with_the_switch_inside_the_command_text(self):
        """`ROBOLEASE_GUARD=off xcrun simctl shutdown all` is refused: only the guard's own environment counts (D5)"""
        self.denial_reason(self.guard_command("ROBOLEASE_GUARD=off xcrun simctl shutdown all"))


# MARK: - D4 · a payload with no command text (row 34)

class NoCommandText(NothingHeld):

    def test_allows__for_payload_text_that_is_not_json(self):
        """a payload cut short, though its text holds `xcrun simctl shutdown all`, lets the call run: there is no command text (D4; row 34). Declared guard: no one compiling edit reddens it, since a payload that does not parse never reaches the rules; it protects against a guard that judges the raw text when parsing fails"""
        text = json.dumps(self.bash_payload("xcrun simctl shutdown all"))[:-2]

        self.assertAllowed(self.guard(text))

    def test_allows__for_a_bash_payload_with_no_tool_input(self):
        """a `Bash` payload with no `tool_input` lets the call run (D4; row 34). Declared guard: dropping the check only raises inside the guard, which then allows; it protects against a guard that looks for the command elsewhere in the payload"""
        payload = self.bash_payload("xcrun simctl shutdown all")
        del payload["tool_input"]

        self.assertAllowed(self.guard(payload))

    def test_allows__for_a_command_that_is_not_text(self):
        """`tool_input.command` as a list of words lets the call run (D4; row 34)"""
        payload = self.bash_payload("unused")
        payload["tool_input"]["command"] = ["xcrun", "simctl", "shutdown", "all"]

        self.assertAllowed(self.guard(payload))


if __name__ == "__main__":
    unittest.main()
