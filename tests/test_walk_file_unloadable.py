"""A walk file that cannot be loaded costs pid evidence and nothing else (026's D11; U2 rows W1 to
W3): when the owner walk beside the hook script and the guard is absent, does not compile, or raises
while it is imported, each script goes on as when the walk finds no session process. The guard's
first-need lease and the hook script's `force` lease are taken without `--owner-pid`, so they carry
`acquire`'s time limit, and the guard's reason and the hook script's printed object are the ones the
scripts give when no session process is found.

Each test copies the hook script and the guard into a scratch folder, with the row's walk file or
none beside them, and runs the copy as `/usr/bin/python3 <copy> [session-start]` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake `ps`
first on PATH, a recording `robolease` and `bin/` behind them, against a scratch spec with one free
slot, `Example Sim 1`. The expected reason or object is read first from the checkout's own script
while the fake `ps` reports no ancestor, so its walk finds no session process; the store is then
emptied, and the fake `ps` names the copy's parent, this test's own live process, `claude`: a walk
that loaded would find it and add `--owner-pid`."""
import json
import shutil
import subprocess
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, DEFAULT_TIME_LIMIT, GUARD_SCRIPT, HOOK_SCRIPT, OWNER, PYTHON, STARTED, TIMEOUT, WALK_SCRIPT,
    HookTestCase, row, sim,
)

FIRST_NEED_COMMAND = "xcrun simctl boot booted"
OWNER_PID_FLAG = "--owner-pid"
# A walk file that does not compile (W2), and one that raises while it is imported (W3).
NOT_COMPILING_WALK = "def session_pid(:\n    return None\n"
RAISING_WALK = 'raise RuntimeError("the walk file failed while it was imported")\n\n\ndef session_pid():\n    return 1\n'


