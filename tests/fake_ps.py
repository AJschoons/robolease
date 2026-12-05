#!/usr/bin/python3
"""A fake `ps` for the lease suites, and the controller a test drives it with.

Run as `ps -o lstart= -p <pid>`, it prints the start time the test set for that pid and exits 0,
either as fixed text or, like the real `ps`, rendered in the local time its `TZ` gives; or it
prints nothing and exits 1, as the real `ps` does for a pid it cannot report. A test may switch
on a default start time, printed for any pid it set nothing for; off, such a pid cannot be
reported.

Run as `ps -o ppid= -o comm= -p <pid>`, the owner walk's call, it prints the parent pid the test
set for that pid, whitespace, then its command, which may be a full path and may hold spaces, and
exits 0; for a pid the test set nothing for, or told to fail, it prints nothing and exits 1. A
test may block that call for one pid until it lets it go, as `tests/fake_xcrun.py` blocks an
operation.

With `wait_for_launches` on, a call for a live pid the test set nothing for, numbered after the
caller's and before this call's own, waits up to `LAUNCH_WAIT_SECONDS` for a start time to be set,
or for `<pid>.unreadable` beside it: a fake emulator's wrapper writes its own start time only once
it runs, and the tool asks for it as soon as the launch returns. Older pids, the caller's own and
an owner's, are answered at once.

It appends every call to `calls.jsonl` in the directory `FAKE_PS_DIR` names. The suites' sandbox
may refuse the real `ps`, so `FakePs.bin_dir` goes first on `PATH`.
"""
import json
import os
import sys
import time
from pathlib import Path

CONTROL_VARIABLE = "FAKE_PS_DIR"
CALLS = "calls.jsonl"
STARTS = "starts"
STARTED_AT = "started-at"
DEFAULT_START = "default-start"
LSTART_FORM = "%a %b %e %H:%M:%S %Y"
PROCESSES = "processes"
FAILING = "failing"
BLOCKS = "blocks"
BLOCK_POLL_SECONDS = 0.02
WAIT_FOR_LAUNCHES = "wait-for-launches"
LAUNCH_WAIT_SECONDS = 5
UNREADABLE_SUFFIX = ".unreadable"
ANCESTRY_OPTIONS = ["-o", "ppid=", "-o", "comm=", "-p"]


def pid_asked(argv):
    """The pid of `-o lstart= -p <pid>`, or None for any other call."""
    if len(argv) == 4 and argv[:3] == ["-o", "lstart=", "-p"] and argv[3].isdigit():
        return argv[3]
    return None


def ancestry_pid_asked(argv):
    """The pid of `-o ppid= -o comm= -p <pid>`, or None for any other call."""
    if len(argv) == 6 and argv[:5] == ANCESTRY_OPTIONS and argv[5].isdigit():
        return argv[5]
    return None


def answer_ancestry(control, pid):
    """The owner walk's call for `pid`: waits while it is blocked, then prints its parent and
    command, or nothing with exit 1 when it is failing or was never set."""
    block = control / BLOCKS / ("%s.block" % pid)
    if block.exists():
        (control / BLOCKS / ("%s.waiting" % pid)).write_text("", encoding="utf-8")
        while block.exists():
            time.sleep(BLOCK_POLL_SECONDS)
    if (control / FAILING / pid).exists():
        return 1
    entry = control / PROCESSES / pid
    if not entry.exists():
        return 1
    process = json.loads(entry.read_text(encoding="utf-8"))
    sys.stdout.write("%5d %s\n" % (process["parent"], process["command"]))
    return 0


def answer(control, argv):
    """Records the call, then answers it; returns the exit code."""
    with open(str(control / CALLS), "a", encoding="utf-8") as calls:
        calls.write(json.dumps({"argv": argv, "at": time.time()}) + "\n")
    ancestor = ancestry_pid_asked(argv)
    if ancestor is not None:
        return answer_ancestry(control, ancestor)
    pid = pid_asked(argv)
    if pid is None:
        sys.stderr.write("fake ps: unsupported call %r\n" % (argv,))
        return 1
    start = control / STARTS / pid
    started_at = control / STARTED_AT / pid
    if (control / WAIT_FOR_LAUNCHES).exists():
        wait_for_launch(control, pid, start, started_at)
    if start.exists():
        sys.stdout.write(start.read_text(encoding="utf-8") + "\n")
        return 0
    if started_at.exists():
        seconds = int(started_at.read_text(encoding="utf-8"))
        sys.stdout.write(time.strftime(LSTART_FORM, time.localtime(seconds)) + "\n")
        return 0
    default = control / DEFAULT_START
    if default.exists():
        sys.stdout.write(default.read_text(encoding="utf-8") + "\n")
        return 0
    return 1


