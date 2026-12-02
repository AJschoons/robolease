"""Session start when no device is free tells the person as well as the agent (P10, 004's D7 as
amended; U3 check 3): on exit 3 from `acquire`, one JSON object holding both D7's context block
and a top-level `systemMessage`, one fixed sentence that carries no text from `acquire`, no other
owner's string and no folder name. The words are the session's; only those facts are asserted.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. The session starts in
`OrchardApp`, an iOS project folder."""
import unittest

from tests.lease_harness import ForcedStart, OTHER_OWNER, HookTestCase, lease, row, sim

STDOUT_CANARY = "stdout-canary-6061"
STDERR_CANARY = "stderr-canary-7072"


class EveryLeasedByOthers(ForcedStart, HookTestCase):
    """The one slot, `Example Sim 1`, is held by `session-def`, working in `OtherApp`."""

    def setUp(self):
        super().setUp()
        self.project = self.given_project("OrchardApp")
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, cwd="/Users/you/work/OtherApp"))

    def start_session(self):
        return self.session_start(self.payload(self.project))

    def message_of(self, result):
        """The printed object's top-level `systemMessage`, which must be text that is not blank."""
        message = self.printed_object(result).get("systemMessage")
        self.assertIsInstance(message, str, result.stdout)
        self.assertTrue(message.strip(), result.stdout)
        return message


# MARK: - R4 · exit 3 returns the context block and a systemMessage in one object (P10 "On exit 3 session start returns one JSON object holding both the context block of D7 and a top-level `systemMessage`")

class BlockAndMessage(EveryLeasedByOthers):

    def test_exits_0_with_one_json_object_holding_a_context_block_and_a_system_message__when_every_slot_is_leased(self):
        """exit 3 gives one object with `hookSpecificOutput.additionalContext` and a top-level `systemMessage` — the person would not learn why the session uses no simulator (P10; U3 check 3)"""
        result = self.start_session()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(self.context_of(result).strip(), result.stdout)
        self.message_of(result)


# MARK: - R5 · the message carries nothing but fixed text (P10 "It carries no text from `acquire`, no other owner's string and no folder name")

class OnlyFixedText(EveryLeasedByOthers):

    def test_names_no_other_owner_and_no_folder__in_the_system_message(self):
        """the message names neither `session-def`, nor `OtherApp`, nor the session's own folder — the person would be shown another session's text (P10; U3 check 3)"""
        message = self.message_of(self.start_session())

        for text in (OTHER_OWNER, "OtherApp", "OrchardApp", str(self.project)):
            with self.subTest(text):
                self.assertNotIn(text, message)

    def test_holds_no_text_from_acquire__in_the_system_message(self):
        """`acquire`'s standard output and error on exit 3 reach no part of the message — a holder's text would be shown to the person (P10 "It carries no text from `acquire`"; hotspot "comes from a field checked against its form or from fixed text")"""
        self.given_robolease_answering(STDOUT_CANARY + "\n", exit_code=3, stderr=STDERR_CANARY + "\n")

        message = self.message_of(self.start_session())

        for text in (STDOUT_CANARY, STDERR_CANARY):
            with self.subTest(text):
                self.assertNotIn(text, message)


if __name__ == "__main__":
    unittest.main()
