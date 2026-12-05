"""The exit-6 message (011's D16; U3 rules L1, L1b, L2): it names the slot's log only when this start
wrote it; otherwise it says the emulator was not launched, and it never names a file that does not
exist. A start whose lease is gone before the launch names no log, an earlier start's log beside it
included; a launch that fails says the emulator was not launched; an emulator that exited, or never
became usable, is named by the log this start wrote. The words are the Worker's: the tests hold
which file is named, that it exists, and that the message says the emulator was not launched.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake `xcrun`, the
fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`. The
pool is the Formats spec: slot 1 `Example Sim 1` and slot 11 `Example_AVD_1` on console port 5600
behind adb server 5701, both listed and free.

A lease gone before the launch (`emulators.py:38-39`) is made the one way a test can hold a request
between its grant and its start: `session-def`'s release of slot 1, cut short more than 120 seconds
ago, is finished by the request before it starts its emulator, and while the fake `xcrun` holds that
shutdown the test removes the request's starting lease from the store under the lock, as
`robolease-admin release --force` would."""
import re
import unittest

from tests.fake_android import BOOT_COMPLETED, EMULATOR_SAID
from tests.lease_harness import (
    ANDROID_KIND, ANDROID_SLOT, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, SIM_SLOT, STEP_WAIT, AndroidTestCase, lease,
)

# D16 leaves the words to the Worker. The brief's own: "it says the emulator was not launched". A
# negation and the word `launched` on one line (assumed Q1).
NOT_LAUNCHED = re.compile(r"(?i)\b(not|never)\b[^\n]*\blaunched\b")
# A release cut short more than 120 seconds ago is abandoned, and the next request finishes it.
ABANDONED_RELEASE_AGE = 121
SHUTDOWN = "shutdown"
EARLIER_LOG_TEXT = "earlier-start-output-Tz4"
QUICK_START_LIMIT = 1
SANDBOXED_EXIT = 132


def without_slot_11(document):
    """The store `document` with slot 11's lease taken out, as a force release takes it."""
    document["leases"] = [held for held in document["leases"] if held["slot"] != ANDROID_SLOT]


class ExitSixPool(AndroidTestCase):
    """The Formats pool, both slots listed and free, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()

    def given_earlier_log(self):
        """`emulator-slot-11.log` in the state directory, left by an earlier start of slot 11."""
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.emulator_log().write_text(EARLIER_LOG_TEXT + "\n", encoding="utf-8")

    def names_the_log(self, message):
        """Whether `message` names slot 11's log, by its path or by its file name."""
        return self.emulator_log().name in message

    def log_text(self):
        """What slot 11's log holds; empty when there is none."""
        log = self.emulator_log()
        return log.read_text(encoding="utf-8") if log.is_file() else ""


# MARK: - L1 · a start whose lease is gone before the launch names no log (D16)

class LeaseGoneBeforeLaunch(ExitSixPool):
    """`session-def`'s release of slot 1 was cut short 121 seconds ago, so a request finishes it
    first; the fake `xcrun` holds that shutdown until the test lets it go."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(SIM_SLOT, SIM_NAME, 1, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - ABANDONED_RELEASE_AGE, clock=CLOCK))
        self.fake.block(SHUTDOWN)
        self.addCleanup(self.fake.release_block, SHUTDOWN)

    def lease_taken_before_launch(self, process):
        """Once `process` holds in the shutdown, after its grant and before its start, removes slot
        11's lease under the lock and lets the shutdown go. Returns (exit status, standard error)."""
        self.assertTrue(self.fake.wait_until_blocked(SHUTDOWN, STEP_WAIT),
                        "the request did not finish the abandoned release: %r" % (self.output_of(process),))
        self.edit_under_lock(self.store_path, without_slot_11)
        self.fake.release_block(SHUTDOWN)
        status = self.wait_for_exit(process)
        return status, self.output_of(process)[1]

    def acquire_whose_lease_goes_before_launch(self):
        return self.lease_taken_before_launch(self.start_acquire_android(OWNER))

    def run_whose_lease_goes_before_launch(self):
        return self.lease_taken_before_launch(self.start_robolease_run("--kind", ANDROID_KIND, "--", "/usr/bin/true"))


class AcquireLeaseGoneBeforeLaunch(LeaseGoneBeforeLaunch):

    def test_exits_6__for_acquire_whose_lease_is_gone_before_launch(self):
        """`acquire` exits 6 — the caller must still tell a device that did not start from a busy pool (L1 "`acquire` or `run` exits 6"; D16; L1.1)"""
        status, stderr = self.acquire_whose_lease_goes_before_launch()

        self.assertEqual(6, status, stderr)

    def test_names_no_log__for_acquire_whose_lease_is_gone_before_launch(self):
        """the message names no `emulator-slot-11.log` — this start wrote none, and a person sent to read it finds nothing, or another start's output (L1 "The message names no log"; D16 "names the log only when this start wrote it … it names no file that does not exist"; L1.2)"""
        _, stderr = self.acquire_whose_lease_goes_before_launch()

        self.assertFalse(self.names_the_log(stderr), stderr)

    def test_says_the_emulator_was_not_launched__for_acquire_whose_lease_is_gone_before_launch(self):
        """the message says the emulator was not launched — the reader must not go looking for an emulator's output (D16 "otherwise it says the emulator was not launched … true for a start refused before launch"; L1.3) (assumed Q1)"""
        _, stderr = self.acquire_whose_lease_goes_before_launch()

        self.assertRegex(stderr, NOT_LAUNCHED)