def wait_for_launch(control, pid, start, started_at):
    """Waits while `pid`, live and started since the caller, has no start time of its own and no
    `<pid>.unreadable`; a default does not end the wait."""
    if not (pid.isdigit() and os.getppid() < int(pid) < os.getpid()):
        return
    deadline = time.time() + LAUNCH_WAIT_SECONDS
    marker = control / STARTS / (pid + UNREADABLE_SUFFIX)
    while time.time() < deadline and not (start.exists() or started_at.exists() or marker.exists()):
        try:
            os.kill(int(pid), 0)
        except PermissionError:
            pass
        except OSError:
            return
        time.sleep(BLOCK_POLL_SECONDS)


class FakePs:
    """The test's side: which pids have a readable start time, each pid's parent and command for
    the owner walk, and what was asked."""

    def __init__(self, scratch):
        self.control = Path(scratch) / "fake-ps"
        self.bin_dir = Path(scratch) / "fake-ps-bin"
        for directory in (STARTS, STARTED_AT, PROCESSES, FAILING, BLOCKS):
            (self.control / directory).mkdir(parents=True)
        self.bin_dir.mkdir(parents=True)
        wrapper = self.bin_dir / "ps"
        wrapper.write_text('#!/bin/sh\nexec /usr/bin/python3 "%s" "$@"\n' % Path(__file__).resolve(),
                           encoding="utf-8")
        wrapper.chmod(0o755)

    def env_for(self, env):
        """A copy of `env` that reaches this fake as `ps`."""
        changed = dict(env)
        changed["PATH"] = ":".join([str(self.bin_dir), env["PATH"]])
        changed[CONTROL_VARIABLE] = str(self.control)
        return changed

    def set_start(self, pid, text):
        """`ps` prints `text` as the start time of `pid`."""
        (self.control / STARTS / str(pid)).write_text(text, encoding="utf-8")

    def set_started_at(self, pid, seconds):
        """`ps` prints `pid`'s start, `seconds` since the epoch, in the caller's local time."""
        (self.control / STARTED_AT / str(pid)).write_text(str(seconds), encoding="utf-8")

    def set_default_start(self, text):
        """`ps` prints `text` as the start time of every pid this test set nothing for, a
        wrapper's own pid included. Off until called."""
        (self.control / DEFAULT_START).write_text(text, encoding="utf-8")

    def wait_for_launches(self):
        """From now, a call for a live pid with no start time set waits for one to be set."""
        (self.control / WAIT_FOR_LAUNCHES).write_text("", encoding="utf-8")

    def set_unreadable(self, pid):
        """`ps` prints nothing for `pid` and exits 1: its start time cannot be read."""
        start = self.control / STARTS / str(pid)
        if start.exists():
            start.unlink()

    def set_process(self, pid, parent, command):
        """`ps -o ppid= -o comm= -p <pid>` prints `parent` and `command` and exits 0."""
        (self.control / PROCESSES / str(pid)).write_text(
            json.dumps({"parent": parent, "command": command}), encoding="utf-8")

    def set_failing(self, pid):
        """`ps -o ppid= -o comm= -p <pid>` prints nothing and exits 1, whatever was set for `pid`."""
        (self.control / FAILING / str(pid)).write_text("", encoding="utf-8")

    def block(self, pid):
        """The owner walk's call for `pid` waits from now until `release_block`."""
        (self.control / BLOCKS / ("%d.block" % pid)).write_text("", encoding="utf-8")

    def wait_until_blocked(self, pid, timeout):
        """True once the owner walk's call for `pid` is waiting on the block."""
        marker = self.control / BLOCKS / ("%d.waiting" % pid)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if marker.exists():
                return True
            time.sleep(BLOCK_POLL_SECONDS)
        return marker.exists()

    def release_block(self, pid):
        block = self.control / BLOCKS / ("%d.block" % pid)
        if block.exists():
            block.unlink()

    def calls(self):
        """Every call so far, oldest first, as {"argv": [...], "at": seconds}."""
        path = self.control / CALLS
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def ancestry_calls(self):
        """The pid of every owner-walk call so far, oldest first."""
        return [int(ancestry_pid_asked(call["argv"])) for call in self.calls()
                if ancestry_pid_asked(call["argv"]) is not None]


if __name__ == "__main__":
    sys.exit(answer(Path(os.environ[CONTROL_VARIABLE]), sys.argv[1:]))
