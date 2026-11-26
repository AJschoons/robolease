"""Signals to a run (D14) and a wrapper killed outright (D15). `SIGINT`, `SIGTERM` and `SIGHUP`
sent to the wrapper while its command runs are passed to the command, and the wrapper gives the
leases back once the command has exited; sent before the command starts they end the run with
128 + N and nothing held; sent during the give-back they let it finish. A wrapper killed with
`SIGKILL` gives nothing back: reaping returns its leases.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. Signals go to the wrapper's pid only. A run's
command is `tests/run_probe.py`, which records each signal it receives."""
import os
import signal
import unittest

from robolease import runner
from tests.lease_harness import (
    OTHER_OWNER, STARTED, LeaseTestCase, device_id, reaped_by_slot, row, run_owner, sim,
)

SIGNAL_WAIT = 30


class SignalPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def start_held_run(self, *probe_options):
        """`run --devices 2 -- <probe --wait probe_options>`, returned once the command has started."""
        probe = self.given_probe()
        process = self.start_robolease_run("--devices", "2", "--", *probe.command("--wait", *probe_options))
        self.wait_until_started(probe)
        return process, probe


# MARK: - R9 · a signal to the wrapper while the command runs goes to the command (D14; RW5)

class SignalWhileTheCommandRuns(SignalPool):

    def test_passes_sigterm_to_the_command_once(self):
        """`SIGTERM` to the wrapper reaches the command — a stopped run would leave its command running on a device it no longer holds (D14 "passed to the command"; RW5)"""
        process, probe = self.start_held_run("--die-on-signal")

        self.send(process, signal.SIGTERM)

        self.wait_until_signalled(probe, signal.SIGTERM)
        self.assertEqual([signal.SIGTERM], probe.signals())

    def test_keeps_running_and_holding_both_leases__until_the_command_has_exited_after_sigterm(self):
        """the wrapper does not end with the signal: while the command still runs, it is there and its leases are held (D14 "the wrapper keeps waiting for it"; U1 "the wrapper is still there until the command exits")"""
        process, probe = self.start_held_run("--die-on-signal")
        self.send(process, signal.SIGTERM)

        self.wait_until_signalled(probe, signal.SIGTERM)

        self.assertEqual((None, ["held", "held"]),
                         (process.poll(), [entry["state"] for entry in self.stored_leases_of(run_owner(process.pid))]))

    def test_exits_143_with_no_lease_of_the_run_left__when_the_command_dies_of_the_passed_sigterm(self):
        """once the command dies of `SIGTERM`, the leases go back and the status is the command's under D13 (D14 "gives the leases back after it exits"; D13 "128 + N")"""
        process, probe = self.start_held_run("--die-on-signal")
        self.send(process, signal.SIGTERM)
        self.wait_until_signalled(probe, signal.SIGTERM)

        probe.let_go()

        self.assertEqual((143, []), (self.wait_for_exit(process), self.stored_run_leases()))

    def test_passes_sigint_and_exits_130_with_no_lease_of_the_run_left__when_the_command_dies_of_it(self):
        """`SIGINT` is passed on as `SIGTERM` is (D14 "`SIGINT`, `SIGTERM` and `SIGHUP` ... are passed to the command"; RW5)"""
        process, probe = self.start_held_run("--die-on-signal")
        self.send(process, signal.SIGINT)
        self.wait_until_signalled(probe, signal.SIGINT)

        probe.let_go()

        self.assertEqual(([signal.SIGINT], 130, []),
                         (probe.signals(), self.wait_for_exit(process), self.stored_run_leases()))

    def test_passes_sighup_and_exits_129_with_no_lease_of_the_run_left__when_the_command_dies_of_it(self):
        """`SIGHUP` — a closed terminal — is passed on as `SIGTERM` is (D14 "`SIGINT`, `SIGTERM` and `SIGHUP`")"""
        process, probe = self.start_held_run("--die-on-signal")
        self.send(process, signal.SIGHUP)
        self.wait_until_signalled(probe, signal.SIGHUP)

        probe.let_go()

        self.assertEqual(([signal.SIGHUP], 129, []),
                         (probe.signals(), self.wait_for_exit(process), self.stored_run_leases()))

    def test_keeps_both_leases__while_a_command_that_ignored_sigterm_runs_on(self):
        """a command that ignores the signal keeps its devices; giving them back under it would break it mid-run (U1 "A command that ignores the signal keeps its leases until it exits")"""
        process, probe = self.start_held_run()
        self.send(process, signal.SIGTERM)

        self.wait_until_signalled(probe, signal.SIGTERM)

        self.assertEqual((None, ["held", "held"]),
                         (process.poll(), [entry["state"] for entry in self.stored_leases_of(run_owner(process.pid))]))

    def test_exits_0_with_no_lease_of_the_run_left__when_a_command_that_ignored_sigterm_later_exits_0(self):
        """the run ends as its command does, the signal notwithstanding (D14 "gives the leases back after it exits and the status is the command's"; D13)"""
        process, probe = self.start_held_run()
        self.send(process, signal.SIGTERM)
        self.wait_until_signalled(probe, signal.SIGTERM)

        probe.let_go()

        self.assertEqual((0, []), (self.wait_for_exit(process), self.stored_run_leases()))


# MARK: - R9 · a signal before the command starts ends the run with 128 + N and nothing held (D14)

