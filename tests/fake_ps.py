#!/usr/bin/python3
"""A fake `ps` for the lease suites, and the controller a test drives it with.

Run as `ps -o lstart= -p <pid>`, it prints the start time the test set for that pid and exits 0,
either as fixed text or, like the real `ps`, rendered in the local time its `TZ` gives; or it
prints nothing and exits 1, as the real `ps` does for a pid it cannot report. It appends
every call to `calls.jsonl` in the directory `FAKE_PS_DIR` names. A test may switch on a default
start time, printed for any pid it set nothing for; off, such a pid cannot be reported. The
suites' sandbox may refuse the real `ps`, so `FakePs.bin_dir` goes first on `PATH`.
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


def pid_asked(argv):
    """The pid of `-o lstart= -p <pid>`, or None for any other call."""
    if len(argv) == 4 and argv[:3] == ["-o", "lstart=", "-p"] and argv[3].isdigit():
        return argv[3]
    return None


def answer(control, argv):
    """Records the call, then answers it; returns the exit code."""
    with open(str(control / CALLS), "a", encoding="utf-8") as calls:
        calls.write(json.dumps({"argv": argv, "at": time.time()}) + "\n")
    pid = pid_asked(argv)
    if pid is None:
        sys.stderr.write("fake ps: unsupported call %r\n" % (argv,))
        return 1
    start = control / STARTS / pid
    started_at = control / STARTED_AT / pid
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


class FakePs:
    """The test's side: which pids have a readable start time, and what was asked."""

    def __init__(self, scratch):
        self.control = Path(scratch) / "fake-ps"
        self.bin_dir = Path(scratch) / "fake-ps-bin"
        (self.control / STARTS).mkdir(parents=True)
        (self.control / STARTED_AT).mkdir(parents=True)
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

    def set_unreadable(self, pid):
        """`ps` prints nothing for `pid` and exits 1: its start time cannot be read."""
        start = self.control / STARTS / str(pid)
        if start.exists():
            start.unlink()

    def calls(self):
        """Every call so far, oldest first, as {"argv": [...], "at": seconds}."""
        path = self.control / CALLS
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    sys.exit(answer(Path(os.environ[CONTROL_VARIABLE]), sys.argv[1:]))
