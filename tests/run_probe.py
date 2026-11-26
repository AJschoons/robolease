#!/usr/bin/python3
"""The command the `run` suites hand to `robolease run`: it reports what it was started with,
records every signal it receives, and ends when the test says.

    /usr/bin/python3 tests/run_probe.py <report-dir> [--read-stdin] [--say TEXT] [--wait]
                                        [--die-on-signal] [--exit N]

On start it writes `report.json` in `<report-dir>`: its pid, its parent's pid, its working folder,
its arguments, its whole environment, and, with `--read-stdin`, standard input read to its end.
`--say TEXT` prints `TEXT` on standard output and on standard error. Each `SIGINT`, `SIGTERM` or
`SIGHUP` it receives is appended to `signals`, one number per line, and otherwise ignored.
`--wait` waits until `<report-dir>/go` exists. Then, with `--die-on-signal` and a signal received,
it dies of the first such signal; else it exits `N` (default 0).
Not a suite: `tests/run.sh` runs `tests/test_*.py` only.
"""
import json
import os
import signal
import sys
import time

REPORT = "report.json"
SIGNALS = "signals"
GO = "go"
POLL_SECONDS = 0.02
RECORDED = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def main(argv):
    report_dir = argv[0]
    options = argv[1:]
    received = []

    def record(number, _frame):
        received.append(number)
        with open(os.path.join(report_dir, SIGNALS), "a", encoding="utf-8") as f:
            f.write("%d\n" % number)

    for number in RECORDED:
        signal.signal(number, record)

    stdin_text = sys.stdin.read() if "--read-stdin" in options else None
    report = {
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "cwd": os.getcwd(),
        "argv": argv,
        "env": dict(os.environ),
        "stdin": stdin_text,
    }
    partial = os.path.join(report_dir, REPORT + ".partial")
    with open(partial, "w", encoding="utf-8") as f:
        json.dump(report, f)
    os.replace(partial, os.path.join(report_dir, REPORT))

    if "--say" in options:
        text = options[options.index("--say") + 1]
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        sys.stderr.write(text + "\n")
        sys.stderr.flush()

    if "--wait" in options:
        while not os.path.exists(os.path.join(report_dir, GO)):
            time.sleep(POLL_SECONDS)

    if "--die-on-signal" in options and received:
        signal.signal(received[0], signal.SIG_DFL)
        os.kill(os.getpid(), received[0])
        while True:
            time.sleep(POLL_SECONDS)

    code = int(options[options.index("--exit") + 1]) if "--exit" in options else 0
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
