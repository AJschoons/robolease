"""A signalled waiter (D14): `SIGINT`, `SIGTERM` or `SIGHUP` sent to a waiting `acquire` or `run`
ends it with 128 + N, its ticket removed, nothing leased, and a run's command never started.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. Signals go to the waiter's pid only. Waiters try every
0.1 s (the wait-poll seam)."""
import signal
import subprocess
import unittest

from robolease import exits
from tests.lease_harness import (OWNER, PYTHON, QUICK_POLL, ROOT, TIMEOUT, LeaseTestCase, lease, row,
                                 run_owner, sim)


class WaitingOnAFullPool(LeaseTestCase):
    """Slot 1 on iOS 27.2, listed and held by session-def."""

    def setUp(self):
        super().setUp()
        self.given_wait_poll(QUICK_POLL)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.held = lease(1, "Example Sim 1", 1)
        self.given_store(self.held)

    def start_waiting_acquire(self):
        waiter = self.start_acquire(OWNER, "--wait", "30")
        self.wait_until_queued(waiter, OWNER)
        return waiter

    def start_waiting_run(self):
        command, marker = self.given_never_started_command()
        process = self.start_robolease_run("--wait", "30", "--", *command)
        self.wait_until_queued(process, run_owner(process.pid))
        return process, marker


# MARK: - R8 · a signal to a waiter ends it with 128 + N, its ticket gone and nothing leased (D14)

class SignalledWaiter(WaitingOnAFullPool):

    def test_exits_143_leaving_no_ticket_and_no_lease__for_sigterm_to_a_waiting_acquire(self):
        """a waiter stopped by `SIGTERM` takes its place out of the queue — left behind, it would hold the pool for 30 s (D14 "Sent to ... a waiting `acquire` ... its ticket is removed ... exit 128 + N"; U2 "exit 143, no ticket, no lease")"""
        waiter = self.start_waiting_acquire()

        self.send(waiter, signal.SIGTERM)

        self.assertEqual(143, self.wait_for_exit(waiter))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))

    def test_exits_130_leaving_no_ticket_and_no_lease__for_sigint_to_a_waiting_acquire(self):
        """Ctrl-C ends a waiter as `SIGTERM` does (D14 "`SIGINT`, `SIGTERM` and `SIGHUP`"; 128 + 2)"""
        waiter = self.start_waiting_acquire()

        self.send(waiter, signal.SIGINT)

        self.assertEqual(130, self.wait_for_exit(waiter))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))

    def test_exits_143_starting_nothing_and_leaving_no_ticket_or_lease__for_sigterm_to_a_waiting_run(self):
        """a waiting run ends before its command ever starts (D14 "Sent to a `run` ... before a command has started: its ticket is removed ... the command never starts, exit 128 + N"; U2 "`run`'s command never started")"""
        process, marker = self.start_waiting_run()

        self.send(process, signal.SIGTERM)

        self.assertEqual(143, self.wait_for_exit(process))
        self.assertEqual((False, [self.held], []), (marker.exists(), self.stored_leases(), self.stored_waiters()))

    def test_exits_129_starting_nothing_and_leaving_no_ticket_or_lease__for_sighup_to_a_waiting_run(self):
        """a closed terminal ends a waiting run the same way (D14 "`SIGHUP`"; 128 + 1)"""
        process, marker = self.start_waiting_run()

        self.send(process, signal.SIGHUP)

        self.assertEqual(129, self.wait_for_exit(process))
        self.assertEqual((False, [self.held], []), (marker.exists(), self.stored_leases(), self.stored_waiters()))


# MARK: - a refusal is final: a signal after it is let go, and the refusal's exit status stands

