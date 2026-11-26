#!/usr/bin/python3
"""A launcher for the `run` suites: it writes its own pid, waits for the test, then becomes the
program it was given.

    /usr/bin/python3 tests/run_launcher.py <pid-file> <go-file> <program> [argument...]

`exec` keeps the pid, so the pid it writes is the wrapper's before the wrapper exists: a test can
write a store naming `run-<pid>` and set that pid's start time in the fake `ps` first, then create
`<go-file>`. Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
import os
import sys
import time

POLL_SECONDS = 0.02


def main(argv):
    pid_file, go_file, program = argv[0], argv[1], argv[2]
    partial = pid_file + ".partial"
    with open(partial, "w", encoding="utf-8") as f:
        f.write("%d\n" % os.getpid())
    os.replace(partial, pid_file)
    while not os.path.exists(go_file):
        time.sleep(POLL_SECONDS)
    os.execv(program, [program] + argv[3:])


if __name__ == "__main__":
    main(sys.argv[1:])
