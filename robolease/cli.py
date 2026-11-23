"""`robolease`: the command for agent-safe verbs."""
import sys

from robolease._entry import run

PROG = "robolease"
SUMMARY = "Lease simulators and devices to agents. No verbs yet."


def main(argv=None):
    return run(PROG, SUMMARY, argv)


if __name__ == "__main__":
    sys.exit(main())
