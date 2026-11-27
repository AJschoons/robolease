"""Session start on a payload the hook script cannot use (D2, D6; rows HS1, HS2, HS17, HS19): no
output, no `acquire`, exit 0, no traceback. A `cwd` that is not a usable string is the hook
script's own working folder.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. `ROBOLEASE_AUTO=force` in an
iOS project folder, so a usable payload would lease."""
import unittest

from tests.lease_harness import AUTO_VARIABLE, OWNER, HookTestCase, row, sim


class ForcedInAProject(HookTestCase):
    """One free slot; the hook script runs in an iOS project folder with leasing forced."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("ExampleApp")
        self.forced = self.hook_env(**{AUTO_VARIABLE: "force"})

    def assertDidNothing(self, result):
        """Exit 0, nothing on standard output, no traceback, and no `acquire` run."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual([], self.acquire_calls())


# MARK: - R3 · a payload that is not JSON (D2; HS1)

class NotJson(ForcedInAProject):

    def test_prints_nothing_runs_no_acquire_and_exits_0__for_empty_input_or_text_that_is_not_json(self):
        """empty input and `not json` give nothing and exit 0 — a non-zero exit or a traceback is shown to the person on every start (D2; HS1; U1 check 2)"""
        for text in ("", "not json"):
            with self.subTest(text=text):
                result = self.session_start(text, env=self.forced, cwd=self.project)

                self.assertDidNothing(result)


# MARK: - R3 · a payload that is JSON but not an object (D2; HS19 as its verdict amends it)

class JsonButNotAnObject(ForcedInAProject):

    def test_prints_nothing_runs_no_acquire_and_exits_0__for_an_array_null_or_a_string(self):
        """`[]`, `null` and `"x"` give nothing and exit 0 — a traceback is shown to the person (D2 "HS19 ... change to exit 0"; U1 check 2)"""
        for text in ("[]", "null", '"x"'):
            with self.subTest(text=text):
                result = self.session_start(text, env=self.forced, cwd=self.project)

                self.assertDidNothing(result)


# MARK: - R3 · an object with no usable session id (D2, D6 "A usable `session_id` is a JSON string that is not empty"; HS2)

class NoUsableSessionId(ForcedInAProject):

    def test_prints_nothing_runs_no_acquire_and_exits_0__for_a_missing_empty_or_numeric_session_id(self):
        """no `session_id`, `""` and `5` give nothing and exit 0 — a lease with no owner the session could give back (D2; D6; HS2; U1 check 2)"""
        for document in ({"cwd": "/Users/you/work/app"}, {"session_id": ""}, {"session_id": 5}):
            with self.subTest(document=document):
                result = self.session_start(document, env=self.forced, cwd=self.project)

                self.assertDidNothing(result)


# MARK: - R7 · a `cwd` that is not usable is the hook script's own folder (D6 "a usable `cwd` likewise, else the hook script's own working folder"; HS17)

class NoUsableFolder(ForcedInAProject):

    def test_leases_with_the_hook_scripts_own_folder__when_cwd_is_empty(self):
        """a `cwd` of `""` is replaced by the hook script's working folder — `acquire --cwd ""` would record no folder (D6)"""
        result = self.session_start({"session_id": OWNER, "cwd": ""}, env=self.forced, cwd=self.project)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(str(self.project), self.lease_held_by(OWNER)["cwd"])

    def test_leases_with_the_hook_scripts_own_folder__when_cwd_is_not_a_string(self):
        """a `cwd` of `5` is replaced by the hook script's working folder — the hook would crash or pass a number as a folder (D6)"""
        result = self.session_start({"session_id": OWNER, "cwd": 5}, env=self.forced, cwd=self.project)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(str(self.project), self.lease_held_by(OWNER)["cwd"])


if __name__ == "__main__":
    unittest.main()
