"""`robolease-admin`: the command for owner-only verbs."""
import sys

from robolease._entry import run

PROG = "robolease-admin"
SUMMARY = "Manage the device pool RoboLease leases from. No verbs yet."


def main(argv=None):
    return run(PROG, SUMMARY, argv)


if __name__ == "__main__":
    sys.exit(main())