class SignalBeforeTheCommandStarts(SignalPool):

    def start_run_held_in_its_listing_fetch(self):
        self.fake.block("list")
        self.addCleanup(self.fake.release_block, "list")
        command, marker = self.given_never_started_command()
        process = self.start_robolease_run("--devices", "2", "--", *command)
        self.assertTrue(self.fake.wait_until_blocked("list", SIGNAL_WAIT))
        return process, marker

    def test_exits_143_leasing_and_starting_nothing__for_sigterm_during_the_listing_fetch(self):
        """`SIGTERM` while the fetch is blocked ends the run at once: no lease, no command (D14 "the command never starts, exit 128 + N"; U1 "exit 143, no lease in the store, the command never started")"""
        process, marker = self.start_run_held_in_its_listing_fetch()

        self.send(process, signal.SIGTERM)

        self.assertEqual((143, [], False), (self.wait_for_exit(process), self.stored_leases(), marker.exists()))

    def test_exits_130_leasing_and_starting_nothing__for_sigint_during_the_listing_fetch(self):
        """`SIGINT` before the command starts is 128 + 2 with nothing held (D14 "Sent to a `run` ... at any moment before a command has started")"""
        process, marker = self.start_run_held_in_its_listing_fetch()

        self.send(process, signal.SIGINT)

        self.assertEqual((130, [], False), (self.wait_for_exit(process), self.stored_leases(), marker.exists()))


# MARK: - R9 · a signal during the give-back lets it finish; the status stays the command's (D14)

class SignalDuringTheGiveBack(SignalPool):

    def test_finishes_both_shutdowns_and_exits_9__for_sigterm_while_the_first_shutdown_is_blocked(self):
        """`SIGTERM` mid give-back does not cut it short: both devices are shut down, no lease of the run is left, and the status is the command's 9 (D14 "the give-back finishes and the exit status is still D13's")"""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")
        process = self.start_robolease_run("--devices", "2", "--", "sh", "-c", "exit 9")
        self.assertTrue(self.fake.wait_until_blocked("shutdown", SIGNAL_WAIT))

        self.send(process, signal.SIGTERM)
        self.fake.release_block("shutdown")

        self.assertEqual((9, [], [device_id(1), device_id(2)]),
                         (self.wait_for_exit(process), self.stored_run_leases(), self.shutdowns()))


# MARK: - R9 · a second signal before the command starts lets the give-back the first began finish (D14)

class SecondSignalBeforeTheCommandStarts(unittest.TestCase):
    """In process: the wrapper's `runner.Signals`, with real signals sent to this process. A
    subprocess cannot place the second signal inside the microseconds between the first one's
    `Interrupted` and the give-back; here it lands there every time."""

    def setUp(self):
        for number in runner.PASSED_ON:
            self.addCleanup(signal.signal, number, signal.getsignal(number))

    def test_lets_a_second_sigterm_go_by__while_the_first_one_is_ending_the_run(self):
        """A `SIGTERM` that arrives while an earlier one is ending the run does not end it again, so the give-back it began still runs (D14 "every lease the run was granted goes back")"""
        signals = runner.Signals()
        seen = []

        try:
            os.kill(os.getpid(), signal.SIGTERM)
        except runner.Interrupted as first:
            seen.append(first.number)
            try:
                os.kill(os.getpid(), signal.SIGTERM)
                seen.append("given back")
            except runner.Interrupted:
                seen.append("interrupted again")

        self.assertEqual([signal.SIGTERM, "given back"], seen)


# MARK: - R10 · a wrapper killed with SIGKILL gives nothing back; reaping returns its leases (D15; RW6)

class KilledWrapper(LeaseTestCase):
    """One slot on iOS 27.2, listed and free. A run holds it with its command running when the
    test kills the wrapper with `SIGKILL`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def kill_wrapper_holding_slot_1(self, *run_options):
        """Returns the killed wrapper's pid once it is dead and waited for."""
        probe = self.given_probe()
        process = self.start_robolease_run(*run_options, "--", *probe.command("--wait"))
        self.wait_until_started(probe)
        self.send(process, signal.SIGKILL)
        self.wait_for_exit(process)
        return process.pid

    def test_grants_slot_1_to_another_owners_next_acquire__when_the_wrapper_had_pid_evidence(self):
        """a killed wrapper's pid-evidence lease is reaped as owner-gone on the next command, so its device is not stranded (D15 "as owner-gone on anyone's next command with pid evidence"; RW6)"""
        self.given_wrapper_start_readable(STARTED)
        self.kill_wrapper_holding_slot_1()

        result = self.acquire(OTHER_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_records_no_shutdown__when_another_owners_acquire_reaps_the_killed_wrappers_lease(self):
        """reaping never shuts a device down, and the killed wrapper gave nothing back (D15 "A wrapper killed with `SIGKILL` gives nothing back"; U1 "no `shutdown` call is recorded for the reap")"""
        self.given_wrapper_start_readable(STARTED)
        self.kill_wrapper_holding_slot_1()

        result = self.acquire(OTHER_OWNER)

        self.assertEqual((0, []), (result.returncode, self.shutdowns()), result.stderr)

    def test_reports_slot_1_reaped_as_owner_gone__for_status_json_after_the_wrapper_is_killed(self):
        """the next command reports the run's lease reaped as `owner-gone` (D15 "reaping returns its leases, as owner-gone"; Smoke S2)"""
        self.given_wrapper_start_readable(STARTED)
        pid = self.kill_wrapper_holding_slot_1()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": run_owner(pid), "reason": "owner-gone"}], reaped_by_slot(status))

    def test_grants_slot_1_to_another_owners_acquire__once_a_killed_wrappers_2_second_limit_has_passed(self):
        """with no start time, a killed wrapper's lease expires once its limit passes unrenewed (D15 "as expired once the limit passes with a time limit")"""
        self.kill_wrapper_holding_slot_1("--ttl", "2")
        last_renewed = self.stored_leases()[0]["renewed_at"]
        self.wait_for_clock(last_renewed + 3)

        result = self.acquire(OTHER_OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


if __name__ == "__main__":
    unittest.main()
