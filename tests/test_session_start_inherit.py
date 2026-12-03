"""Session start after `/clear` or `/resume` (D5, D7; rows 19, 19a, 19b, 24): with `source` `clear`
or `resume` and a session process found by the owner walk, the one `acquire` call carries
`--inherit` beside `--owner-pid`; any other `source`, none, or no session process, and the line has no
`--inherit`. The granted context block says neither `/clear` nor `/resume` (026's D13).

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. Every pid has a readable start
time."""
import unittest

from tests.lease_harness import ForcedStart, ABSENT, OWNER, STARTED, HookTestCase, row, sim

ZSH = "zsh"
INHERIT = "--inherit"


class FreeSlotInAProject(ForcedStart, HookTestCase):
    """One free slot and `ExampleApp`, an iOS project folder."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("ExampleApp")
        self.ps.set_default_start(STARTED)

    def acquire_line_for(self, source):
        """The one `acquire` argument list a session start with `source` ran."""
        before = len(self.acquire_calls())
        result = self.session_start(self.payload(self.project, source=source))
        self.assertEqual(0, result.returncode, result.stderr)
        calls = self.acquire_calls()[before:]
        self.assertEqual(1, len(calls), calls)
        return calls[0]

    @staticmethod
    def owner_pid_in(argv):
        """The value after `--owner-pid`, or None when the line has none."""
        return argv[argv.index("--owner-pid") + 1] if "--owner-pid" in argv else None


# MARK: - D5 · clear and resume ask to inherit when the session process is found (rows 19, 19a)

class SessionFound(FreeSlotInAProject):

    def setUp(self):
        super().setUp()
        self.claude_pid = self.given_ancestors(ZSH, "claude")[1]

    def test_passes_inherit_and_the_claude_pid__for_source_clear_or_resume(self):
        """`clear` and `resume`: the `acquire` line carries `--inherit` and `--owner-pid` with `claude`'s pid — without it the session that follows gets another device (D5; row 19)"""
        for source in ("clear", "resume"):
            with self.subTest(source=source):
                argv = self.acquire_line_for(source)

                self.assertIn(INHERIT, argv)
                self.assertEqual(str(self.claude_pid), self.owner_pid_in(argv))

    def test_passes_no_inherit__for_source_startup_compact_fork_or_none(self):
        """`startup`, `compact`, `fork` and no `source`: no `--inherit` — a forked session would take the device from the one it forked (D5; row 19a)"""
        for source in ("startup", "compact", "fork", ABSENT):
            with self.subTest(source=source):
                self.assertNotIn(INHERIT, self.acquire_line_for(source))


# MARK: - D5 · with no session process there is no pid to inherit by (row 19b)

class NoSessionFound(FreeSlotInAProject):

    def test_passes_neither_inherit_nor_owner_pid__for_source_clear_or_resume(self):
        """no ancestor on the session list: neither `--inherit` nor `--owner-pid` — `--inherit` alone is a usage error, and the session would get no device (D5; D2; row 19b)"""
        for source in ("clear", "resume"):
            with self.subTest(source=source):
                argv = self.acquire_line_for(source)

                self.assertEqual((False, None), (INHERIT in argv, self.owner_pid_in(argv)))


# MARK: - D7 as 026's D13 changes it · the context block promises nothing of /clear and /resume (row 24)

class GrantedContext(FreeSlotInAProject):

    def test_names_neither_clear_nor_resume__in_the_granted_context(self):
        """the block holds neither `/clear` nor `/resume` — outside the terminal CLI `/clear` keeps no device, so the promise would be false (026's D13 "No block says `/clear` or `/resume` keeps the device"; row 24)"""
        context = self.context_of(self.session_start(self.payload(self.project)))

        self.assertEqual([], [text for text in ("/clear", "/resume") if text in context], context)


if __name__ == "__main__":
    unittest.main()