class OneFreeSlot(HookTestCase):
    """Slot 1, `Example Sim 1`, listed and free; every pid has a readable start time."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.ps.set_default_start(STARTED)

    def given_scripts_copy(self, walk_text):
        """A scratch folder holding copies of the hook script and the guard and, beside them, a walk
        file holding `walk_text`, or no walk file when it is None. Returns the folder."""
        folder = self.scratch / "scripts-copy"
        folder.mkdir()
        for script in (HOOK_SCRIPT, GUARD_SCRIPT):
            shutil.copy2(str(script), str(folder / script.name))
        if walk_text is not None:
            (folder / WALK_SCRIPT.name).write_text(walk_text, encoding="utf-8")
        return folder

    def given_the_session_process_is_this_test(self):
        """The copy's parent, this test's process, is `claude`: a loaded walk would find it."""
        self.given_ancestors("claude")

    def run_copy(self, script, argv, payload, env):
        """`/usr/bin/python3 <script> <argv>` with `payload` as JSON on standard input, in the work folder."""
        return subprocess.run(
            [PYTHON, str(script)] + argv,
            cwd=str(self.work),
            env=env,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def the_one_acquire_since(self, before):
        calls = self.acquire_calls()[before:]
        self.assertEqual(1, len(calls), calls)
        return calls[0]


# MARK: - W1 to W3 · the guard, at a first need

class GuardFirstNeed(OneFreeSlot):
    """`xcrun simctl boot booted` from `session-abc`, which holds nothing: a simulator rule refuses
    it, and the guard leases slot 1 first."""

    def reason_without_a_session_process(self):
        """The checkout's guard's reason for the first-need command while its walk finds no session
        process; the store is emptied afterwards, so slot 1 is free again."""
        reason = self.denial_reason(self.guard_command(FIRST_NEED_COMMAND))
        self.given_store()
        return reason

    def guard_copy(self, walk_text):
        folder = self.given_scripts_copy(walk_text)
        return self.run_copy(folder / GUARD_SCRIPT.name, [], self.bash_payload(FIRST_NEED_COMMAND), self.hook_env())

    def assertLeasedAsWithoutASessionProcess(self, walk_text):
        """W1's Then: exit 0, one `acquire` with no `--owner-pid`, the lease's time-limit evidence,
        and the reason the guard gives when no session process is found."""
        expected = self.reason_without_a_session_process()
        self.given_the_session_process_is_this_test()
        before = len(self.acquire_calls())

        result = self.guard_copy(walk_text)

        reason = self.denial_reason(result)
        self.assertNotIn(OWNER_PID_FLAG, self.the_one_acquire_since(before))
        self.assertEqual(DEFAULT_TIME_LIMIT, self.lease_held_by(OWNER)["evidence"])
        self.assertEqual(expected, reason)

    def test_leases_without_owner_pid_and_refuses_as_without_a_session_process__when_no_walk_file_is_beside_the_guard(self):
        """W1: exit 0, an `acquire` with no `--owner-pid`, a time-limit lease, and the first-need reason given when no session process is found — a missing walk file must not stop the guard (026's D11 "absent")"""
        self.assertLeasedAsWithoutASessionProcess(None)

    def test_leases_without_owner_pid_and_refuses_as_without_a_session_process__when_the_walk_file_does_not_compile(self):
        """W2: as W1 — a walk file that does not compile must not stop the guard, or every simulator command goes unjudged (026's D11 "not compiling")"""
        self.assertLeasedAsWithoutASessionProcess(NOT_COMPILING_WALK)

    def test_leases_without_owner_pid_and_refuses_as_without_a_session_process__when_the_walk_file_raises_on_import(self):
        """W3: as W1 — a walk file that raises while imported must not stop the guard (026's D11 "raising", "any failure of the import")"""
        self.assertLeasedAsWithoutASessionProcess(RAISING_WALK)


# MARK: - W1 to W3 · the hook script, at a `force` start

class ForcedHookStart(OneFreeSlot):
    """A `startup` session start for `session-abc` with `ROBOLEASE_AUTO=force`: the hook script
    leases slot 1."""

    def force_env(self):
        return self.hook_env(**{AUTO_VARIABLE: "force"})

    def object_without_a_session_process(self):
        """The object the checkout's hook script prints for the `force` start while its walk finds
        no session process; the store is emptied afterwards, so slot 1 is free again."""
        result = self.session_start(self.payload(), env=self.force_env())
        self.assertEqual(0, result.returncode, result.stderr)
        document = self.printed_object(result)
        self.given_store()
        return document

    def hook_copy(self, walk_text):
        folder = self.given_scripts_copy(walk_text)
        return self.run_copy(folder / HOOK_SCRIPT.name, ["session-start"], self.payload(), self.force_env())

    def assertLeasedAsWithoutASessionProcess(self, walk_text):
        """W1's Then: exit 0, one `acquire` with no `--owner-pid`, the lease's time-limit evidence,
        and the object the hook script prints when no session process is found."""
        expected = self.object_without_a_session_process()
        self.given_the_session_process_is_this_test()
        before = len(self.acquire_calls())

        result = self.hook_copy(walk_text)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotIn(OWNER_PID_FLAG, self.the_one_acquire_since(before))
        self.assertEqual(DEFAULT_TIME_LIMIT, self.lease_held_by(OWNER)["evidence"])
        self.assertEqual(expected, self.printed_object(result))

    def test_leases_without_owner_pid_and_prints_as_without_a_session_process__when_no_walk_file_is_beside_the_hook_script(self):
        """W1: exit 0, an `acquire` with no `--owner-pid`, a time-limit lease, and the granted object printed when no session process is found — a missing walk file must not cost the session its device (026's D11 "absent")"""
        self.assertLeasedAsWithoutASessionProcess(None)

    def test_leases_without_owner_pid_and_prints_as_without_a_session_process__when_the_walk_file_does_not_compile(self):
        """W2: as W1 — a walk file that does not compile must not stop the hook script, or the session starts with no device and no owner (026's D11 "not compiling")"""
        self.assertLeasedAsWithoutASessionProcess(NOT_COMPILING_WALK)

    def test_leases_without_owner_pid_and_prints_as_without_a_session_process__when_the_walk_file_raises_on_import(self):
        """W3: as W1 — a walk file that raises while imported must not stop the hook script (026's D11 "raising", "any failure of the import")"""
        self.assertLeasedAsWithoutASessionProcess(RAISING_WALK)


if __name__ == "__main__":
    unittest.main()
