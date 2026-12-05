"""An AVD home that exists and cannot be read is an unknown listing (011's D9; U3 rule L9): with an
Android lease held, `status` and `robolease-admin reap` do not reap it as `vanished`, the Android
slots read `missing`, and an Android request exits 4. As at the base for a failed `emulator
-list-avds` (010's D6): an unknown listing is not a listing without the device.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`, with
the fake `xcrun`, the fake `ps` and the fake SDK, set up by `tests/lease_harness.py`. Now is the clock
seam, `CLOCK`. The pool is slot 1 `Example Sim 1`, slot 11 `Example_AVD_1` on console port 5600
behind adb server 5701, and slot 12 `Example_AVD_2` on 5602 behind 5702; `session-abc` holds slot 11,
its emulator running; then the AVD home, holding both AVDs, is made mode 000 (restored at cleanup)."""
import unittest

from tests.fake_android import EMU_KILL
from tests.lease_harness import (
    ANDROID_KIND, AVD_1, AVD_2, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, AndroidTestCase, both_streams, sim,
    two_android_rows,
)

VANISHED = "vanished"
ANDROID_SLOTS = (11, 12)


class UnreadableAvdHomeWithALease(AndroidTestCase):
    """Slot 11 leased to `session-abc`, its emulator `self.pid` running; the AVD home unreadable."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec(two_android_rows())
        self.given_devices(sim(SIM_NAME, 1))
        self.given_avds(AVD_1, AVD_2)
        held, self.pid = self.given_held_android_lease(owner=OWNER)
        self.given_store(held)
        self.given_unreadable_avd_home()

    def held_and_running(self):
        """(how many leases `session-abc` holds, whether its emulator runs)."""
        return len(self.stored_leases_of(OWNER)), self.android.is_running(self.pid)


# MARK: - L9 · an unreadable AVD home reaps nothing and leaves the Android slots `missing` (D9)

class StatusOnAnUnreadableAvdHome(UnreadableAvdHomeWithALease):

    def test_reaps_nothing_and_keeps_the_lease__for_status_json(self):
        """`status --json` reports nothing reaped and `session-abc` still holds slot 11 — reaping it as `vanished` would drop the record of a running emulator (L9 "The lease is not reaped as `vanished`"; D9 "one that exists and cannot be read is an unknown listing, as a failed `-list-avds` is at the base"; L9.1)"""
        _, status = self.status_json()

        self.assertEqual(([], 1), (status["reaped"], len(self.stored_leases_of(OWNER))))

    def test_shows_slots_11_and_12_missing__for_status_json(self):
        """slots 11 and 12 both read `missing` — no AVD is known to be there (L9 "the Android slots are `missing`"; `AGENTS.md` "one that cannot be read leaves every Android slot `missing`"; L9.2) (assumed Q9)"""
        _, status = self.status_json()

        states = [entry["state"] for entry in status["slots"] if entry["slot"] in ANDROID_SLOTS]
        self.assertEqual(["missing", "missing"], states)


class ReapOnAnUnreadableAvdHome(UnreadableAvdHomeWithALease):

    def test_keeps_the_lease_and_its_emulator_and_prints_no_vanished__for_reap(self):
        """`robolease-admin reap` leaves the lease stored and the emulator running, sends no `emu kill`, and prints no `vanished` (L9 "`reap` | The lease is not reaped as `vanished`"; D9; L9.4)"""
        result = self.reap()

        self.assertEqual((1, True, []), self.held_and_running() + (self.android.adb_calls(EMU_KILL),))
        self.assertNotIn(VANISHED, both_streams(result))


class AndroidRequestOnAnUnreadableAvdHome(UnreadableAvdHomeWithALease):

    def test_exits_4_and_starts_no_emulator__for_acquire_kind_android_emulator(self):
        """`session-def`'s `acquire --kind android-emulator` exits 4 and starts no emulator — the pool is unknown, not busy, and slot 12's AVD cannot be shown to exist (L9 "an Android request exits 4"; 010's D6; L9.5)"""
        result = self.acquire(OTHER_OWNER, "--kind", ANDROID_KIND)

        self.assertEqual((4, []), (result.returncode, self.android.emulator_starts()), result.stderr)


if __name__ == "__main__":
    unittest.main()
