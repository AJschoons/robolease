"""The owner walk at session start (D5; rows OW2, OW4 to OW6, OW8, OW9): from the hook
script's parent, at most 12 ancestors read with `ps`, each call limited, stopping at process 1.
The session's process is the nearest ancestor whose command name, folder path removed, is
`claude` or `node`, compared whole and case-sensitively. Found, the lease carries pid evidence for
it; not found, or `ps` failing, the lease has `acquire`'s 12-hour time limit.

Every hook script but one runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. The hook script's parent is
this test's process, so the fake `ps`'s tree is rooted at this test's pid. Every pid has a
readable start time, so a wrong match shows as pid evidence. The case of a parent that is process
1 loads the hook script in this process with `os.getppid` replaced."""
import os
import unittest
from unittest import mock

from tests.lease_harness import (
    ForcedStart, DEFAULT_TIME_LIMIT, OWNER, STARTED, HookTestCase, load_walk_script, options_of, pid_evidence, row, sim,
)

ZSH = "zsh"


class InAProject(ForcedStart, HookTestCase):
    """One free slot, an iOS project folder, and a start time for every pid."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("ExampleApp")
        self.ps.set_default_start(STARTED)

    def start_session(self):
        return self.session_start(self.payload(self.project))

    def evidence(self):
        return self.lease_held_by(OWNER)["evidence"]


# MARK: - R6 · the nearest listed name is the session (D5; OW2)

class SessionFound(InAProject):

    def test_records_pid_evidence_for_claude__when_the_ancestors_are_zsh_then_claude(self):
        """`zsh` then `claude`: the lease names `claude`'s pid and start — a lease with no pid outlives a killed session by 12 hours (D5; OW2; U1 check 5)"""
        pids = self.given_ancestors(ZSH, "claude")

        self.start_session()

        self.assertEqual(pid_evidence(pids[1], STARTED), self.evidence())

    def test_records_pid_evidence__when_the_command_is_a_full_path_to_claude(self):
        """`/opt/tools/bin/claude` matches — `ps` can print the command with its folder (D5 "with any folder path removed"; U1 check 5)"""
        pids = self.given_ancestors(ZSH, "/opt/tools/bin/claude")

        self.start_session()

        self.assertEqual(pid_evidence(pids[1], STARTED), self.evidence())

    def test_records_pid_evidence__when_the_path_to_claude_holds_a_space(self):
        """`/opt/Example Tools/bin/claude` matches — a command read only to its first space would be `/opt/Example` (D5; `ps`'s output "may contain spaces")"""
        pids = self.given_ancestors(ZSH, "/opt/Example Tools/bin/claude")

        self.start_session()

        self.assertEqual(pid_evidence(pids[1], STARTED), self.evidence())

    def test_records_pid_evidence_for_node__when_the_ancestors_are_zsh_then_node(self):
        """`node` is the list's other name (D5 "The list is `claude` and `node`")"""
        pids = self.given_ancestors(ZSH, "node")

        self.start_session()

        self.assertEqual(pid_evidence(pids[1], STARTED), self.evidence())

    def test_records_the_nearest_match__when_node_is_below_claude(self):
        """`zsh`, `node`, `claude`: the nearer `node` is the session — the farther match outlives the session's own process (D5 "the nearest ancestor")"""
        pids = self.given_ancestors(ZSH, "node", "claude")

        self.start_session()

        self.assertEqual(pid_evidence(pids[1], STARTED), self.evidence())

    def test_records_pid_evidence__when_the_match_is_12_levels_up(self):
        """a match 12 levels up is found — the walk reads 12 ancestors starting at the parent (D5 "at most 12 ancestors"; OW6; U1 check 5)"""
        pids = self.given_ancestors(*([ZSH] * 11 + ["claude"]))

        self.start_session()

        self.assertEqual(pid_evidence(pids[11], STARTED), self.evidence())


# MARK: - R6 · names compared whole and case-sensitively (D5; OW3's cause C fixed)

class NameIsNotOnTheList(InAProject):

    def assertTimeLimited(self):
        self.assertEqual(DEFAULT_TIME_LIMIT, self.evidence())

    def test_records_a_time_limit__when_the_ancestor_is_bundle(self):
        """`bundle` is not the session — a substring match would take it for one (D5 "compared whole"; OW3 cause C; U1 check 5)"""
        self.given_ancestors(ZSH, "bundle")

        self.start_session()

        self.assertTimeLimited()

    def test_records_a_time_limit__when_the_ancestor_is_nodemon(self):
        """`nodemon` only starts with `node` — a long-lived watcher would hold the lease with no limit (D5 "compared whole"; U1 check 5)"""
        self.given_ancestors(ZSH, "nodemon")

        self.start_session()

        self.assertTimeLimited()

    def test_records_a_time_limit__when_the_ancestor_is_Claude(self):
        """`Claude` is not `claude` — the compare is case-sensitive (D5 "case-sensitively"; U1 check 5)"""
        self.given_ancestors(ZSH, "Claude")

        self.start_session()

        self.assertTimeLimited()

    def test_records_a_time_limit__when_the_ancestor_is_claude_helper(self):
        """`claude-helper` only contains `claude` — a helper's pid would end the lease while the session lives (D5 "compared whole"; U1 check 5)"""
        self.given_ancestors(ZSH, "claude-helper")

        self.start_session()

        self.assertTimeLimited()


