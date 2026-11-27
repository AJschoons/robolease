"""Reaping inside `status`, `acquire` and `release`: a lease whose device has vanished, whose
owner is provably gone, or whose time limit has passed is dropped, for the first reason that
applies, and never shuts its device down. A release abandoned for more than 120 seconds is left
by `status` (004-polish P4) for a finishing command to finish; `tests/test_abandoned_release_*`
cover the finishing.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Time is the clock seam, `CLOCK`, never the real clock."""
import os
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, RESTARTED, STARTED, THIRD_OWNER, UNSIGNALLABLE_PID,
    LeaseTestCase, device_id, lease, pid_evidence, reaped_by_slot, row, sim, slot_entry, time_limit,
)


class ReapingPool(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, all listed, now = CLOCK. A test seeds the one lease it is about
    on slot 1, held by `session-def`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3))

    def held(self, n=1, **fields):
        """`session-def`'s lease on slot `n`, device <n>, acquired and renewed a minute ago."""
        fields.setdefault("clock", CLOCK)
        return lease(n, "Example Sim %d" % n, n, owner=OTHER_OWNER, **fields)

    def assertKept(self, seeded):
        """status --json drops nothing and the lease is still stored, unchanged."""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual([seeded], self.stored_leases())

    def assertDropped(self, reason):
        """status --json reports slot 1's lease reaped for `reason`, and the store no longer has it."""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": reason}], status["reaped"])
        self.assertEqual([], self.stored_leases())


# MARK: - R20 · vanished: the pool is known and the lease's device id matches no row (RP1, RP2; R17)

