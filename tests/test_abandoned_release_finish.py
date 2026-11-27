"""An abandoned release is finished by the next finishing command (P3, P5, P7, P8): a lease
`releasing` for more than 120 seconds found by `acquire`, `run`, `release`,
`robolease-admin release --force` or `robolease-admin reap` has the device it records shut down
once and is then removed, as the `release` that died would have done. A failed or timed-out
shutdown still ends in the removal; `--no-shutdown` governs only the caller's own leases; with no
pool known the device is the one the lease records.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, THIRD_OWNER, LeaseTestCase, both_streams, device_id, lease,
    pid_evidence, row, sim, slot_entry,
)

SHUTDOWN_WAIT = 30
ABANDONED = 121


def releasing_since(slot, n, seconds, owner=OTHER_OWNER):
    """`owner`'s lease on slot `slot`, device `<n>`, marked `releasing` `seconds` before CLOCK."""
    return lease(slot, "Example Sim %d" % slot, n, owner=owner, state="releasing", releasing_at=CLOCK - seconds,
                 clock=CLOCK)


class AbandonedPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and booted. `session-def`'s release of slot 2
    was marked 121 seconds before CLOCK and never finished; slot 1 is free unless a test gives it to
    `session-abc`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.abandoned = releasing_since(2, 2, ABANDONED)
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.given_store(self.abandoned)

    def leases_on(self, slot):
        return [entry for entry in self.stored_leases() if entry.get("slot") == slot]


# MARK: - R1 · abandoned means `releasing` for more than 120 seconds (Ex. 1; P3; 001's D13)

class TheLimit(AbandonedPool):

    def test_keeps_the_lease_and_records_no_shutdown__for_reap_at_120_seconds_releasing(self):
        """a release 120 s old is still in progress: kept, nothing shut down — a slow release would have its device stopped under it twice (Ex. 1 "with a lease `releasing` for 120 seconds keeps it and records no `shutdown`")"""
        seeded = releasing_since(2, 2, 120)
        self.given_store(seeded)

        result = self.reap()

        self.assertEqual((0, [seeded], []), (result.returncode, self.stored_leases(), self.shutdowns()), result.stderr)

    def test_shuts_its_device_down_once_and_frees_the_slot__for_reap_at_121_seconds_releasing(self):
        """a release 121 s old is finished: `<2>` shut down once, the slot's lease gone — the device a cut-short release left booted would stay booted (Ex. 1 "At 121 seconds it records one `shutdown` for the lease's device and the store comes to hold no lease for that slot")"""
        result = self.reap()

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.leases_on(2)),
                         result.stderr)


# MARK: - R2 · every finishing command finishes it, and shuts each device down once (Ex. 2; P3; ask A1)

class EveryFinishingCommand(AbandonedPool):

    def test_holds_slot_1_and_finishes_slot_2__for_acquire(self):
        """a third owner's `acquire` is granted slot 1 and shuts `<2>` down once, slot 2's lease gone — the first session to start after a cut-short release must finish it (Ex. 2 "Each ends with one `shutdown` recorded for slot 2's device and no lease on slot 2; the `acquire` holds slot 1")"""
        result = self.acquire(THIRD_OWNER)

        held = self.stored_lease_of(THIRD_OWNER)
        self.assertEqual((0, 1, [device_id(2)], []),
                         (result.returncode, None if held is None else held.get("slot"), self.shutdowns(),
                          self.leases_on(2)), result.stderr)

    def test_shuts_down_slot_2s_device_and_its_own_once_each__for_run(self):
        """`run` runs its command on slot 1 and shuts `<1>` and `<2>` down once each, leaving no lease — two shutdowns of one device, or none of the abandoned one, would show here (Ex. 2 "`run -- true`" … "shuts each device down once") (assumed Q1)"""
        command, marker = self.given_never_started_command("ran")

        result = self.robolease_run("--", *command)

        self.assertEqual((0, True, [device_id(1), device_id(2)], []),
                         (result.returncode, marker.exists(), sorted(self.shutdowns()), self.stored_leases()),
                         result.stderr)

    def test_shuts_slot_2s_device_down_once_and_removes_its_lease__for_reap(self):
        """`robolease-admin reap` shuts `<2>` down once and leaves no lease — reap is the maintainer's way to clear a stuck slot (Ex. 2; ask A1 "`robolease-admin reap`")"""
        result = self.reap()

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)

    def test_shuts_down_slot_2s_device_and_its_own_once_each__for_release(self):
        """`session-abc`'s `release` gives back `<1>` and finishes `<2>`, each shut down once, no lease left — a release must neither skip the abandoned device nor take it for its own (Ex. 2 "Slot 1 held by `session-abc`: `release --owner session-abc`"; hotspot "its own marked leases … must never be taken for abandoned") (assumed Q1)"""
        self.given_store(self.mine, self.abandoned)

        result = self.release(OWNER)

        self.assertEqual((0, [device_id(1), device_id(2)], []),
                         (result.returncode, sorted(self.shutdowns()), self.stored_leases()), result.stderr)

    def test_shuts_down_slot_2s_device_and_slot_1s_once_each__for_force_release_of_slot_1(self):
        """`release --force --slot 1` takes slot 1 back and finishes slot 2's release, each device shut down once, no lease left (Ex. 2 "`robolease-admin release --force --slot 1`"; Landmines "a forced slot's own abandoned lease never reaches P3") (assumed Q1)"""
        self.given_store(self.mine, self.abandoned)

        result = self.force_release(1)

        self.assertEqual((0, [device_id(1), device_id(2)], []),
                         (result.returncode, sorted(self.shutdowns()), self.stored_leases()), result.stderr)


