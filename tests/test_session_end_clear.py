"""Session end on `/clear` and `/resume` (D4; rows 15 to 18; E1, E2): with `reason`
`clear` or `resume`, and `ROBOLEASE_AUTO` not `off`, the one `robolease` call is
`release --owner <session_id> --keep-pid-evidence` in any folder; every other session end calls
`release --owner <session_id>`.

Every hook script runs as `/usr/bin/python3 <script> session-end` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. The store is empty, so each
release the recorder passes on finds nothing to give back."""
import unittest

from tests.lease_harness import ABSENT, AUTO_VARIABLE, OWNER, HookTestCase, row, sim

LONG_WAIT = 30
KEEPING = ["release", "--owner", OWNER, "--keep-pid-evidence"]
PLAIN = ["release", "--owner", OWNER]


class SessionEnds(HookTestCase):
    """One listed slot; `ExampleApp`, an iOS project folder, and `Notes`, a folder with no marker."""

    def setUp(self):
        super().setUp()
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("ExampleApp")
        self.notes = self.given_folder("Notes")

    def calls_for(self, folder, reason, **variables):
        """The `robolease` calls one session end in `folder` with `reason` made."""
        before = len(self.robolease_calls())
        result = self.session_end(self.end_payload(folder=folder, reason=reason), env=self.hook_env(**variables),
                                  cwd=folder)
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        return self.robolease_calls()[before:]


# MARK: - D4 · clear and resume keep the pid-evidence leases where session start leases (rows 15, 17)

class KeepsOnClearOrResume(SessionEnds):

    def test_runs_release_with_keep_pid_evidence__for_clear_or_resume_in_a_project(self):
        """`clear` and `resume` in an iOS project: the one call is `release --owner session-abc --keep-pid-evidence` — a plain release shuts down the device the session that follows would inherit (D4; row 15)"""
        for reason in ("clear", "resume"):
            with self.subTest(reason=reason):
                self.assertEqual([KEEPING], self.calls_for(self.project, reason))

    def test_runs_release_with_keep_pid_evidence__for_clear_with_auto_force_in_a_folder_with_no_marker(self):
        """`ROBOLEASE_AUTO=force` makes session start lease anywhere, so `clear` keeps there too (D4 "when session start would lease"; row 17)"""
        self.assertEqual([KEEPING], self.calls_for(self.notes, "clear", **{AUTO_VARIABLE: "force"}))


# MARK: - D4 · the folder is the payload's, as session start reads it

class ReadsThePayloadsFolder(SessionEnds):

    def test_runs_release_with_keep_pid_evidence__for_clear_with_no_cwd_in_a_project_working_folder(self):
        """no `cwd` in the payload: the hook's own working folder, the project, decides — session start reads the folder the same way (D4 "on the payload's folder as session start reads it")"""
        document = self.end_payload(reason="clear")

        self.session_end(document, cwd=self.project)

        self.assertEqual([KEEPING], self.robolease_calls())

    def test_runs_release_with_keep_pid_evidence__for_clear_whose_cwd_has_no_marker_from_a_project_working_folder(self):
        """`cwd` `Notes` with the hook running in the project: the folder does not decide, so the lease is kept (E1 "any folder")"""
        self.session_end(self.end_payload(folder=self.notes, reason="clear"), cwd=self.project)

        self.assertEqual([KEEPING], self.robolease_calls())


# MARK: - D4 · every other session end gives everything back (rows 16, 18)

class GivesBackOtherwise(SessionEnds):

    def test_runs_plain_release__for_clear_or_resume_when_auto_is_off(self):
        """the project or a folder with no marker, with `ROBOLEASE_AUTO=off`: the call is plain `release --owner session-abc` (D4; row 16; E2; with the variable unset a markerless folder keeps, E1)"""
        for folder, variables in ((self.notes, {AUTO_VARIABLE: "off"}), (self.project, {AUTO_VARIABLE: "off"})):
            for reason in ("clear", "resume"):
                with self.subTest(folder=folder.name, variables=variables, reason=reason):
                    self.assertEqual([PLAIN], self.calls_for(folder, reason, **variables))

    def test_runs_plain_release__for_any_other_reason_none_or_one_that_is_not_text(self):
        """`other`, `prompt_input_exit`, `logout`, no `reason` and `5` each end the session for good: plain `release --owner session-abc` (D4; row 18)"""
        for reason in ("other", "prompt_input_exit", "logout", ABSENT, 5):
            with self.subTest(reason=reason):
                self.assertEqual([PLAIN], self.calls_for(self.project, reason))


if __name__ == "__main__":
    unittest.main()