class Vanished(ReapingPool):

    def test_drops_the_lease_as_vanished__when_its_device_is_not_listed(self):
        """a lease on a device the listing no longer has is dropped as `vanished` — the slot would stay held by a simulator that is gone (RP1)"""
        self.given_store(lease(1, "Example Sim 1", 9, owner=OTHER_OWNER, clock=CLOCK))

        self.assertDropped("vanished")

    def test_drops_the_lease_as_vanished__when_its_device_is_listed_but_unavailable(self):
        """a listed but unavailable device matches no row, so its lease is `vanished` — Formats makes availability part of the match"""
        self.given_devices(sim("Example Sim 1", 1, available=False), sim("Example Sim 2", 2),
                           sim("Example Sim 3", 3))
        self.given_store(self.held())

        self.assertDropped("vanished")

    def test_shows_the_slot_free_on_its_new_device__when_a_vanished_lease_named_it(self):
        """slot 1 re-matched to <5> after <1> vanished reads free on <5> — the lease's slot number does not keep a vanished lease alive (Q24)"""
        self.given_devices(sim("Example Sim 1", 5), sim("Example Sim 2", 2), sim("Example Sim 3", 3))
        self.given_store(self.held())

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "vanished"}], status["reaped"])
        self.assertEqual(("free", device_id(5)),
                         (slot_entry(status, 1).get("state"), slot_entry(status, 1).get("device_id")))

    def test_keeps_the_lease__when_its_device_matches_a_row_other_than_its_slot(self):
        """a lease whose device now matches another row is not vanished — after a spec edit a held simulator would be handed to a second owner (R17; Q24)"""
        self.given_spec([row(1, "Example Sim 9"), row(3, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        seeded = self.held()
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease_and_exits_4__when_the_listing_fails(self):
        """with the pool unknown nothing is dropped as vanished — a failed `simctl` would free every slot in use (RP2)"""
        self.fake.set_exit("list", 1)
        seeded = self.held()
        self.given_store(seeded)

        result, status = self.status_json()

        self.assertEqual(4, result.returncode)
        self.assertEqual([], status["reaped"])
        self.assertEqual([seeded], self.stored_leases())


# MARK: - R21 · owner gone: no such process, or a readable start time that differs (D21; RP3, RP4, RP10, RP11)

class OwnerGone(ReapingPool):

    def test_drops_the_lease_as_owner_gone__when_no_process_has_its_pid(self):
        """pid 999999 does not exist, so its lease is dropped as `owner-gone` — a crashed session would hold its device for good (RP3)"""
        self.given_store(self.held(evidence=pid_evidence(GONE_PID)))

        self.assertDropped("owner-gone")

    def test_keeps_the_lease__when_status_runs_in_another_time_zone_than_acquire(self):
        """a live owner's start time reads the same in any time zone — otherwise a traveller's or a UTC job's command would read every live pid lease as gone and hand its device away (D21)"""
        pid = os.getpid()
        self.ps.set_started_at(pid, CLOCK - 3600)
        granted = self.acquire(OWNER, "--owner-pid", str(pid), env=self.env(TZ="UTC"))
        self.assertEqual(0, granted.returncode, granted.stderr)

        result, status = self.status_json(env=self.env(TZ="Asia/Tokyo"))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], status["reaped"])
        self.assertEqual(1, self.stored_lease_of(OWNER)["slot"])

    def test_drops_the_lease_as_owner_gone__when_the_live_pids_start_time_differs(self):
        """a live pid whose start time now differs belongs to another process: dropped as `owner-gone` — a reused pid would keep a dead session's lease (RP10)"""
        pid = self.given_live_owner(started=RESTARTED)
        self.given_store(self.held(evidence=pid_evidence(pid, STARTED)))

        self.assertDropped("owner-gone")

    def test_keeps_the_lease__when_its_pid_is_live_with_the_recorded_start_time(self):
        """a live pid with the recorded start time keeps its lease — a running session would lose its device"""
        seeded = self.held(evidence=pid_evidence(self.given_live_owner(started=STARTED), STARTED))
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease__when_the_live_pids_start_time_cannot_be_read(self):
        """an unreadable start time is not proof: the lease stays — a `ps` refused by a sandbox would free every live session's device (D21)"""
        pid = self.given_live_owner()
        self.ps.set_unreadable(pid)
        seeded = self.held(evidence=pid_evidence(pid, STARTED))
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease__when_its_pid_exists_but_may_not_be_signalled(self):
        """pid 1 exists but refuses signal 0: not proof of a gone owner, the lease stays — EPERM read as "gone" frees other users' devices (RP4)"""
        self.ps.set_start(UNSIGNALLABLE_PID, STARTED)
        seeded = self.held(evidence=pid_evidence(UNSIGNALLABLE_PID, STARTED))
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_drops_the_lease_as_owner_gone__when_its_pid_refuses_the_signal_and_its_start_time_differs(self):
        """pid 1 refuses signal 0 but reports another start time: the pid was reused by another user's process, so the owner is gone — keeping it would strand the device for good (Q25; D21)"""
        self.ps.set_start(UNSIGNALLABLE_PID, RESTARTED)
        self.given_store(self.held(evidence=pid_evidence(UNSIGNALLABLE_PID, STARTED)))

        self.assertDropped("owner-gone")

    def test_drops_the_lease_as_owner_gone_and_exits_4__when_the_listing_fails(self):
        """a provably gone owner is dropped even with the pool unknown, and `reaped` says so — a dead lease would outlive any listing outage (RP11; SU9)"""
        self.fake.set_exit("list", 1)
        self.given_store(self.held(evidence=pid_evidence(GONE_PID)))

        result, status = self.status_json()

        self.assertEqual(4, result.returncode)
        self.assertEqual([{"slot": 1, "owner": OTHER_OWNER, "reason": "owner-gone"}], status["reaped"])
        self.assertEqual([], self.stored_leases())


# MARK: - R22 · expired: time-limit evidence past `seconds` since renewal; pid evidence never expires (D6; RP5, RP6, RP7) — cause A

class Expired(ReapingPool):

    def test_keeps_the_lease__at_43199_seconds_since_renewal(self):
        """one second inside the limit, the lease stays — an early expiry takes a device from a working session (RP5)"""
        seeded = self.held(acquired_at=CLOCK - 43199, renewed_at=CLOCK - 43199)
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease__at_exactly_43200_seconds_since_renewal(self):
        """at exactly the limit the lease stays: expiry is strictly greater — an off-by-one frees a device a second early (RP7)"""
        seeded = self.held(acquired_at=CLOCK - 43200, renewed_at=CLOCK - 43200)
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_drops_the_lease_as_expired__at_43201_seconds_since_renewal(self):
        """one second past the limit the lease is dropped as `expired` — an abandoned time-limit lease would never come back (D6)"""
        self.given_store(self.held(acquired_at=CLOCK - 43201, renewed_at=CLOCK - 43201))

        self.assertDropped("expired")

    def test_drops_the_lease_as_expired__past_its_own_600_second_limit(self):
        """the limit is the lease's own `seconds`, 600 here, not 43,200 — `--ttl` would mean nothing (D6, D18)"""
        self.given_store(self.held(evidence=time_limit(600), acquired_at=CLOCK - 601, renewed_at=CLOCK - 601))

        self.assertDropped("expired")

    def test_keeps_the_lease__when_acquired_long_ago_but_renewed_within_its_limit(self):
        """the limit counts from `renewed_at`, not `acquired_at` — a session that renews would still lose its device at 12 hours (D6, cause A)"""
        seeded = self.held(acquired_at=CLOCK - 50000, renewed_at=CLOCK - 60)
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease__when_its_live_owner_has_held_it_12_hours_and_1_minute(self):
        """pid evidence has no time limit: a live owner keeps its lease at 43,260 seconds — a long test run loses its device mid-run (RP6, cause A)"""
        seeded = self.held(evidence=pid_evidence(self.given_live_owner(started=STARTED), STARTED),
                           acquired_at=CLOCK - 43260, renewed_at=CLOCK - 43260)
        self.given_store(seeded)

        self.assertKept(seeded)


# MARK: - R23 · a `releasing` lease: `status` drops it only when its device vanished, and leaves it past 120 seconds (D13; 004-polish P4); the owner and expiry checks skip it — cause G

class ReleasingLease(ReapingPool):

    def releasing(self, n=1, since=10, **fields):
        return self.held(n, state="releasing", releasing_at=CLOCK - since, **fields)

    def test_keeps_the_lease__at_exactly_120_seconds_releasing(self):
        """a release 120 seconds old is still in progress and keeps the slot — a slow shutdown would hand the device out mid-shutdown (D13)"""
        seeded = self.releasing(since=120)
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease_and_shuts_nothing_down__for_status_at_121_seconds_releasing(self):
        """`status` leaves a release 121 seconds old stored as it was and stops nothing — dropping it with no shutdown leaves its device booted with no record; a finishing command finishes it (004-polish P4 "leave an abandoned release as it is: stored, `releasing`, its `releasing_at` unchanged, not reaped"; U2 accepted-tests table)"""
        seeded = self.releasing(since=121)
        self.given_store(seeded)

        self.assertKept(seeded)
        self.assertEqual([], self.shutdowns())

    def test_drops_the_lease_as_vanished__when_a_releasing_leases_device_is_not_listed(self):
        """a releasing lease whose device has vanished is dropped as `vanished` before 120 seconds pass (D13)"""
        self.given_store(lease(1, "Example Sim 1", 9, owner=OTHER_OWNER, clock=CLOCK, state="releasing",
                               releasing_at=CLOCK - 10))

        self.assertDropped("vanished")

    def test_keeps_the_lease__when_a_releasing_leases_owner_pid_is_gone(self):
        """the owner check skips a releasing lease — the releasing process may have exited while its shutdown is still owed (D13)"""
        seeded = self.releasing(evidence=pid_evidence(GONE_PID))
        self.given_store(seeded)

        self.assertKept(seeded)

    def test_keeps_the_lease__when_a_releasing_leases_time_limit_has_passed(self):
        """the expiry check skips a releasing lease — the slot would be handed out while its device is shutting down (D13)"""
        seeded = self.releasing(acquired_at=CLOCK - 50000, renewed_at=CLOCK - 50000)
        self.given_store(seeded)

        self.assertKept(seeded)


# MARK: - R19 · one reason per lease, in the order vanished, owner gone, expired (RP1, RP3; hotspot "reaping order")

class ReapingOrder(ReapingPool):

    def test_reports_vanished__for_a_lease_both_vanished_and_owner_gone(self):
        """vanished is checked before the owner — the reported reason would point at the session, not the missing simulator"""
        self.given_store(lease(1, "Example Sim 1", 9, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=pid_evidence(GONE_PID)))

        self.assertDropped("vanished")

    def test_reports_vanished__for_a_lease_both_vanished_and_expired(self):
        """vanished is checked before expiry — the reported reason would hide that the simulator is gone"""
        self.given_store(lease(1, "Example Sim 1", 9, owner=OTHER_OWNER, clock=CLOCK,
                               acquired_at=CLOCK - 43201, renewed_at=CLOCK - 43201))

        self.assertDropped("vanished")


# MARK: - R24 · reaping an owner-gone, expired or vanished lease never shuts down, frees the slot in the same call, and is quiet on acquire's stdout (RP13 as amended by 004-polish P4, AQ9, RL9)

class ReapingEffects(ReapingPool):

    def test_records_no_shutdown__when_status_reaps_leases_on_booted_devices(self):
        """`status` reaps an owner-gone and an expired lease on booted devices and shuts neither down, and leaves the abandoned release on slot 3 stored as it was — `status` stops no simulator someone may still use (RP13; 004-polish P4; U2 accepted-tests table)"""
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"),
                           sim("Example Sim 3", 3, state="Booted"))
        abandoned = lease(3, "Example Sim 3", 3, owner=OWNER, clock=CLOCK, state="releasing",
                          releasing_at=CLOCK - 121)
        self.given_store(
            self.held(1, evidence=pid_evidence(GONE_PID)),
            lease(2, "Example Sim 2", 2, owner=THIRD_OWNER, clock=CLOCK,
                  acquired_at=CLOCK - 43201, renewed_at=CLOCK - 43201),
            abandoned,
        )

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["owner-gone", "expired"],
                         [entry.get("reason") for entry in reaped_by_slot(status)])
        self.assertEqual(([], [abandoned]), (self.shutdowns(), self.stored_leases()))

    def test_grants_the_reaped_slot__when_its_only_slot_was_held_by_a_gone_owner(self):
        """a slot freed by reaping is granted in the same acquire — the caller would get exit 3 for a slot nobody holds (AQ9)"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_store(self.held(evidence=pid_evidence(GONE_PID)))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((1, device_id(1), OWNER), (printed.get("slot"), printed.get("device_id"),
                                                    printed.get("owner")))
        self.assertEqual([printed], self.stored_leases())

    def test_prints_only_its_own_lease__when_acquire_reaps_another(self):
        """acquire's stdout is the one lease line and names nothing reaped — a caller parsing stdout as JSON would break (AQ9)"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_store(self.held(evidence=pid_evidence(GONE_PID)))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(OWNER, self.printed_lease(result).get("owner"))
        self.assertNotIn(OTHER_OWNER, result.stdout)

    def test_drops_another_owners_gone_lease_and_shuts_down_only_its_own_device__for_release(self):
        """release reaps a gone owner's lease too, and shuts down only the caller's device — a reaped device is never stopped (RL9, RP13)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK),
                         self.held(2, evidence=pid_evidence(GONE_PID)))

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_exits_4_and_leaves_the_store_untouched__when_acquire_meets_a_gone_owner_with_no_pool(self):
        """acquire with the pool unknown exits 4 before any reaping and rewrites nothing (assumed Q23; RP12)"""
        self.fake.set_exit("list", 1)
        self.given_store(self.held(evidence=pid_evidence(GONE_PID)))
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())


if __name__ == "__main__":
    unittest.main()
