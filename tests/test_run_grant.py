"""What `robolease run` is granted (D7, D8, D10, D11, D22): N new leases owned by
`run-<the wrapper's pid>`, chosen and recorded in one locked step by 001's D23 among free slots on
the wanted runtime, or none at all and exit 3; with the wrapper's pid evidence, else a time limit
of `--ttl` seconds, 600 by default; and nothing a dead wrapper with the same pid left behind.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock. A run's command is `tests/run_probe.py`, held
running until the test lets it go."""
import unittest

from tests.lease_harness import (
    OTHER_OWNER, OWNER, RESTARTED, STARTED, LeaseTestCase, device_id, lease, now, pid_evidence, row, run_owner,
    sim, slot_entry, time_limit,
)

ROBOLEASE_OWNER = "ROBOLEASE_OWNER"


class RunningPool(LeaseTestCase):
    """Starts runs whose command is a probe held running, and reads what they were granted."""

    def start_held_run(self, *run_options, env=None, cwd=None):
        """`run <run_options> -- <probe --wait>`, returned once the command has started."""
        probe = self.given_probe()
        process = self.start_robolease_run(*run_options, "--", *probe.command("--wait"), env=env, cwd=cwd)
        self.wait_until_started(probe)
        return process, probe


class TwoFreeSlots(RunningPool):
    """Slots 1 and 2 on iOS 27.2, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


# MARK: - R4 · a run's leases are its own: run-<wrapper pid>, the wrapper's evidence and folder (D7, D8; U1 "Grant")

class Grant(TwoFreeSlots):

    def test_holds_slots_1_and_2_for_run_and_the_wrapper_pid__while_the_command_runs(self):
        """`run --devices 2` stores two held leases owned by `run-<wrapper pid>` before its command starts (D7 "The owner is `run-<the wrapper's pid>`"; D10; RW1)"""
        process, _probe = self.start_held_run("--devices", "2")

        self.assertEqual([(1, "held"), (2, "held")],
                         [(entry["slot"], entry["state"]) for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_records_the_wrapper_pid_and_its_start_time__when_the_start_time_reads(self):
        """each lease carries pid evidence naming the wrapper and its start time, so a killed wrapper's devices come back on the next command (D8 "the pid and its start time when the start time reads")"""
        self.given_wrapper_start_readable(STARTED)

        process, _probe = self.start_held_run("--devices", "2")

        self.assertEqual([pid_evidence(process.pid, STARTED)] * 2,
                         [entry["evidence"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_records_a_600_second_time_limit__when_the_wrappers_start_time_is_unreadable(self):
        """with no start time, each lease takes a 600-second limit — 43,200 would strand a killed run's devices for twelve hours (D8 "else a time limit of `--ttl` seconds, default 600 for `run`")"""
        process, _probe = self.start_held_run("--devices", "2")

        self.assertEqual([time_limit(600)] * 2,
                         [entry["evidence"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_records_a_90_second_time_limit__for_ttl_90(self):
        """`--ttl 90` sets the limit of each lease (D8 "a time limit of `--ttl` seconds"; U1 "with `--ttl 90`, 90")"""
        process, _probe = self.start_held_run("--devices", "2", "--ttl", "90")

        self.assertEqual([time_limit(90)] * 2,
                         [entry["evidence"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_records_the_wrappers_working_folder__as_each_leases_cwd(self):
        """the lease's folder is where the wrapper was started — `status` shows it to other agents (D7 "The lease's `cwd` is the wrapper's working folder")"""
        folder = self.given_folder("app")

        process, _probe = self.start_held_run("--devices", "2", cwd=folder)

        self.assertEqual([str(folder)] * 2,
                         [entry["cwd"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_owns_both_leases_as_run_pid__when_robolease_owner_is_session_abc(self):
        """`ROBOLEASE_OWNER` is not read: a session's lease and a run's can never be mistaken (D7 "does not read `ROBOLEASE_OWNER`"; U1 "changes none of this")"""
        process, _probe = self.start_held_run("--devices", "2", env=self.env(**{ROBOLEASE_OWNER: OWNER}))

        self.assertEqual([run_owner(process.pid)] * 2, [entry["owner"] for entry in self.stored_leases()])

    def test_stores_an_ordinary_lease__for_run_devices_1(self):
        """a run's lease has exactly the lease format's fields and values, acquired and renewed at the grant (D22 "A granted lease is an ordinary lease. The lease format ... unchanged")"""
        before = now()
        process, _probe = self.start_held_run()
        after = now()

        stored = self.stored_leases()
        self.assertEqual(1, len(stored), stored)
        self.assertIsNow(stored[0]["acquired_at"], before, after)
        moment = stored[0]["acquired_at"]
        self.assertEqual(lease(1, "Example Sim 1", 1, owner=run_owner(process.pid), cwd=str(self.work),
                               evidence=time_limit(600), acquired_at=moment, renewed_at=moment), stored[0])

    def test_shows_slots_1_and_2_leased_to_run_pid__for_status_json_while_the_command_runs(self):
        """`status --json` shows a run's slots as any other lease, with its existing keys (D22 "every existing `status --json` key [is] unchanged")"""
        process, _probe = self.start_held_run("--devices", "2")

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([("leased", run_owner(process.pid))] * 2,
                         [(slot_entry(status, n)["state"], slot_entry(status, n)["owner"]) for n in (1, 2)])


# MARK: - R5 · the N slots are chosen by 001's D23 among free slots on the wanted runtime (D10; U1 "Selection")

class Selection(RunningPool):

    def test_takes_slots_3_and_1__for_devices_2_when_slot_3_is_booted(self):
        """a booted device first, then the lowest slot, applied twice (D10 "001's D23 applied N times (a booted device first, then the lowest slot)")"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, state="Booted"))

        process, _probe = self.start_held_run("--devices", "2")

        self.assertEqual([1, 3], [entry["slot"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_takes_slots_2_and_4__for_runtime_7_1_beside_a_booted_ios_27_2(self):
        """only slots whose runtime contains `7.1` are candidates, a booted device on another runtime included (D10 "among free slots on the wanted runtime"; 001's D23 "contains the wanted runtime as a case-insensitive substring")"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Watch 2", runtime="watchOS 7.1"),
                         row(3, "Example Sim 3"), row(4, "Example Sim 4", runtime="iOS 17.1")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Watch 2", 2, runtime="watchOS 7.1"),
                           sim("Example Sim 3", 3), sim("Example Sim 4", 4, runtime="iOS 17.1"))

        process, _probe = self.start_held_run("--devices", "2", "--runtime", "7.1")

        self.assertEqual([2, 4], [entry["slot"] for entry in self.stored_leases_of(run_owner(process.pid))])

    def test_exits_3_naming_the_default_runtime_and_never_starts__when_no_pool_device_carries_it(self):
        """a bare run whose spec default `iOS 28.0` no pool device runs is exit 3 carrying that runtime, with no fallback to another (001's D17 "exits 3; the message carries that runtime"; D10 "001's D17 applies to a bare `run`")"""
        self.given_spec([row(1, "Example Sim 1")], default_runtime="iOS 28.0")
        self.given_devices(sim("Example Sim 1", 1))
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)
        self.assertIn("iOS 28.0", result.stderr)


# MARK: - R5 · all or none: fewer than N free records nothing and is exit 3 (D10, D11; U1 "All or none"; RW2)

class AllOrNone(RunningPool):
    """Slots 1 and 2 on iOS 27.2, listed."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.command, self.marker = self.given_never_started_command()

    def test_exits_3_and_never_starts_the_command__for_devices_2_when_one_slot_is_free(self):
        """two asked, one free: exit 3 and no command (D10 "Fewer than N free: no lease is recorded"; RW2)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

        result = self.robolease_run("--devices", "2", "--", *self.command)

        self.assertEqual((3, False), (result.returncode, self.marker.exists()), result.stderr)

    def test_leaves_the_stores_leases_as_they_were__for_devices_2_when_one_slot_is_free(self):
        """a partial grant never reaches the store: slot 1 stays free (D10 "no lease is recorded"; Hotspot "a partial grant must never reach the store")"""
        theirs = lease(2, "Example Sim 2", 2, owner=OTHER_OWNER)
        self.given_store(theirs)

        self.robolease_run("--devices", "2", "--", *self.command)

        self.assertEqual([theirs], self.stored_leases())

    def test_exits_3_and_never_starts_the_command__for_devices_3_in_a_pool_of_two_rows(self):
        """more devices than the pool has rows can never be met: exit 3 at once (D11 "N greater than the number of slots ... is exit 3 at once")"""
        result = self.robolease_run("--devices", "3", "--", *self.command)

        self.assertEqual((3, False, []), (result.returncode, self.marker.exists(), self.stored_leases()),
                         result.stderr)


class BesideASessionLease(RunningPool):
    """Slots 1 and 2 on iOS 27.2, listed; `session-abc` holds slot 1 and runs `run` with
    `ROBOLEASE_OWNER=session-abc`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.sessions = lease(1, "Example Sim 1", 1, owner=OWNER)
        self.given_store(self.sessions)
        self.session_env = self.env(**{ROBOLEASE_OWNER: OWNER})

    def test_takes_slot_2_and_leaves_slot_1_as_it_was__while_the_command_runs(self):
        """the run takes the other slot as a new grant and does not renew or move the session's own (D7 "never renews or reuses a lease already in the store"; U1 "slot 1's lease is untouched ... during")"""
        process, _probe = self.start_held_run(env=self.session_env)

        self.assertEqual(([self.sessions], [2]),
                         (self.stored_leases_of(OWNER),
                          [entry["slot"] for entry in self.stored_leases_of(run_owner(process.pid))]))

    def test_leaves_only_slot_1_as_it_was__after_the_command_ends(self):
        """giving back touches only what the run was granted: the session keeps slot 1 (D15 "the leases it was granted, and only those"; U1 "untouched ... after")"""
        result = self.robolease_run("--", "sh", "-c", "exit 0", env=self.session_env)

        self.assertEqual((0, [self.sessions]), (result.returncode, self.stored_leases()), result.stderr)


# MARK: - R4 · a dead wrapper's leases do not pass to a new one with its pid (D7; U1 "A dead wrapper's leases")

class DeadWrapperWithTheSamePid(RunningPool):
    """Slots 1 and 2 on iOS 27.2, listed. The run goes through the launcher, so a test can store a
    lease owned by `run-<its pid>` before the wrapper starts."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def launch_held_run(self, *run_options):
        probe = self.given_probe()
        process = self.launch_robolease_run(*run_options, "--", *probe.command("--wait"))
        return process, probe

    def test_takes_slots_1_and_2_as_new_grants__when_the_old_lease_records_another_start_time(self):
        """a stored `run-<pid>` lease whose start time differs from the new wrapper's is reaped as owner-gone and the run's 2 are new grants, under its own start time (D7 "a reused pid cannot inherit a dead wrapper's leases"; 001's D21)"""
        process, probe = self.launch_held_run("--devices", "2")
        long_ago = now() - 3600
        self.given_store(lease(1, "Example Sim 1", 1, owner=run_owner(process.pid),
                               evidence=pid_evidence(process.pid, STARTED), acquired_at=long_ago,
                               renewed_at=long_ago))
        self.ps.set_start(process.pid, RESTARTED)
        granted_from = now()

        self.let_launched_run_go()

        self.wait_until_started(probe)
        leases = self.stored_leases_of(run_owner(process.pid))
        self.assertEqual([(1, pid_evidence(process.pid, RESTARTED)), (2, pid_evidence(process.pid, RESTARTED))],
                         [(entry["slot"], entry["evidence"]) for entry in leases])
        self.assertGreaterEqual(min(entry["acquired_at"] for entry in leases), granted_from)

    def test_takes_slot_2_and_leaves_slot_1_as_it_was__when_the_old_lease_is_on_a_time_limit_not_yet_passed(self):
        """a stored `run-<pid>` lease on a live time limit is left alone and the run is granted the free slot (D7 "never renews or reuses a lease already in the store"; U1 "it is left alone")"""
        process, probe = self.launch_held_run()
        old = lease(1, "Example Sim 1", 1, owner=run_owner(process.pid))
        self.given_store(old)

        self.let_launched_run_go()

        self.wait_until_started(probe)
        leases = self.stored_leases_of(run_owner(process.pid))
        self.assertEqual((old, [1, 2]), (leases[0], [entry["slot"] for entry in leases]))

    def test_leaves_slot_1_stored_and_shuts_down_device_2_only__after_the_command_ends(self):
        """the run gives back only what it was granted: the old lease with its owner string stays (D7; D15 "the leases it was granted, and only those"; U1 "never given back by the new run")"""
        process, probe = self.launch_held_run()
        old = lease(1, "Example Sim 1", 1, owner=run_owner(process.pid))
        self.given_store(old)
        self.let_launched_run_go()
        self.wait_until_started(probe)

        probe.let_go()

        self.assertEqual(0, self.wait_for_exit(process))
        self.assertEqual(([old], [device_id(2)]), (self.stored_leases(), self.shutdowns()))

    def test_exits_3__for_devices_2_when_the_old_lease_on_a_time_limit_holds_slot_1(self):
        """the old lease counts as held, so two cannot be met from one free slot (U1 "counted as held"; D10)"""
        command, marker = self.given_never_started_command()
        process = self.launch_robolease_run("--devices", "2", "--", *command)
        self.given_store(lease(1, "Example Sim 1", 1, owner=run_owner(process.pid)))

        self.let_launched_run_go()

        self.assertEqual((3, False), (self.wait_for_exit(process), marker.exists()))


if __name__ == "__main__":
    unittest.main()
