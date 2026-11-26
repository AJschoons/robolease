"""How a run ends (D13, D15): once the command has started, `run`'s exit status is the command's
own, 128 + N for a death by signal N, 127 for a command not found and 126 for one that cannot be
run; and every lease the run was granted, and only those, goes back, one shutdown per device in
slot order unless `--no-shutdown`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, on the real clock."""
import os
import unittest

from tests.lease_harness import OTHER_OWNER, LeaseTestCase, device_id, row, sim


class ExitPool(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, listed and free, slot 3's device booted: `--devices 2` takes
    slots 3 and 1, so the order of choosing and slot order differ."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3, state="Booted"))


# MARK: - R7 · once the command has started, the exit status is the command's (D13; RW3, RW4)

class ExitStatus(ExitPool):

    def test_exits_7_with_no_lease_of_the_run_left__when_the_command_exits_7(self):
        """the command's own status is the run's, so a test runner's failure reaches the caller (D13 "the exit status is the command's own"; RW3)"""
        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "exit 7")

        self.assertEqual((7, []), (result.returncode, self.stored_run_leases()), result.stderr)

    def test_exits_137_with_no_lease_of_the_run_left__when_the_command_is_killed_by_sigkill(self):
        """a command killed by signal 9 makes the run exit 128 + 9 (D13 "128 + N when signal N killed it"; RW4; Landmines "a signal death as a negative return code")"""
        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "kill -9 $$")

        self.assertEqual((137, []), (result.returncode, self.stored_run_leases()), result.stderr)

    def test_exits_127_with_no_lease_of_the_run_left__when_the_command_is_not_found(self):
        """a command name that does not exist is 127, after its leases are given back (D13 "A command that is not found is 127 ... after the leases are given back")"""
        result = self.robolease_run("--", "robolease-example-no-such-command")

        self.assertEqual((127, []), (result.returncode, self.stored_run_leases()), result.stderr)

    def test_exits_126_with_no_lease_of_the_run_left__when_the_command_is_not_executable(self):
        """a file that may not be executed is 126, after its leases are given back (D13 "one that cannot be run 126")"""
        script = self.given_bytes(self.work / "not-executable.sh", b"#!/bin/sh\nexit 0\n")
        os.chmod(str(script), 0o644)

        result = self.robolease_run("--", str(script))

        self.assertEqual((126, []), (result.returncode, self.stored_run_leases()), result.stderr)

    def test_shuts_its_granted_device_down__when_the_command_is_not_found(self):
        """a command that is not found was started after the grant, so its device goes back as any run's does (D13 "both after the leases are given back"; D15 "On every path ... go back as D4 describes") (assumed Q1)"""
        result = self.robolease_run("--", "robolease-example-no-such-command")

        self.assertEqual((127, [device_id(3)]), (result.returncode, self.shutdowns()), result.stderr)

    def test_exits_7_with_no_lease_of_the_run_left__when_a_shutdown_fails(self):
        """a failed shutdown while giving back changes neither the status nor the removal (D13 "A failure while giving leases back ... never changes the status"; 001's RL3 via D4)"""
        self.fake.set_exit("shutdown", 1)

        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "exit 7")

        self.assertEqual((7, []), (result.returncode, self.stored_run_leases()), result.stderr)

    def test_exits_7_with_a_line_on_standard_error_and_no_traceback__when_the_store_cannot_be_written_while_giving_back(self):
        """a store that became unwritable after the command started is reported on standard error, and the status is still the command's, not D5's 5 (D13 "a line on standard error and never changes the status"; D13 over D5 "Once it has started")"""
        self.addCleanup(lambda: self.state_dir.exists() and os.chmod(str(self.state_dir), 0o755))
        script = 'chmod 555 "$1"; exit 7'

        result = self.robolease_run("--", "sh", "-c", script, "sh", str(self.state_dir))

        self.assertEqual(7, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotEqual("", result.stderr.strip())


# MARK: - R8 · every granted lease goes back, one shutdown per device in slot order (D15, D4; RW11)

class GivingBack(ExitPool):

    def test_shuts_down_device_1_then_device_3__after_the_command_ends(self):
        """one shutdown per granted device, in slot order though slot 3 was chosen first (D15 "go back as D4 describes"; D4 "in slot order"; U1 "one `shutdown` call per granted device, in slot order")"""
        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "exit 0")

        self.assertEqual((0, [device_id(1), device_id(3)]), (result.returncode, self.shutdowns()), result.stderr)

    def test_leaves_no_lease_of_the_run__after_the_command_ends(self):
        """the store holds none of the run's leases once it has ended (D15; RW1 "both leases are gone after it exits")"""
        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "exit 0")

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_shuts_nothing_down_and_leaves_no_lease_of_the_run__for_no_shutdown(self):
        """`--no-shutdown` gives the leases back and leaves the devices running (D15 "`--no-shutdown` skips the shutdowns"; RW11)"""
        result = self.robolease_run("--devices", "2", "--no-shutdown", "--", "sh", "-c", "exit 0")

        self.assertEqual((0, [], []), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)


class GivingBackOneSlot(LeaseTestCase):
    """One slot on iOS 27.2, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def test_refuses_another_owners_acquire_with_exit_3__while_the_runs_shutdown_is_still_running(self):
        """a device still shutting down is no one's to take (D15 "go back as D4 describes"; 001's D13 "A `releasing` slot is not free"; U1 "another owner's `acquire` for that runtime is exit 3")"""
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")
        process = self.start_robolease_run("--", "sh", "-c", "exit 0")
        self.assertTrue(self.fake.wait_until_blocked("shutdown", 30))

        result = self.acquire(OTHER_OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.fake.release_block("shutdown")
        self.wait_for_exit(process)


if __name__ == "__main__":
    unittest.main()