class AcquireLeaseGoneBeforeLaunchBesideAnEarlierLog(LeaseGoneBeforeLaunch):
    """And `emulator-slot-11.log` from an earlier start of slot 11 is in the state directory."""

    def setUp(self):
        super().setUp()
        self.given_earlier_log()

    def test_names_no_log__for_acquire_whose_lease_is_gone_before_launch_beside_an_earlier_log(self):
        """the message names no log though one exists — that log is an earlier start's, and naming it blames this start for that one's failure (D16 "names the log only when this start wrote it"; L1 "The message names no log"; L1.4)"""
        _, stderr = self.acquire_whose_lease_goes_before_launch()

        self.assertFalse(self.names_the_log(stderr), stderr)


class RunLeaseGoneBeforeLaunch(LeaseGoneBeforeLaunch):

    def test_exits_6_and_names_no_log__for_run_whose_lease_is_gone_before_launch(self):
        """`run` exits 6 and its message names no `emulator-slot-11.log` (L1 "`acquire` or `run` exits 6 | The message names no log"; D16; L1.5)"""
        status, stderr = self.run_whose_lease_goes_before_launch()

        self.assertEqual((6, False), (status, self.names_the_log(stderr)), stderr)


# MARK: - L1b · a launch that fails says the emulator was not launched (D16)

class LaunchFails(ExitSixPool):
    """The SDK's `emulator/emulator` is not there, so the launch cannot start a process."""

    def setUp(self):
        super().setUp()
        self.android.emulator_path.unlink()

    def test_exits_6__when_the_emulator_cannot_be_launched(self):
        """`acquire --kind android-emulator` exits 6 (L1b "Exit 6"; 010's D9; L1b.1)"""
        result = self.acquire_android(OWNER)

        self.assertEqual(6, result.returncode, result.stderr)

    def test_says_the_emulator_was_not_launched__when_the_emulator_cannot_be_launched(self):
        """the message says the emulator was not launched — there is no emulator output to read (L1b "The message says the emulator was not launched"; D16 "true for … a launch that failed"; L1b.2) (assumed Q1)"""
        result = self.acquire_android(OWNER)

        self.assertRegex(result.stderr, NOT_LAUNCHED)

    def test_names_the_log_only_if_it_exists__when_the_emulator_cannot_be_launched(self):
        """the message names `emulator-slot-11.log` only while that file exists (L1b "names the log only if it exists"; D16 "it names no file that does not exist"; L1b.3)"""
        result = self.acquire_android(OWNER)

        self.assertFalse(self.names_the_log(result.stderr) and not self.emulator_log().exists(), result.stderr)


# MARK: - L2 · an emulator that exited or never became usable is named by this start's log (D16)

class EmulatorExitsAtOnce(ExitSixPool):
    """The fake emulator prints its output and exits 132 as soon as it is started."""

    def setUp(self):
        super().setUp()
        self.android.exit_at_once(SANDBOXED_EXIT)

    def test_exits_6_naming_the_slots_log_which_exists__when_the_emulator_exits_at_once(self):
        """exit 6, the message carries the path of `emulator-slot-11.log`, and that file exists — the emulator ran, and its output says why it stopped (L2 "The message names the slot's log, which exists"; D16 "names the log only when this start wrote it"; L2.1)"""
        result = self.acquire_android(OWNER)

        self.assertEqual((6, True, True), (result.returncode, str(self.emulator_log()) in result.stderr,
                                           self.emulator_log().is_file()), result.stderr)

    def test_names_a_log_holding_this_starts_output__when_the_emulator_exits_at_once_beside_an_earlier_log(self):
        """with an earlier start's log there first, the log the message names holds this start's output and not the earlier one's (D16 "names the log only when this start wrote it"; L2 "names the slot's log"; L2.2)"""
        self.given_earlier_log()

        result = self.acquire_android(OWNER)

        self.assertIn(str(self.emulator_log()), result.stderr)
        self.assertEqual((True, False), (EMULATOR_SAID in self.log_text(), EARLIER_LOG_TEXT in self.log_text()))


class BootNeverCompletes(ExitSixPool):
    """`sys.boot_completed` answers `0` every time; the start limit is 1 s."""

    def setUp(self):
        super().setUp()
        self.given_start_limit(QUICK_START_LIMIT)
        self.android.set_answers(BOOT_COMPLETED, ["0"])

    def test_exits_6_naming_the_slots_log_which_exists__when_the_emulator_never_becomes_usable(self):
        """exit 6, the message carries the path of `emulator-slot-11.log`, and that file exists and holds this start's output (L2 "never became usable | The message names the slot's log, which exists"; D16; L2.3)"""
        result = self.acquire_android(OWNER)

        self.assertEqual((6, True, True), (result.returncode, str(self.emulator_log()) in result.stderr,
                                           EMULATOR_SAID in self.log_text()), result.stderr)


if __name__ == "__main__":
    unittest.main()