# MARK: - R6 · nothing reported changes shape (Ex. 6; P5)

class TheReport(AbandonedPool):

    def test_shows_slot_2_free__for_status_after_reap_finished_its_abandoned_release(self):
        """after `reap` finished it, `status --json` shows slot 2 `free` — a slot still shown taken would send sessions elsewhere (Ex. 6 "A `status --json` after it shows the slot `free`")"""
        self.reap()

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("free", (slot_entry(status, 2) or {}).get("state"), status)


# MARK: - R9 · a shutdown that fails or times out still ends in the removal (Ex. 10; P3)

class AFailedShutdown(AbandonedPool):

    def test_exits_0_and_removes_the_lease__for_reap_when_the_shutdown_fails(self):
        """a `simctl shutdown <2>` that exits 1 still ends in exit 0 and no lease on slot 2 — a failed shutdown would keep the slot stuck for good (Ex. 10; P3 "A shutdown that fails or times out still ends in the removal, as `release`'s does")"""
        self.fake.set_exit("shutdown", 1)

        result = self.reap()

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.leases_on(2)),
                         result.stderr)

    def test_exits_0_and_removes_the_lease__for_reap_when_the_shutdown_outlasts_its_limit(self):
        """a shutdown still running at its 1 s limit is left behind: exit 0, no lease on slot 2 — a hung `simctl` would hang every finishing command (Ex. 10 "under a short `_ROBOLEASE_SHUTDOWN_TIMEOUT`: exit 0 … and the lease is removed")"""
        self.given_shutdown_limit(1)
        self.fake.block("shutdown")
        self.addCleanup(self.fake.release_block, "shutdown")

        process = self.start_admin("reap", "--spec", str(self.spec_path))
        code = self.wait_for_exit(process, timeout=SHUTDOWN_WAIT)

        self.assertEqual((0, [device_id(2)], []), (code, self.shutdowns(), self.leases_on(2)))


# MARK: - R10 · `--no-shutdown` governs the caller's own leases only (Ex. 11; P7, P8)

class NoShutdownFlag(AbandonedPool):

    def test_shuts_down_only_slot_2s_device__for_release_no_shutdown_with_slot_2_abandoned(self):
        """`release --no-shutdown` leaves `<1>` up but still finishes `<2>`, and no lease is left — the flag is about the caller's devices, not one a dead release left booted (Ex. 11 "no `shutdown` for slot 1's device, one for slot 2's"; P7)"""
        self.given_store(self.mine, self.abandoned)

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)

    def test_reaps_the_gone_owners_lease_after_one_fetch_and_shuts_nothing_down__for_release_no_shutdown(self):
        """with slot 2 held by a gone pid and the cache 301 s old, `release --no-shutdown` fetches once, reaps slot 2 and shuts nothing down — the flag skips no part of the tidy (Ex. 11 "slot 2's lease is reaped, a `list` call is recorded, and no `shutdown` is"; P8) (assumed Q4)"""
        self.given_store(self.mine, lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID),
                                          clock=CLOCK))
        self.given_cache([sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted")],
                         fetched_at=CLOCK - 301)

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual((0, [], 1, []),
                         (result.returncode, self.stored_leases(), self.list_calls(), self.shutdowns()), result.stderr)

    def test_shuts_down_only_slot_2s_device__for_force_release_no_shutdown_of_slot_1_with_slot_2_abandoned(self):
        """`release --force --slot 1 --no-shutdown` leaves `<1>` up but still finishes `<2>`, and no lease is left — the flag spares the forced slot's device, not one a dead release left booted (P7 "`--no-shutdown` governs only the caller's own leases")"""
        self.given_store(self.mine, self.abandoned)

        result = self.force_release(1, "--no-shutdown")

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.stored_leases()),
                         result.stderr)


# MARK: - R11 · with no pool known, the device is the one the lease records (Ex. 12; P3)

class NoPoolKnown(AbandonedPool):

    def test_shuts_down_the_device_the_lease_records_and_removes_it__for_release_with_no_spec(self):
        """with no spec file, a third owner's `release` still shuts down `<2>`, the device the abandoned lease records, and removes the lease — no spec must not leave a cut-short release's device booted (Ex. 12; P3 "With no pool known … the device is the one the lease records")"""
        self.spec_path.unlink()

        result = self.release(THIRD_OWNER)

        self.assertEqual((0, [device_id(2)], []), (result.returncode, self.shutdowns(), self.stored_leases()),
                         both_streams(result))


if __name__ == "__main__":
    unittest.main()
