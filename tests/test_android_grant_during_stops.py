"""A granted emulator lease does not age while its own command finishes other owners' abandoned
releases (D8, D12, D20). The command that is granted a `starting` lease
stops the abandoned leases its pass reaped before its own start begins; each stop it finishes
stamps the lease again, so the lease is never more than one stop older than its stamp.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK, set up
by `tests/lease_harness.py`, on the real clock: `_ROBOLEASE_NOW` would pin every stamp to one
value. The pool: slot 1 `Example Sim 1`; slot 11 `Example_AVD_1` on console port 5600 behind adb
server 5701; slot 12 `Example_AVD_2` on 5602 behind 5702; slot 13 `Example_AVD_3` on 5604 behind
5703; all listed."""
import time
import unittest

from tests.lease_harness import (
    AVD_1, AVD_2, OTHER_OWNER, OWNER, SIM_NAME, SIM_SLOT, AndroidTestCase, android_lease, android_row,
    emulator_record, now, row, sim, time_limit,
)

AVD_3 = "Example_AVD_3"
# D12's 300 seconds, set short through its seam.
SHORT_ABANDONED_AGE = 12
# D10's wait for an emulator to end after `emu kill`, set through its seam; the fake emulators
# ignore `emu kill`, so each abandoned stop lasts about this long before its `SIGKILL`.
STOP_SECONDS = 11
# Seconds after the grant: during the second stop, past the age from the grant, within it from
# the first stop's end.
STATUS_AT = 17
BLOCKED_LIMIT = 120
# Seconds between reads of the store while the grant is awaited.
POLL_SECONDS = 0.02


class GrantedWhileTwoAbandonedLeasesAreStopped(AndroidTestCase):
    """Slots 11 and 12 hold `session-def`'s leases, past their time limit, emulators alive and
    ignoring `emu kill`. `session-abc`'s `acquire --kind android-emulator` reaps both, is granted
    slot 13 `starting`, and stops the two before its own start; a `status --json` runs 17 s after
    the grant, while the second stop is under way."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(SIM_SLOT, SIM_NAME), android_row(11, AVD_1, 5600, 5701),
                         android_row(12, AVD_2, 5602, 5702), android_row(13, AVD_3, 5604, 5703)])
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1, AVD_2, AVD_3)
        self.given_adb_limit(BLOCKED_LIMIT)
        self.given_start_limit(BLOCKED_LIMIT)
        self.given_start_abandoned_age(SHORT_ABANDONED_AGE)
        self.given_stop_exit_wait(STOP_SECONDS)
        self.first = self.given_running_emulator(AVD_1, 5600, 5701)
        self.second = self.given_running_emulator(AVD_2, 5602, 5702)
        self.android.emu_kill_leaves_running()
        expired = dict(evidence=time_limit(60), renewed_at=now() - 3600, acquired_at=now() - 3600)
        self.given_store(android_lease(11, AVD_1, 5600, 5701, owner=OTHER_OWNER,
                                       emulator=emulator_record(self.first), **expired),
                         android_lease(12, AVD_2, 5602, 5702, owner=OTHER_OWNER,
                                       emulator=emulator_record(self.second), **expired))
        self.process = self.start_acquire_android(OWNER)
        self.granted_at = self.wait_for_grant()
        self.wait_for_clock(self.granted_at + STATUS_AT)
        # The second stop is under way: the first abandoned emulator has ended, the second has not.
        self.assertEqual((True, False, None), (self.has_ended(self.first), self.has_ended(self.second),
                                               self.process.poll()))
        self.status_json()

    def wait_for_grant(self):
        """The `acquired_at` of `session-abc`'s lease, once the store holds it."""
        while True:
            mine = [held for held in self.stored_leases() if held["owner"] == OWNER]
            if mine:
                return mine[0]["acquired_at"]
            self.assertIsNone(self.process.poll(), both_streams_of(self))
            time.sleep(POLL_SECONDS)

    def test_keeps_slot_13_starting_for_session_abc__when_status_runs_during_the_second_abandoned_stop(self):
        """the first stop stamped the granted lease again, so `status` (which removes abandoned starts) leaves it to its live owner (D12 "A start nobody finishes"; D20 "a waiting lease is never more than one start older than its stamp")"""
        self.assertEqual([(13, "starting")],
                         [(held["slot"], held["state"]) for held in self.stored_leases() if held["owner"] == OWNER])

    def test_grants_slot_13_held__when_status_ran_during_the_second_abandoned_stop(self):
        """the owner's own start finds its lease and finishes, so a live `acquire` is not turned into exit 6 by another command (D8 "the lease becomes `held` and is printed"; D9 exit 6 is "a device that did not start")"""
        status = self.wait_for_exit(self.process)

        self.assertEqual(0, status, self.output_of(self.process)[1])
        self.assertEqual([(13, "held")],
                         [(held["slot"], held["state"]) for held in self.stored_leases() if held["owner"] == OWNER])


def both_streams_of(case):
    return "acquire exited before its grant was stored: %r" % (case.output_of(case.process),)


if __name__ == "__main__":
    unittest.main()
