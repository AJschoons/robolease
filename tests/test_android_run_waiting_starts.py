"""A run's waiting starts do not age (D20, with D8, D9, D12 and D16). Each time one start of a run
begins, every other lease of that run still `starting` whose own start has not begun is stamped
again, so a lease waiting behind two slow starts is not abandoned by another owner's command; and a
waiting lease the run no longer holds is never written back.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
with the fake SDK, set up by `tests/lease_harness.py`, on the real clock: `_ROBOLEASE_NOW` would pin
every stamp of the run to one value. D8's poll is 0.05 s through its seam; the start and `adb`
limits are 120 s, since a test holds a start on a block; the stop limits are short through theirs.
The pool: slot 1 `Example Sim 1`; slot 11 `Example_AVD_1` on console port 5600 behind adb server
5701; slot 12 `Example_AVD_2` on 5602 behind 5702; slot 13 `Example_AVD_3` on 5604 behind 5703; all
listed and free."""
import unittest

from tests.fake_android import BOOT_COMPLETED, START_SERVER
from tests.lease_harness import (
    AVD_1, AVD_2, OTHER_OWNER, SIM_NAME, SIM_SLOT, AndroidRunTestCase, android_row, both_streams, row, run_owner,
    sim, slot_entry,
)

AVD_3 = "Example_AVD_3"
# Seconds: a blocked start must outlast every step a test takes before it lets the start go.
BLOCKED_LIMIT = 120
# D12's 300 seconds, set short through its seam. The first start is let go once slot 13's grant is
# FIRST_START_LET_GO_AT seconds old, more than the age; the second start then blocks at its
# `start-server`, and the clock moves on SECOND_START_HELD_FOR seconds more, less than the age.
# Another owner's `acquire` then runs with the grant 12 s old (abandoned without D20's stamp) and
# slot 12's beginning, at 10 s or later, about 2 s old (kept with it).
SHORT_ABANDONED_AGE = 8
FIRST_START_LET_GO_AT = 10
SECOND_START_HELD_FOR = 2
# Neither 0 nor D9's 6, so the run's own status is told from the command's.
PROBE_STATUS = 7


def three_android_rows():
    """Slot 1 `Example Sim 1`; slots 11, 12 and 13, `Example_AVD_1` to `_3`, on console ports 5600,
    5602 and 5604 behind adb servers 5701, 5702 and 5703."""
    return [row(SIM_SLOT, SIM_NAME), android_row(11, AVD_1, 5600, 5701), android_row(12, AVD_2, 5602, 5702),
            android_row(13, AVD_3, 5604, 5703)]


class ThreeAndroidRows(AndroidRunTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec(three_android_rows())
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1, AVD_2, AVD_3)
        self.given_adb_limit(BLOCKED_LIMIT)
        self.given_start_limit(BLOCKED_LIMIT)

    def granted_at(self, slot):
        """The `acquired_at` of the run's lease on `slot`: the moment of the grant."""
        return [held["acquired_at"] for held in self.stored_run_leases() if held["slot"] == slot][0]

    def slot_13_in_status(self):
        """Slot 13's (`state`, `owner`) in `status --json`."""
        result, report = self.status_json()
        self.assertIsNotNone(report, both_streams(result))
        entry = slot_entry(report, 13)
        return entry["state"], entry["owner"]


# MARK: - R12 · a lease waiting behind two starts is stamped again at each, and is not abandoned (D20, D12)

class WaitingThroughTwoStarts(ThreeAndroidRows):
    """D12's age set to 8 s through its seam. `run --kind android-emulator --devices 3 -- probe
    --exit 7` was held in slot 11's boot poll until slot 13's grant was 10 s old, then let go; slot
    12's start is now blocked at its `adb -P 5702 start-server`, and the grant is 12 s old."""

    def setUp(self):
        super().setUp()
        self.given_start_abandoned_age(SHORT_ABANDONED_AGE)
        self.android.block(BOOT_COMPLETED)
        self.process = self.start_run_android("--devices", "3", "--",
                                              *self.probe.command("--exit", str(PROBE_STATUS)))
        self.wait_until_sdk_blocked(BOOT_COMPLETED, self.process)
        granted_at = self.granted_at(13)
        self.wait_for_clock(granted_at + FIRST_START_LET_GO_AT)
        self.android.block(START_SERVER)
        self.android.release_block(BOOT_COMPLETED)
        self.wait_until_sdk_blocked(START_SERVER, self.process)
        self.wait_for_clock(granted_at + FIRST_START_LET_GO_AT + SECOND_START_HELD_FOR)


