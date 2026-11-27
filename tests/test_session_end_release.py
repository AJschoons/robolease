"""Session end gives the session's devices back (D2, D3, D12; rows HE1 to HE3, HE5 to HE7): one
`robolease release --owner <session_id>`, every lease the session holds gone and its device shut
down in slot order, whatever `ROBOLEASE_AUTO` says and whatever the folder holds; exit 0 and
nothing on standard output, also when there is nothing to release or the release fails.

Every hook script runs as `/usr/bin/python3 <script> session-end` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. Time is the clock seam,
`CLOCK`. Session end's wait is 30 seconds through its seam, so the release it starts has finished
when it exits."""
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, CLOCK, OTHER_OWNER, OWNER, THIRD_OWNER, HookTestCase, contents_of, device_id, lease,
    row, sim,
)

LONG_WAIT = 30
NOT_JSON = b"not json"


class SessionHoldsSlot1(HookTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed and booted. `session-abc` holds slot 1 on <1> and
    `session-def` holds slot 2 on <2>; the session ran in `ExampleApp`, an iOS project folder."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(self.mine, self.theirs)
        self.project = self.given_project("ExampleApp")

    def end_session(self, env=None, folder=None):
        folder = self.project if folder is None else folder
        return self.session_end(self.end_payload(folder=folder), env=env, cwd=folder)


# MARK: - R4 · session end gives the session's lease back (D12 "starts `robolease release --owner <session_id>`"; HE2; U2 check 2)

class SessionEndReleases(SessionHoldsSlot1):

    def test_exits_0_printing_nothing__when_the_session_holds_a_lease(self):
        """session end exits 0 with nothing on standard output and no traceback — the harness discards it, and a traceback is shown to the person (D2 "At session end it prints nothing"; HE2 as "Rows that do not port" amends it; U2 check 2)"""
        result = self.end_session()

        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_removes_the_sessions_lease_and_keeps_the_other_owners__at_session_end(self):
        """the store comes to hold `session-def`'s lease only — a session's lease left behind keeps its device from every later session (D12; HE2; U2 check 2)"""
        self.end_session()

        self.assertEqual([self.theirs], self.stored_leases())

    def test_shuts_the_sessions_device_down_once__at_session_end(self):
        """one `simctl shutdown` of <1>, none of <2> — a booted simulator left behind eats the machine's memory (D12; HE2; U2 check 2)"""
        self.end_session()

        self.assertEqual([device_id(1)], self.shutdowns())

    def test_runs_only_robolease_release_with_the_session_as_owner__at_session_end(self):
        """the one `robolease` call is `release --owner session-abc`, with no other flag — a `--spec` or `--slot` of the hook's own would release from another pool or too little (D12 "starts `robolease release --owner <session_id>`"; U2 check 2)"""
        self.end_session()

        self.assertEqual([["release", "--owner", OWNER]], self.robolease_calls())


# MARK: - R6 · session end is not gated by `ROBOLEASE_AUTO` or the folder (D3 "Session end reads neither it nor the folder"; HE3; U2 check 4)

class SessionEndNotGated(SessionHoldsSlot1):

    def test_releases_the_lease_and_shuts_its_device_down__when_auto_is_off(self):
        """`ROBOLEASE_AUTO=off` still gives the lease back and shuts <1> down — a lease acquired by hand would outlive the session (D3; HE3; U2 check 4)"""
        self.end_session(env=self.hook_env(**{AUTO_VARIABLE: "off"}))

        self.assertEqual(([self.theirs], [device_id(1)]), (self.stored_leases(), self.shutdowns()))

    def test_releases_the_lease_and_shuts_its_device_down__in_a_folder_with_no_marker(self):
        """a session that ended in `Notes`, a folder with no marker, still gives the lease back and shuts <1> down — a session that moved out of its project would keep the device (D3; HE3; U2 check 4)"""
        notes = self.given_folder("Notes")

        self.end_session(folder=notes)

        self.assertEqual(([self.theirs], [device_id(1)]), (self.stored_leases(), self.shutdowns()))


# MARK: - R7 · with nothing usable to release, session end starts nothing and says nothing (D2, D12 "Nothing is started when the payload has no usable `session_id` or `robolease` is not on `PATH`"; HE1, HE6, HE7; U2 check 5)

class SessionEndWithNothingToDo(SessionHoldsSlot1):

    def setUp(self):
        super().setUp()
        self.store_before = contents_of(self.store_path)

    def assertDidNothing(self, result):
        """Exit 0, nothing on standard output, no traceback, the store as it was, no shutdown."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual((self.store_before, []), (contents_of(self.store_path), self.shutdowns()))

    def test_starts_nothing_and_exits_0__for_empty_input_or_text_that_is_not_json(self):
        """empty input and `not json` start no release and exit 0 — a non-zero exit is shown to the person at every session end (D2; HE1; U2 check 5)"""
        for text in ("", "not json"):
            with self.subTest(text=text):
                result = self.session_end(text, cwd=self.project)

                self.assertDidNothing(result)
                self.assertEqual([], self.release_calls())

    def test_starts_nothing_and_exits_0__for_an_array_null_or_a_string(self):
        """`[]`, `null` and `"x"` start no release and exit 0 with no traceback — a traceback is shown to the person (D2; HE6 by cause K; U2 check 5)"""
        for text in ("[]", "null", '"x"'):
            with self.subTest(text=text):
                result = self.session_end(text, cwd=self.project)

                self.assertDidNothing(result)
                self.assertEqual([], self.release_calls())

    def test_starts_nothing_and_exits_0__for_a_missing_empty_or_numeric_session_id(self):
        """no `session_id`, `""` and `5` start no release — a release with no owner is a usage error at best (D12 "no usable `session_id`"; D6's "usable"; HE1; U2 check 5)"""
        for document in ({"hook_event_name": "SessionEnd", "reason": "other"},
                         {"session_id": "", "hook_event_name": "SessionEnd"},
                         {"session_id": 5, "hook_event_name": "SessionEnd"}):
            with self.subTest(document=document):
                result = self.session_end(document, cwd=self.project)

                self.assertDidNothing(result)
                self.assertEqual([], self.release_calls())

    def test_changes_nothing_and_exits_0__for_a_session_that_holds_no_lease(self):
        """`session-ghi`, holding nothing, ends with exit 0, nothing printed, the store as it was and no shutdown — the other sessions' leases are not its to give back (D2; HE7 as "Rows that do not port" amends it; U2 check 5)"""
        result = self.session_end(self.end_payload(owner=THIRD_OWNER, folder=self.project), cwd=self.project)

        self.assertDidNothing(result)

    def test_changes_nothing_and_exits_0__when_robolease_is_not_on_path(self):
        """with no `robolease` on PATH session end exits 0, prints nothing, and the lease stays — a missing command must not become an error at every session end (D12; D2; U2 check 5)"""
        result = self.end_session(env=self.hook_env_without_robolease())

        self.assertDidNothing(result)


# MARK: - R7 · a release that fails is swallowed (D2 "exits 0 for every input and every failure"; HE5 by cause K)

class SessionEndWhenTheReleaseFails(SessionHoldsSlot1):

    def test_exits_0_printing_nothing_and_shutting_nothing_down__when_the_store_is_not_json(self):
        """`release` exiting 5 on an unreadable store leaves session end at exit 0 with nothing printed and nothing shut down — the hook's exit status is shown to the person, the release's is not (D2; HE5)"""
        self.given_bytes(self.store_path, NOT_JSON)

        result = self.end_session()

        self.assertEqual((0, "", []), (result.returncode, result.stdout, self.shutdowns()), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(NOT_JSON, contents_of(self.store_path))

    def test_exits_0_printing_nothing_and_changing_nothing__for_a_session_id_release_refuses(self):
        """a `session_id` of `bad owner!`, which `release` refuses, still ends with exit 0, nothing printed, the store as it was and no shutdown (D2; D6 "`acquire` refuses a bad one with exit 2", as `release` does)"""
        before = contents_of(self.store_path)

        result = self.session_end(self.end_payload(owner="bad owner!", folder=self.project), cwd=self.project)

        self.assertEqual((0, "", []), (result.returncode, result.stdout, self.shutdowns()), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(before, contents_of(self.store_path))


# MARK: - R4 · every lease the session holds goes back, shut down in slot order (U2 check 6)

class SessionHoldsTwoSlots(HookTestCase):
    """Slots 1 to 3, all listed and booted. `session-abc` holds slots 2 and 1, stored in that order;
    `session-def` holds slot 3."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"),
                           sim("Example Sim 3", 3, state="Booted"))
        self.theirs = lease(3, "Example Sim 3", 3, owner=OTHER_OWNER, clock=CLOCK)
        self.given_store(lease(2, "Example Sim 2", 2, owner=OWNER, clock=CLOCK),
                         lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), self.theirs)
        self.project = self.given_project("ExampleApp")

    def test_shuts_down_device_1_then_device_2__at_session_end(self):
        """two shutdowns, <1> then <2>, in slot order whatever the store's order — a lease left out stays booted (U2 check 6)"""
        self.session_end(self.end_payload(folder=self.project), cwd=self.project)

        self.assertEqual([device_id(1), device_id(2)], self.shutdowns())

    def test_removes_both_of_the_sessions_leases_and_keeps_the_other_owners__at_session_end(self):
        """both of `session-abc`'s leases are gone and `session-def`'s stays (U2 check 6)"""
        self.session_end(self.end_payload(folder=self.project), cwd=self.project)

        self.assertEqual([self.theirs], self.stored_leases())


if __name__ == "__main__":
    unittest.main()
