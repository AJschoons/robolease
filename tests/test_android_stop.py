"""Stop on `release` (D10): for a lease that reached `held`, `adb -P <S> -s <serial> emu avd
snapshot save default_boot`, then `emu kill`, a wait for the recorded pid to end, then `adb -P <S>
kill-server`; the lease is gone and the slot free; the lock is not held across it (D17). And
`release --no-shutdown` refused when any lease the call would give back is Android (D11's
`release` part), the store and the emulator as they were.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_android import ADB_SAID, EMU_KILL, KILL_SERVER, SNAPSHOT_SAVE
from tests.lease_harness import (
    ANDROID_SLOT, CLOCK, OWNER, SERIAL, SIM_NAME, THIRD_OWNER, AndroidTestCase, both_streams,
    calls_in_short, device_id, lease, slot_entry,
)


class StopPool(AndroidTestCase):
    """The Formats pool, now = CLOCK; `session-abc` holds slot 11, its emulator running on 5600
    behind server 5701."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        self.mine, self.pid = self.given_held_android_lease(OWNER)
        self.given_store(self.mine)


# MARK: - R9 · release saves the snapshot, ends the emulator, then ends the slot's adb server (D10)

class ReleaseStops(StopPool):

    def test_saves_the_snapshot_then_kills_the_emulator_then_the_server__for_release(self):
        """the stop's adb calls are exactly `emu avd snapshot save default_boot` and `emu kill` on `-P 5701 -s emulator-5600`, then `kill-server` on `-P 5701` — a plain `emu kill` skipped the save in 5 of 11 stops (D10; U1 "the calls are `emu avd snapshot save default_boot`, then `emu kill`, both with `-P 5701 -s emulator-5600`, then `kill-server` with `-P 5701`")"""
        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([(SNAPSHOT_SAVE, "5701", SERIAL), (EMU_KILL, "5701", SERIAL), (KILL_SERVER, "5701", None)],
                         calls_in_short(self.android.adb_calls()))

    def test_ends_the_emulator_by_emu_kill__for_release(self):
        """the emulator has ended when `release` exits, by the `emu kill` and not by a signal — an emulator left running holds 6 to 8 GB, one signalled straight away may not finish its save (D10 "then `emu kill`, then a wait of up to 60 seconds for the recorded pid to end, then `SIGKILL` to that pid if it has not"; U1 "the emulator process has ended")"""
        self.release(OWNER)

        self.assertEqual((False, EMU_KILL), (self.android.is_running(self.pid), self.android.ended_by(self.pid)))

    def test_removes_the_lease_and_exits_0__for_release(self):
        """the lease is gone from the store (U1 "the lease is gone")"""
        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, self.stored_leases()), result.stderr)

    def test_shows_slot_11_free__after_release(self):
        """slot 11 is free again for the next request (U1 "slot 11 is `free`")"""
        self.release(OWNER)

        _, status = self.status_json()

        self.assertEqual("free", slot_entry(status, ANDROID_SLOT)["state"])

    def test_prints_nothing_the_fake_adb_printed__for_release(self):
        """`release` echoes nothing `adb` printed (D18 "Nothing the emulator or `adb` printed is echoed"; U1 "nothing the fake `adb` printed appears in any output")"""
        result = self.release(OWNER)

        self.assertNotIn(ADB_SAID, both_streams(result))

    def test_shuts_the_simulator_down_and_stops_the_emulator__for_an_owner_holding_both(self):
        """an owner holding slot 1 and slot 11 gives both back: one `simctl shutdown <1>` and the emulator's stop, both leases gone — each lease ends by its own kind's stop (D10; D11 "Every path that ends an Android lease stops its emulator"; Hotspots "`cli.shut_down_in_turn` … calls `ios_simulator.shut_down` for every lease")"""
        self.given_store(lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK), self.mine)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([device_id(1)], [SNAPSHOT_SAVE, EMU_KILL, KILL_SERVER], []),
                         (self.shutdowns(), [call["operation"] for call in self.android.adb_calls()],
                          self.stored_leases()))


