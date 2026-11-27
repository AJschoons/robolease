"""A NUL in the payload (P10, 004's D7 as amended; U3 check 4): a `session_id` or a `cwd` holding a
NUL starts no `acquire`; session start exits 0 with one JSON object whose `systemMessage` tells
the person, no `hookSpecificOutput` and no traceback; a NUL `cwd` with a `session_id` in the owner
form still gets P9's owner line. Session end with a NUL `session_id` exits 0, prints nothing and
starts no `release`. The words are the session's; only facts about them are asserted.

Every hook script runs under `tests.support.scratch_env`, set up by `tests/lease_harness.py`: the
fake `xcrun` and the fake `ps` first on PATH, a recording `robolease` and `bin/` behind them. The
payload is sent as JSON, so a NUL travels as `\\u0000`."""
import unittest

from tests.lease_harness import CLOCK, EARLIER_ENV_LINE, OWNER, HookTestCase, lease, row, sim

NUL_OWNER = "a\u0000b"
NUL_FOLDER = "/x\u0000y"
OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
OWNER_CANARY_HEAD, OWNER_CANARY_TAIL = "nul-owner-4041", "canary-9091"
FOLDER_CANARY_HEAD, FOLDER_CANARY_TAIL = "/Users/you/NulFolder-5051", "canary-8081"
LONG_WAIT = 30


class OneFreeSlotInOrchardApp(HookTestCase):
    """Slot 1, `Example Sim 1`, listed and free; `OrchardApp` is an iOS project folder, so a usable
    payload naming it would lease."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("OrchardApp")

    def start_with(self, owner, folder):
        return self.session_start({"session_id": owner, "cwd": folder, "hook_event_name": "SessionStart",
                                   "source": "startup"})


# MARK: - R6 · a NUL session_id: a systemMessage and no acquire (P10 "A `session_id` or `cwd` that holds a NUL starts no `acquire`: session start returns a `systemMessage` and exits 0")

class NulSessionId(OneFreeSlotInOrchardApp):

    def test_exits_0_with_a_system_message_and_no_context__for_a_session_id_holding_a_nul(self):
        """`a\\u0000b`: exit 0, one object with a `systemMessage` and no `hookSpecificOutput` — today the start says nothing and the person never learns why (P10; U3 check 4)"""
        self.system_message_of(self.start_with(NUL_OWNER, str(self.project)))

    def test_runs_no_acquire_and_stores_no_lease__for_a_session_id_holding_a_nul(self):
        """`a\\u0000b` reaches no `acquire` and the store holds no lease (P10 "starts no `acquire`"; U3 check 4)"""
        self.start_with(NUL_OWNER, str(self.project))

        self.assertEqual(([], []), (self.acquire_calls(), self.stored_leases()))

    def test_prints_no_traceback__for_a_session_id_holding_a_nul(self):
        """the NUL is answered, not raised — a traceback is shown to the person (P10; U3 check 4 "prints no traceback")"""
        result = self.start_with(NUL_OWNER, str(self.project))

        self.assertNotIn("Traceback", result.stderr)

    def test_writes_no_line__for_a_session_id_holding_a_nul(self):
        """a NUL is outside the owner form: the environment file keeps its one line (P9 "A `session_id` outside the form writes no line")"""
        self.start_with(NUL_OWNER, str(self.project))

        self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())

    def test_holds_no_text_of_the_session_id__in_the_system_message(self):
        """neither side of the NUL in `nul-owner-4041\\u0000canary-9091` reaches the message — a payload's text would be shown to the person (P10 "returns a `systemMessage`"; hotspot "comes from a field checked against its form or from fixed text")"""
        message = self.system_message_of(self.start_with(OWNER_CANARY_HEAD + "\u0000" + OWNER_CANARY_TAIL,
                                                         str(self.project)))

        for text in (OWNER_CANARY_HEAD, OWNER_CANARY_TAIL):
            with self.subTest(text):
                self.assertNotIn(text, message)


# MARK: - R7 · a NUL cwd: a systemMessage, no acquire, and still the owner line (P10 "A NUL `cwd` with a `session_id` in the owner form still gets P9's owner line")

class NulFolder(OneFreeSlotInOrchardApp):

    def test_exits_0_with_a_system_message_and_no_context__for_a_cwd_holding_a_nul(self):
        """`session-abc` in `/x\\u0000y`: exit 0, one object with a `systemMessage` and no `hookSpecificOutput` (P10; U3 check 4)"""
        self.system_message_of(self.start_with(OWNER, NUL_FOLDER))

    def test_runs_no_acquire_and_stores_no_lease__for_a_cwd_holding_a_nul(self):
        """`/x\\u0000y` reaches no `acquire` and the store holds no lease (P10 "starts no `acquire`"; U3 check 4)"""
        self.start_with(OWNER, NUL_FOLDER)

        self.assertEqual(([], []), (self.acquire_calls(), self.stored_leases()))

    def test_prints_no_traceback__for_a_cwd_holding_a_nul(self):
        """the NUL is answered, not raised (P10; U3 check 4 "prints no traceback")"""
        result = self.start_with(OWNER, NUL_FOLDER)

        self.assertNotIn("Traceback", result.stderr)

    def test_appends_only_the_owner_line__for_a_cwd_holding_a_nul(self):
        """`session-abc` is in the owner form, so the owner line is written and no device line — the session could not acquire by hand as itself (P10 "still gets P9's owner line"; P9)"""
        self.start_with(OWNER, NUL_FOLDER)

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_holds_no_text_of_the_folder__in_the_system_message(self):
        """neither side of the NUL in the folder reaches the message (P10 "returns a `systemMessage`"; P10 for exit 3 "no folder name"; hotspot "comes from a field checked against its form or from fixed text")"""
        message = self.system_message_of(self.start_with(OWNER, FOLDER_CANARY_HEAD + "\u0000" + FOLDER_CANARY_TAIL))

        for text in (FOLDER_CANARY_HEAD, "NulFolder-5051", FOLDER_CANARY_TAIL):
            with self.subTest(text):
                self.assertNotIn(text, message)


# MARK: - R8 · session end with a NUL session_id starts nothing (P10 "and session end starts nothing")

class SessionEndWithANul(HookTestCase):
    """`session-abc` holds slot 1 on <1>, booted; time is the clock seam and session end waits up
    to 30 seconds through its seam, so a release it starts has finished when it exits."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))

    def test_exits_0_printing_nothing__for_a_session_id_holding_a_nul(self):
        """`a\\u0000b` at session end: exit 0, nothing on standard output, no traceback (P10; D2 "At session end it prints nothing"; U3 check 4)"""
        result = self.session_end(self.end_payload(owner=NUL_OWNER))

        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_starts_no_release__for_a_session_id_holding_a_nul(self):
        """`a\\u0000b` reaches no `robolease release` (P10 "session end starts nothing"; U3 check 4)"""
        self.session_end(self.end_payload(owner=NUL_OWNER))

        self.assertEqual([], self.release_calls())

    def test_releases_the_sessions_leases__for_a_usable_session_id_with_a_cwd_holding_a_nul(self):
        """`session-abc` in `/x\\u0000y` still gives its leases back — session end reads no folder, and a lease acquired by hand would never go back (D3 "Session end reads neither it nor the folder"; assumed Q3)"""
        self.session_end(self.end_payload(folder=NUL_FOLDER))

        self.assertEqual([["release", "--owner", OWNER]], self.release_calls())


if __name__ == "__main__":
    unittest.main()