class AnotherOwnersAcquireDuringTheSecondStart(WaitingThroughTwoStarts):

    def test_keeps_slot_13_starting_for_the_run__when_another_owners_acquire_runs_after_two_starts_have_begun(self):
        """slot 13's `starting_at` was stamped again when slot 12's start began, so another owner's `acquire` (which removes abandoned starts) leaves it to the run (D20 "every other lease of that run that is still `starting` and whose own start has not begun is stamped again, `starting_at` set to now"; D12 "more than 300 seconds old is abandoned"; U3 "the store then holds slot 13's lease, `starting`, with the run's owner") (assumed Q12)"""
        theirs = self.acquire(OTHER_OWNER)

        self.assertEqual(0, theirs.returncode, both_streams(theirs))
        self.assertEqual([(run_owner(self.process.pid), "starting")],
                         [(held["owner"], held["state"]) for held in self.stored_leases() if held["slot"] == 13])


class SecondStartLetGoAfterAnotherOwnersAcquire(WaitingThroughTwoStarts):
    """As `WaitingThroughTwoStarts`, and `session-def`'s bare `acquire` has run and exited 0."""

    def setUp(self):
        super().setUp()
        theirs = self.acquire(OTHER_OWNER)
        self.assertEqual(0, theirs.returncode, both_streams(theirs))

    def test_runs_the_command_with_three_serials_and_exits_7__when_the_second_start_is_let_go_after_another_owners_acquire(self):
        """the run starts its third lease and runs its command with all three devices, so a third emulator is not lost to a slow first start (D20 "a waiting lease is never more than one start older than its stamp"; D16 "`ROBOLEASE_SERIALS` … comma-joined in slot order"; U3 "the probe runs and sees three serials in `ROBOLEASE_SERIALS`; the exit status is the probe's") (assumed Q12)"""
        self.android.release_block(START_SERVER)

        status = self.wait_for_exit(self.process)

        self.assertEqual(PROBE_STATUS, status, self.output_of(self.process)[1])
        self.assertEqual({"ROBOLEASE_SERIALS": "emulator-5600,emulator-5602,emulator-5604"},
                         self.probe.variables("ROBOLEASE_SERIALS"))


# MARK: - R13 · a waiting lease the run no longer holds is never written back (D20, D9)

class ForceReleaseWhileSlot13Waits(ThreeAndroidRows):
    """`run --kind android-emulator --devices 3 -- probe` is blocked at slot 11's `adb -P 5701
    start-server`, its first start; `robolease-admin release --force --slot 13` has then exited 0,
    taking slot 13's lease while it waited its turn. D12's age is 300 s, unchanged.

    Declared guard: killed by a change that writes a stamp for a lease no longer in the store:
    that change puts slot 13's lease back when slot 12's start begins, the run
    starts slot 13 and runs its command, and the exit-6 test reddens."""

    def setUp(self):
        super().setUp()
        self.android.block(START_SERVER)
        self.process = self.start_run_android("--devices", "3", "--", *self.probe.command())
        self.wait_until_sdk_blocked(START_SERVER, self.process)
        forced = self.force_release(13)
        self.assertEqual(0, forced.returncode, both_streams(forced))

    def test_exits_6_and_never_starts_the_command__when_slot_13_was_force_released_while_it_waited(self):
        """a lease the run no longer holds is not written back, so its start fails and the command never runs without it; declared guard, killed by a change that writes a stamp for a lease no longer in the store (D20 "only while it is still in the store as this run granted it. A lease the run no longer holds is never written back"; D9 "its lease is no longer `starting` in the store … (a force release took it) … exits 6"; U3 "the run exits 6, the probe never started")"""
        self.android.release_block(START_SERVER)

        status = self.wait_for_exit(self.process)

        self.assertEqual((6, False), (status, self.probe.has_started()), self.output_of(self.process)[1])

    def test_ends_every_emulator_the_run_started__when_slot_13_was_force_released_while_it_waited(self):
        """no emulator outlives the failed run, since one left running holds 6 to 8 GB and blocks its slot's next start; declared guard of D20's check (D16 "one failed start stops every emulator the run started"; D11 "An emulator lives as long as its lease"; U3 "every emulator the run started has ended") (assumed Q14)"""
        self.android.release_block(START_SERVER)
        self.wait_for_exit(self.process)

        launched = self.android.launched_pids()
        self.assertNotEqual([], launched)
        self.assertEqual([], [pid for pid in launched if not self.has_ended(pid)])

    def test_status_shows_no_lease_on_slot_13__after_the_force_release_while_the_first_start_is_blocked(self):
        """the force release took slot 13's waiting lease and the run, still in its first start, has not put it back; declared guard of D20's check (D19 "`release --force` work[s] on an Android slot by D11"; D20 "A lease the run no longer holds is never written back"; U3 "`status --json` read after the force release … shows no lease on slot 13")"""
        self.assertEqual(("free", None), self.slot_13_in_status())

    def test_status_shows_no_lease_on_slot_13__after_the_run_has_exited(self):
        """nothing the run did after the force release left a lease on slot 13; declared guard of D20's check (D20 "A lease the run no longer holds is never written back"; D16 "removes its leases"; U3 "and again after the run has exited, shows no lease on slot 13")"""
        self.android.release_block(START_SERVER)
        self.wait_for_exit(self.process)

        self.assertEqual(("free", None), self.slot_13_in_status())


if __name__ == "__main__":
    unittest.main()