class StopOutsideTheLock(StopPool):
    """`release` waits on the fake's `snapshot save`."""

    def setUp(self):
        super().setUp()
        self.android.block(SNAPSHOT_SAVE)
        self.releasing = self.start_release(OWNER)
        self.wait_until_sdk_blocked(SNAPSHOT_SAVE, self.releasing)

    def test_shows_slot_11_releasing_with_its_serial_and_port__while_the_save_is_blocked(self):
        """during the stop `status --json` shows slot 11 `releasing`, still on `emulator-5600` and 5701 — no one is granted a device mid-save (U1 "While the fake blocks the save, `status --json` shows slot 11 `releasing`"; D14 "null unless the slot's lease is `held` or `releasing`")"""
        _, status = self.status_json()

        entry = slot_entry(status, ANDROID_SLOT)
        self.assertEqual(("releasing", SERIAL, 5701), (entry["state"], entry["serial"], entry["adb_server_port"]))

    def test_leaves_the_stores_lock_free__while_the_save_is_blocked(self):
        """the lock can be taken at once during the stop (D17 "The lock is never held across a start, a stop or a listing")"""
        self.assertTrue(self.lock_is_free())


# MARK: - R10 · release --no-shutdown is refused when the call would give back an Android lease (D11)

class NoShutdownRefused(StopPool):

    def test_exits_2_naming_the_flag_and_the_kind__for_release_no_shutdown_with_slot_11_held(self):
        """exit 2, and standard error carries `--no-shutdown` and `android-emulator` — leaving an emulator running with no lease blocks its slot's next start (D11 "refused for an emulator, exit 2 with the flag and the kind named on standard error"; U1 "exit 2, standard error carries `--no-shutdown` and `android-emulator`")"""
        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual([], [fact for fact in ("--no-shutdown", "android-emulator") if fact not in result.stderr])

    def test_leaves_the_lease_held_and_the_emulator_running_with_no_adb_call__for_release_no_shutdown(self):
        """the store is not rewritten, the emulator still runs and `adb` is never called — the refusal must come before any lease is marked (D11 "the store unchanged"; U1 "no `adb` call is recorded, and the lease is stored as it was, `held`, its emulator still running"; Hotspots "`mark_given_back` … removes a lease outright under `--no-shutdown`")"""
        before = self.store_snapshot()

        self.release(OWNER, "--no-shutdown")

        self.assertEqual(before, self.store_snapshot())
        self.assertEqual(([], True), (self.android.adb_calls(), self.android.is_running(self.pid)))

    def test_exits_2_with_both_leases_as_they_were_and_no_shutdown__for_an_owner_also_holding_a_simulator(self):
        """an owner holding slot 1 as well is refused whole: exit 2, the store not rewritten, no `simctl shutdown` (D11 "on `release` when any lease the call would give back is Android"; U1 "The same call by an owner holding a simulator lease as well: exit 2, both leases as they were, no `simctl shutdown` call")"""
        self.given_store(lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK), self.mine)
        before = self.store_snapshot()

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual((before, [], []), (self.store_snapshot(), self.shutdowns(), self.android.adb_calls()))

    def test_gives_back_the_simulator_lease_without_a_shutdown__for_an_owner_holding_only_a_simulator(self):
        """an owner with no Android lease gets the simulator `--no-shutdown`: exit 0, its lease gone, no shutdown, nothing of the emulator touched (D11; U1 "An owner holding only a simulator lease: as at the base")"""
        theirs = lease(1, SIM_NAME, 1, owner=THIRD_OWNER, clock=CLOCK)
        self.given_store(theirs, self.mine)

        result = self.release(THIRD_OWNER, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine], [], []), (self.stored_leases(), self.shutdowns(), self.android.adb_calls()))

    def test_gives_back_slot_1_without_a_shutdown_and_keeps_slot_11__for_release_slot_1_no_shutdown(self):
        """`--slot 1` gives back only the simulator lease, so the call is a simulator release: exit 0, slot 1 gone without a shutdown, slot 11 held and its emulator running (D11 "on `release` when any lease the call would give back is Android")"""
        self.given_store(lease(1, SIM_NAME, 1, owner=OWNER, clock=CLOCK), self.mine)

        result = self.release(OWNER, "--slot", "1", "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([self.mine], [], [], True),
                         (self.stored_leases(), self.shutdowns(), self.android.adb_calls(),
                          self.android.is_running(self.pid)))


if __name__ == "__main__":
    unittest.main()