# MARK: - R6 · no session found: the 12-hour limit (D5 "Not found ... the lease lives by `acquire`'s 12-hour limit"; OW4)

class NoSessionFound(InAProject):

    def test_records_a_43200_second_time_limit__when_the_ancestors_are_zsh_login_terminal(self):
        """`zsh`, `login`, `Terminal`: time-limit evidence of 43200 seconds — no pid to watch, so the limit is the only way back (D5; OW4; U1 check 5)"""
        self.given_ancestors(ZSH, "login", "Terminal")

        self.start_session()

        self.assertEqual({"type": "ttl", "seconds": 43200}, self.evidence())

    def test_passes_no_owner_pid_to_acquire__when_no_ancestor_matches(self):
        """not found, `acquire` gets no `--owner-pid` (D5 "Not found ...: no `--owner-pid`")"""
        self.given_ancestors(ZSH, "login", "Terminal")

        self.start_session()

        calls = self.acquire_calls()
        self.assertEqual(1, len(calls), calls)
        self.assertNotIn("--owner-pid", options_of(calls[0]))


# MARK: - R6 · at most 12 ancestors, and never process 1 (D5 "at most 12 ancestors ... stops at process 1"; OW6, OW8)

class WalkLimit(InAProject):

    def test_records_a_time_limit_after_12_ps_calls__when_the_match_is_13_levels_up(self):
        """a match 13 levels up is not found, and the walk reads 12 ancestors — an unbounded walk costs a `ps` per level on every start (D5; OW6; U1 check 5)"""
        self.given_ancestors(*([ZSH] * 12 + ["claude"]))

        self.start_session()

        self.assertEqual((DEFAULT_TIME_LIMIT, 12), (self.evidence(), len(self.ps.ancestry_calls())))

    def test_asks_ps_about_no_process_1__when_the_last_ancestor_is_a_child_of_process_1(self):
        """the walk stops at process 1 without reading it (D5 "stops at process 1"; OW8 "`ps` is not run")"""
        pids = self.given_ancestors(ZSH, "login")

        self.start_session()

        self.assertEqual(pids, self.ps.ancestry_calls())


# MARK: - R6 · a `ps` that fails or overruns ends the walk (D5 "or `ps` fails"; OW5, OW9)

class PsFailsOrHangs(InAProject):

    def test_records_a_time_limit_and_returns_the_context__when_ps_fails_for_the_claude_ancestor(self):
        """a `ps` that exits 1 ends the walk with no session found; the start still leases (D5; OW5; U1 check 5)"""
        pids = self.given_ancestors(ZSH, "claude")
        self.ps.set_failing(pids[1])

        result = self.start_session()

        self.assertEqual(0, result.returncode, result.stderr)
        self.context_of(result)
        self.assertEqual(DEFAULT_TIME_LIMIT, self.evidence())

    def test_records_a_time_limit_and_exits_0__when_ps_blocks_past_the_limit_for_the_claude_ancestor(self):
        """a `ps` blocked past the per-call limit ends the walk; the start still leases — a hung `ps` would hang every session start (D5 "each call limited to 5 seconds"; OW9; U1 check 5)"""
        pids = self.given_ancestors(ZSH, "claude")
        self.ps.block(pids[1])
        self.addCleanup(self.ps.release_block, pids[1])
        self.given_ps_limit(0.5)

        result = self.start_session()

        self.assertTrue(self.ps.wait_until_blocked(pids[1], 1), "the walk never asked about %d" % pids[1])
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(DEFAULT_TIME_LIMIT, self.evidence())


# MARK: - R6 · a parent that is process 1 (D5; OW8), in this process

class ParentIsProcessOne(HookTestCase):

    def test_finds_no_session_and_runs_no_ps__when_the_hook_scripts_parent_is_process_1(self):
        """with process 1 as the parent, `ps` is not run and no session is found (D5 "stops at process 1"; OW8; U1 check 5)"""
        self.given_ancestors("claude")
        walk = load_walk_script()
        path_with_fake_ps = self.ps.env_for({"PATH": "/bin:/usr/sbin:/sbin"})

        with mock.patch.dict(os.environ, path_with_fake_ps), mock.patch.object(walk.os, "getppid", return_value=1):
            found = walk.session_pid()

        self.assertEqual((None, []), (found, self.ps.ancestry_calls()))


if __name__ == "__main__":
    unittest.main()
