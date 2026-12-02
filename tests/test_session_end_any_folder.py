"""Session end keeps a lease with pid evidence on a switch in any folder (E1, E2;
D15; correction K6): with `reason` `clear` or `resume` and `ROBOLEASE_AUTO` anything but `off`,
the one `robolease` call is `release --owner <session_id> --keep-pid-evidence`, whether or not the
folder is an iOS project; any other end, or `off`, calls `release --owner <session_id>`.

Every hook script runs as `/usr/bin/python3 <script> session-end` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. `Empty` holds no marker. The
store is empty, so each release the recorder passes on finds nothing to give back."""
import unittest

from tests.lease_harness import ABSENT, AUTO_VARIABLE, OWNER, HookTestCase, row, sim

LONG_WAIT = 30
KEEPING = ["release", "--owner", OWNER, "--keep-pid-evidence"]
PLAIN = ["release", "--owner", OWNER]


class EndsInAnEmptyFolder(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.empty = self.given_folder("Empty")

    def calls_for(self, reason, auto):
        """The `robolease` calls one session end in `Empty` with `reason` and `ROBOLEASE_AUTO` `auto`
        (None: unset) made."""
        before = len(self.robolease_calls())
        result = self.session_end(self.end_payload(folder=self.empty, reason=reason),
                                  env=self.hook_env(**{AUTO_VARIABLE: auto}), cwd=self.empty)
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        return self.robolease_calls()[before:]


# MARK: - E1 · a switch end on demand keeps, in any folder

class SwitchEndKeeps(EndsInAnEmptyFolder):

    def test_runs_release_with_keep_pid_evidence__for_clear_or_resume_on_demand_in_an_empty_folder(self):
        """`clear` and `resume` in `Empty`, `ROBOLEASE_AUTO` unset, `on` or `Yes`: the one call is `release --owner session-abc --keep-pid-evidence` (E1; D15 "in any folder"; K6)"""
        for auto in (None, "on", "Yes"):
            for reason in ("clear", "resume"):
                with self.subTest(auto=auto, reason=reason):
                    self.assertEqual([KEEPING], self.calls_for(reason, auto))

    def test_runs_release_with_keep_pid_evidence__for_clear_with_auto_force_or_FORCE_in_an_empty_folder(self):
        """`force` and `FORCE` are not `off`, so `clear` keeps there too (E1 "`ROBOLEASE_AUTO` not `off`")"""
        for auto in ("force", "FORCE"):
            with self.subTest(auto=auto):
                self.assertEqual([KEEPING], self.calls_for("clear", auto))


# MARK: - E2 · every other end, and `off`, gives everything back

class OtherEndsGiveBack(EndsInAnEmptyFolder):

    def test_runs_plain_release__for_clear_or_resume_with_auto_off_or_OFF(self):
        """`clear` and `resume` with `off` or `OFF`: plain `release --owner session-abc` (E2; D15 "unless `ROBOLEASE_AUTO` is `off`")"""
        for auto in ("off", "OFF"):
            for reason in ("clear", "resume"):
                with self.subTest(auto=auto, reason=reason):
                    self.assertEqual([PLAIN], self.calls_for(reason, auto))

    def test_runs_plain_release__for_any_other_reason_on_demand_in_an_empty_folder(self):
        """`other`, `logout`, `prompt_input_exit`, no `reason` and `5`, `ROBOLEASE_AUTO` unset: plain `release --owner session-abc` (E2 "any other session end")"""
        for reason in ("other", "logout", "prompt_input_exit", ABSENT, 5):
            with self.subTest(reason=reason):
                self.assertEqual([PLAIN], self.calls_for(reason, None))


if __name__ == "__main__":
    unittest.main()
