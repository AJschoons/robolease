"""`robolease run`'s line (D6, D7): a verb the help names, everything after the first `--` passed
on untouched, and any line that is not a well-formed run refused with exit 2 before anything is
leased or the command starts.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import shlex
import subprocess
import unittest

from tests.lease_harness import ROOT, LeaseTestCase, row, sim

ROBOLEASE_ADMIN = ROOT / "bin" / "robolease-admin"


class RunLinePool(LeaseTestCase):
    """One slot on iOS 27.2, listed and free: a line wrongly accepted as `--devices 1` would lease
    it, and one wrongly read as `--devices 9` could not be met."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.command, self.marker = self.given_never_started_command()

    def assertRefusedAsUsage(self, result):
        """Exit 2, nothing leased, and the command never started."""
        self.assertEqual((2, [], False), (result.returncode, self.stored_leases(), self.marker.exists()),
                         result.stderr)


# MARK: - R1 · run is a verb (U1 "Entry seam")

class RunIsAVerb(RunLinePool):

    def test_names_run_and_exits_0__for_help(self):
        """`robolease --help` names `run` — an agent reading the help would never learn the wrapper exists (U1 "`--help` names it")"""
        result = self.robolease("--help")

        self.assertEqual((0, ""), (result.returncode, result.stderr))
        self.assertRegex(result.stdout, r"\brun\b")

    def test_exits_2__for_robolease_admin_run(self):
        """`robolease-admin run` stays a usage error — the verb leaking into the admin command widens it (D22 "`robolease-admin` is unchanged")"""
        result = subprocess.run([str(ROBOLEASE_ADMIN), "run", "--", "sh", "-c", "exit 0"], cwd=str(self.work),
                                env=self.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=60)

        self.assertEqual((2, ""), (result.returncode, result.stdout))


# MARK: - R1 · a line that is not a well-formed run is exit 2, nothing leased, nothing started (D6, D7, D13)

class RunLineRefused(RunLinePool):

    def test_exits_2_leasing_nothing__for_run_alone(self):
        """`robolease run` with nothing else is a usage error — a run with no command would lease a device for nothing (U1 "`robolease run` alone")"""
        result = self.robolease("run")

        self.assertEqual((2, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_exits_2_leasing_nothing__for_devices_2_with_no_double_dash(self):
        """`run --devices 2` with no `--` is a usage error (D6 "No `--` ... is exit 2")"""
        result = self.robolease_run("--devices", "2")

        self.assertEqual((2, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_exits_2_leasing_nothing__for_a_double_dash_with_nothing_after_it(self):
        """`run --` is a usage error (D6 "or nothing after it, is exit 2")"""
        result = self.robolease_run("--")

        self.assertEqual((2, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_exits_2_leasing_and_starting_nothing__for_devices_minus_1(self):
        """`--devices -1` is refused — N is a whole number of 0 or more (D6; U1 "`run --devices -1 -- true`")"""
        result = self.robolease_run("--devices", "-1", "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_devices_x(self):
        """`--devices x` is refused — a count that is not a number must not fall back to 1 (D6; U1 "`run --devices x -- true`")"""
        result = self.robolease_run("--devices", "x", "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_owner(self):
        """`run --owner a` is refused — a run owns its own leases, so a session's lease and a run's could be mistaken (D7 "`run` takes no `--owner`")"""
        result = self.robolease_run("--owner", "a", "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_owner_pid(self):
        """`run --owner-pid 5` is refused — the evidence is the wrapper's own pid (D7 "takes no ... `--owner-pid`")"""
        result = self.robolease_run("--owner-pid", "5", "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_cwd(self):
        """`run --cwd <folder>` is refused — the lease's folder is the wrapper's (D7 "takes no ... `--cwd`")"""
        result = self.robolease_run("--cwd", str(self.given_folder("elsewhere")), "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_listing_from_standard_input(self):
        """`run --listing -` is refused — standard input is the command's, and reading it would swallow the command's input (D6 "`--listing -` is exit 2 on `run`")"""
        result = self.robolease_run("--listing", "-", "--", *self.command)

        self.assertRefusedAsUsage(result)

    def test_exits_2_leasing_and_starting_nothing__for_ttl_0(self):
        """`--ttl 0` is refused — a time limit is a whole number of 1 or more (D6 "`--ttl` a whole number of 1 or more"; D13 "refusals are 2")"""
        result = self.robolease_run("--ttl", "0", "--", *self.command)

        self.assertRefusedAsUsage(result)


# MARK: - R1 · everything after the first `--` is the command, passed on untouched (D6)

class CommandPassedOnUntouched(RunLinePool):

    def given_argument_recorder(self):
        """`sh -c` that writes `$0` and each argument after it, one per line, to a file. Returns
        (the script, the file)."""
        recorded = self.scratch / "arguments"
        return 'printf "%%s\\n" "$0" "$@" > %s' % shlex.quote(str(recorded)), recorded

    def test_passes_devices_9_to_the_command__when_it_follows_the_double_dash(self):
        """`run -- sh -c '…' --devices 9` hands `--devices 9` to the command and leases the default one — read as run's own it would ask for 9 of a one-slot pool (U1 "passes `--devices 9` to the command")"""
        script, recorded = self.given_argument_recorder()

        result = self.robolease_run("--", "sh", "-c", script, "--devices", "9")

        self.assertEqual((0, "--devices\n9\n"), (result.returncode, recorded.read_text(encoding="utf-8")),
                         result.stderr)

    def test_passes_a_second_double_dash_to_the_command(self):
        """only the first `--` is run's; a later one is the command's argument (D6 "Everything after the first `--` is the command, passed on untouched")"""
        script, recorded = self.given_argument_recorder()

        result = self.robolease_run("--", "sh", "-c", script, "first", "--", "--ttl")

        self.assertEqual((0, "first\n--\n--ttl\n"), (result.returncode, recorded.read_text(encoding="utf-8")),
                         result.stderr)

    def test_takes_the_pool_from_the_listing_file_and_calls_no_simctl_list__for_listing_a_file(self):
        """`run --listing <file>` reads its pool from the file, as `acquire` does: the fake lists no device, so a fetch would find no pool (D6 "`[--listing PATH]`"; 001's D11 "no `simctl list` call is made")"""
        listing_file = self.given_listing_file([sim("Example Sim 1", 1)])
        self.given_devices()

        result = self.robolease_run("--listing", str(listing_file), "--", "sh", "-c", "exit 0")

        self.assertEqual((0, 0), (result.returncode, self.list_calls()), result.stderr)


if __name__ == "__main__":
    unittest.main()
