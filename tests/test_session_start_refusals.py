"""Session start that gets no device (D7, D9 as P9 amends it, D18; rows HS14, HS15, HS18, HS23):
with every slot leased by others, the exhausted context block, which carries no text from
`acquire`; with no spec, an unreadable store, an owner or runtime `acquire` refuses, or no
`robolease` on PATH, no context and one `systemMessage`, `acquire`'s standard error copied to the
hook script's, and only the owner line added to the environment file; and another session's dead
lease reaped without a shutdown.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. The session starts in
`OrchardApp`, an iOS project folder."""
import unittest

from tests.lease_harness import (
    ForcedStart, EARLIER_ENV_LINE, GONE_PID, OTHER_OWNER, OWNER, RUNTIME_VARIABLE, STARTED, HookTestCase,
    device_id, lease, lines_naming, options_of, pid_evidence, row, sim,
)


class InOrchardApp(ForcedStart, HookTestCase):

    def setUp(self):
        super().setUp()
        self.project = self.given_project("OrchardApp")

    def given_one_slot(self):
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def start_session(self, owner=OWNER, env=None):
        return self.session_start(self.payload(self.project, owner=owner), env=env)


# MARK: - R12 · no free device: the exhausted block (D7 "**3**: a context block ... it carries no text from `acquire`"; HS14)

class NoFreeDevice(InOrchardApp):
    """The one slot is held by `session-def`, working in `OtherApp`."""

    def setUp(self):
        super().setUp()
        self.given_one_slot()
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, cwd="/Users/you/work/OtherApp"))

    def test_exits_0_with_one_json_object_holding_a_context_block__when_every_slot_is_leased(self):
        """exit 3 from `acquire` still gives the agent a block — with nothing, it would reach for `booted` (D7; HS14; U1 check 10)"""
        result = self.start_session()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(self.context_of(result).strip(), result.stdout)

    def test_holds_no_other_owner_folder_or_device_text__when_every_slot_is_leased(self):
        """the exhausted block names neither `session-def`, nor a folder, nor a device — `acquire`'s listing of holders is another agent's text (D7 "it carries no text from `acquire`"; U1 check 10)"""
        context = self.context_of(self.start_session())

        for text in (OTHER_OWNER, "OtherApp", "OrchardApp", "Example Sim 1", device_id(1)):
            with self.subTest(text):
                self.assertNotIn(text, context)


# MARK: - R13 · a start that cannot lease: a systemMessage, no context (D7 "**Any other status** ... one JSON object whose top-level `systemMessage` is one fixed sentence plus the exit status"; HS15, HS18)

class CannotLease(InOrchardApp):

    def test_returns_a_system_message_naming_4_and_no_context__when_there_is_no_spec(self):
        """no pool spec, exit 4: the person sees why the session has no device (D7; HS15; U1 check 11)"""
        message = self.system_message_of(self.start_session())

        self.assertTrue(lines_naming(message, 4), message)

    def test_copies_acquires_standard_error__when_there_is_no_spec(self):
        """`acquire`'s message naming the missing spec reaches the hook script's standard error (D7 "its standard error is copied"; U1 check 11)"""
        result = self.start_session()

        self.assertIn(str(self.spec_path), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_returns_a_system_message_naming_5_and_no_context__when_the_store_cannot_be_opened(self):
        """an unreadable store, exit 5: a `systemMessage`, not a traceback (D7; HS18; U1 check 11)"""
        self.given_one_slot()
        self.given_store()
        self.given_unopenable(self.store_path)

        message = self.system_message_of(self.start_session())

        self.assertTrue(lines_naming(message, 5), message)

    def test_copies_acquires_standard_error__when_the_store_cannot_be_opened(self):
        """`acquire`'s message naming the store reaches the hook script's standard error (D7; U1 check 11)"""
        self.given_one_slot()
        self.given_store()
        self.given_unopenable(self.store_path)

        result = self.start_session()

        self.assertIn(str(self.store_path), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_returns_a_system_message_naming_2__when_the_session_id_is_bad_owner(self):
        """`bad owner!` is passed to `acquire`, which refuses it with exit 2 — the hook script does not check the form itself (D6; D7; U1 check 11)"""
        self.given_one_slot()

        message = self.system_message_of(self.start_session(owner="bad owner!"))

        self.assertTrue(lines_naming(message, 2), message)
        self.assertEqual(["bad owner!"], [options_of(argv).get("--owner") for argv in self.acquire_calls()])

    def test_copies_acquires_usage_to_its_standard_error__when_the_session_id_is_bad_owner(self):
        """`acquire`'s usage line reaches the hook script's standard error (D7; U1 check 11)"""
        self.given_one_slot()

        result = self.start_session(owner="bad owner!")

        self.assertIn("usage: robolease acquire", result.stderr)

    def test_returns_a_system_message_naming_2__when_the_runtime_is_outside_its_form(self):
        """`ROBOLEASE_RUNTIME=26.5;x` is passed to `acquire`, which refuses it with exit 2 (D6 "`acquire` refuses a bad one with exit 2"; D7)"""
        self.given_one_slot()

        message = self.system_message_of(self.start_session(env=self.hook_env(**{RUNTIME_VARIABLE: "26.5;x"})))

        self.assertTrue(lines_naming(message, 2), message)

    def test_returns_a_system_message_naming_robolease_and_no_exit_status__when_robolease_is_not_on_path(self):
        """no `robolease` on PATH: a `systemMessage` naming the command and no number, not a traceback — answered with the exit-status message, the person would look for a failure in a command that never ran (D7 "**No `robolease` on `PATH`**: the same object, its sentence saying the command was not found, with no status"; U1 check 11; U3 check 6)"""
        self.given_one_slot()

        result = self.start_session(env=self.hook_env_without_robolease())

        message = self.system_message_of(result)
        self.assertIn("robolease", message)
        self.assertNotRegex(message, r"[0-9]")
        self.assertNotIn("Traceback", result.stderr)

    def test_appends_only_the_owner_line__when_there_is_no_spec(self):
        """exit 4 adds `export ROBOLEASE_OWNER=session-abc` and no device line — the session could not acquire by hand as itself, and a device line would name a device it does not hold (P9 "on every path: ... any exit status of `acquire`", "`ROBOLEASE_DEVICE_ID` is written as before, on exit 0"; U3 checks 1 and 7; was `test_leaves_the_environment_file__when_there_is_no_spec`)"""
        self.start_session()

        self.assertEqual([EARLIER_ENV_LINE, "export ROBOLEASE_OWNER=%s" % OWNER], self.env_file_lines())


# MARK: - R14 · another session's dead lease is reaped, not shut down (D18; HS23)

class AnotherSessionsDeadLease(InOrchardApp):
    """Slot 1 is held by `session-def`, whose pid is gone; slot 2 is free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID, STARTED)))

    def test_removes_the_dead_lease__when_the_session_starts(self):
        """the start reaps `session-def`'s lease — a dead session's device would stay leased (D18; HS23; U1 check 12)"""
        self.start_session()

        self.assertEqual([], self.stored_leases_of(OTHER_OWNER))

    def test_records_no_shutdown__when_the_session_starts_and_reaps(self):
        """no `simctl shutdown` runs at session start — the reaped device may be another tool's (D18 "session start shuts nothing down"; U1 check 12)"""
        self.start_session()

        self.assertEqual([], self.shutdowns())


if __name__ == "__main__":
    unittest.main()