# Runs a verb in-process, then sends the process `SIGTERM` once the verb has returned or raised,
# the last moment a signal can reach it before it exits: no subprocess can aim a signal that
# finely. A verb that raises is reported as `raised <name>` and exit 70. With `gone` as its
# second argument it first removes its own working directory.
SIGNALLED_AFTER_RETURN = (
    "import os, signal, sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from robolease.cli import main\n"
    "if sys.argv[2] == 'gone':\n"
    "    os.rmdir(os.getcwd())\n"
    "try:\n"
    "    status = main(sys.argv[3:])\n"
    "except Exception as error:\n"
    "    sys.stderr.write('raised %s\\n' % type(error).__name__)\n"
    "    status = 70\n"
    "os.kill(os.getpid(), signal.SIGTERM)\n"
    "sys.exit(status)\n"
)
class SignalAfterARefusal(WaitingOnAFullPool):

    def signalled_after_return(self, verb, *args, spec=None, cwd=None, is_cwd_gone=False):
        """`verb --spec <spec, else the scratch spec> <args>`, then `SIGTERM` once it has returned."""
        argv = [PYTHON, "-c", SIGNALLED_AFTER_RETURN, str(ROOT), "gone" if is_cwd_gone else "stay", verb,
                "--spec", str(self.spec_path if spec is None else spec)]
        return subprocess.run(argv + list(args),
                              cwd=str(self.work if cwd is None else cwd), env=self.env(), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=TIMEOUT)

    def given_unreadable_spec(self):
        path = self.scratch / "not-json-pool.json"
        self.given_bytes(path, b"{ not json")
        return path

    def test_exits_3_without_a_traceback_leaving_no_ticket__for_sigterm_after_acquire_wait_1_gave_up(self):
        """a waiter that gave up has nothing left for a signal to stop, so the signal is let go
        rather than escaping as a traceback (exit 1); the give-up's exit 3 stands (D16 "then exit 3")"""
        result = self.signalled_after_return("acquire", "--owner", OWNER, "--wait", "1")

        self.assertEqual((3, False), (result.returncode, "Traceback" in result.stderr))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_waiters()))

    def test_exits_3_without_a_traceback_starting_nothing__for_sigterm_after_a_refused_run(self):
        """a run refused at once is over before its command could start, so a signal is let go and
        the refusal's exit 3 stands (D11 "exit 3 at once")"""
        command, marker = self.given_never_started_command()

        result = self.signalled_after_return("run", "--", *command)

        self.assertEqual((3, False, False), (result.returncode, "Traceback" in result.stderr, marker.exists()))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def test_exits_4_without_a_traceback_starting_nothing__for_sigterm_after_a_run_with_no_spec(self):
        """a refusal that is not a full pool — no pool spec at all — is as final as one that is
        (D5 "exit 4"), so a signal after it is let go"""
        command, marker = self.given_never_started_command()

        result = self.signalled_after_return("run", "--", *command, spec=self.scratch / "no-such-pool.json")

        self.assertEqual((4, False, False), (result.returncode, "Traceback" in result.stderr, marker.exists()))

    def test_exits_5_without_a_traceback_starting_nothing__for_sigterm_after_a_run_with_an_unreadable_spec(self):
        """a run stopped by a spec it cannot read is over before its command could start, so a
        signal is let go and its exit 5 stands (D5 "exit 5"; the stop reached `lease_for` as an
        exception, not a refusal)"""
        command, marker = self.given_never_started_command()

        result = self.signalled_after_return("run", "--", *command, spec=self.given_unreadable_spec())

        self.assertEqual((5, False, False), (result.returncode, "Traceback" in result.stderr, marker.exists()))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def test_exits_5_without_a_traceback__for_sigterm_after_acquire_wait_1_with_an_unreadable_spec(self):
        """a waiter stopped by a spec it cannot read has nothing left for a signal to stop (D5 "exit 5")"""
        result = self.signalled_after_return("acquire", "--owner", OWNER, "--wait", "1",
                                             spec=self.given_unreadable_spec())

        self.assertEqual((5, False), (result.returncode, "Traceback" in result.stderr))
        self.assertEqual(([self.held], []), (self.stored_leases(), self.stored_tickets()))

    def test_the_verbs_own_error_is_the_last_word__for_sigterm_after_a_run_whose_folder_was_removed(self):
        """an error neither a refusal nor an unreadable file — here the run's working folder is gone
        when it asks for the folder to record — also ends the wait, so a signal after it is let go and
        the error is what the process reports, as an internal error's one line and exit 7, not a
        second traceback from the signal (030 R1)"""
        command, marker = self.given_never_started_command()
        folder = self.given_folder("removed")
        listing = self.given_listing_file([sim("Example Sim 1", 1)])

        result = self.signalled_after_return("run", "--listing", str(listing), "--", *command,
                                             cwd=folder, is_cwd_gone=True)

        self.assertEqual((exits.INTERNAL_ERROR, True, False),
                         (result.returncode, "robolease run: internal error: FileNotFoundError" in result.stderr,
                          "Interrupted" in result.stderr))
        self.assertEqual((False, [self.held], []), (marker.exists(), self.stored_leases(), self.stored_tickets()))


if __name__ == "__main__":
    unittest.main()
