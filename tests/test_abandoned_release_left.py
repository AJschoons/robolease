"""`status` and `robolease-admin converge` leave an abandoned release (P4, P5, P7): in every mode they
shut nothing down and keep a lease `releasing` for more than 120 seconds stored as it was, its
`releasing_at` unchanged and not reported reaped, for a finishing command to finish; converge never
deletes its device. A lease reaped as `owner-gone`, `expired` or `vanished` is dropped with no
shutdown by every command, a session start included, and a `releasing` lease whose device is not
listed is `vanished`, not finished.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`; the session start runs the hook script as `HookTestCase` does.
Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    ForcedStart, CLOCK, GONE_PID, OTHER_MODEL, OTHER_OWNER, THIRD_OWNER, HookTestCase, LeaseTestCase, both_streams, lease,
    pid_evidence, row, sim, slot_entry, slot_lines_with,
)

ABANDONED = 121


def releasing_since(slot, n, seconds, owner=OTHER_OWNER):
    """`owner`'s lease on slot `slot`, device `<n>`, marked `releasing` `seconds` before CLOCK."""
    return lease(slot, "Example Sim %d" % slot, n, owner=owner, state="releasing", releasing_at=CLOCK - seconds,
                 clock=CLOCK)


def gone_and_expired():
    """`session-def`'s lease on slot 1 under a pid that is gone, and `session-ghi`'s on slot 2, 43,201
    seconds past its renewal under the 43,200-second limit."""
    return (lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK),
            lease(2, "Example Sim 2", 2, owner=THIRD_OWNER, acquired_at=CLOCK - 43201, renewed_at=CLOCK - 43201,
                  clock=CLOCK))


class LeftPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `<1>` and `<2>` listed and booted, matching the spec: a converged
    pool. `session-def`'s release of slot 2 was marked 121 seconds before CLOCK and never finished."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.abandoned = releasing_since(2, 2, ABANDONED)
        self.given_store(self.abandoned)

    def assertLeft(self, result):
        """Exit 0, no `shutdown` recorded, and the abandoned lease still stored exactly as seeded."""
        self.assertEqual((0, [], [self.abandoned]), (result.returncode, self.shutdowns(), self.stored_leases()),
                         both_streams(result))


# MARK: - R3 · `status` and `converge`, in every mode, shut nothing down and leave it stored (Ex. 3; P4; ask A1)

class StatusAndConvergeLeaveIt(LeftPool):

    def test_shuts_nothing_down_and_leaves_the_lease__for_status(self):
        """`status` stops no device and keeps the lease, `releasing_at` unchanged — `status` runs before device commands and must not stop a simulator or drop the only record that it is still up (Ex. 3; P4 "shut nothing down and leave an abandoned release as it is")"""
        self.assertLeft(self.status())

    def test_shuts_nothing_down_and_leaves_the_lease__for_status_json(self):
        """`status --json` stops no device and keeps the lease as it was (Ex. 3; P4)"""
        result, _ = self.status_json()

        self.assertLeft(result)

    def test_shows_slot_2_releasing_and_reaps_nothing__for_status_json(self):
        """slot 2 reads `releasing` and `reaped` is empty — a report naming it reaped would say the slot is free while its device is still up (Ex. 3 "shows slot 2 `releasing` and no `reaped` entry for it"; P5)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("releasing", []), ((slot_entry(status, 2) or {}).get("state"), status["reaped"]))

    def test_shuts_nothing_down_and_leaves_the_lease__for_converge(self):
        """a dry-run `converge` stops no device and keeps the lease (Ex. 3; P4 "in every mode"; Q7 for the exit)"""
        self.assertLeft(self.converge())

    def test_shuts_nothing_down_and_leaves_the_lease__for_converge_check(self):
        """`converge --check` stops no device and keeps the lease (Ex. 3; P4; 003's D10 for the exit)"""
        self.assertLeft(self.converge("--check"))

    def test_shuts_nothing_down_and_leaves_the_lease__for_converge_apply(self):
        """`converge --apply` stops no device and keeps the lease — a shutdown inside converge is unexamined (Ex. 3; ask A1 "and not `status` or `converge`"; Q7 for the exit)"""
        self.assertLeft(self.converge("--apply"))


class OffSpecAbandonedDevice(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2; `<1>` matches slot 1; slot 2's name is on `<5>`, of another model and
    shut down, which converge would otherwise delete and make again. `session-def`'s release of `<5>`
    was marked 121 seconds before CLOCK and never finished."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 5, model=OTHER_MODEL))
        self.given_store(releasing_since(2, 5, ABANDONED))

    def test_deletes_nothing_and_shuts_nothing_down__for_converge_apply(self):
        """`converge --apply` neither deletes nor shuts down `<5>` while an abandoned release names it — its release may still owe that device a shutdown (Ex. 3 "With slot 2's device off-spec, `converge --apply` does not delete it"; P7) (assumed Q2)"""
        result = self.converge("--apply")

        self.assertEqual(([], []), (self.deletes(), self.shutdowns()), both_streams(result))


# MARK: - R5 · owner-gone, expired and vanished are dropped with no shutdown, by every command (Ex. 5; P4)

class OtherReasons(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, `<1>` to `<3>` listed and booted. A test seeds the leases it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"),
                           sim("Example Sim 3", 3, state="Booted"))

    def test_drops_both_and_shuts_nothing_down__for_reap_of_an_owner_gone_and_an_expired_lease(self):
        """`reap` drops a gone owner's and an expired lease and stops neither booted device — the device may already be someone else's (Ex. 5 "dropped with no `shutdown`, by `robolease-admin reap`"; P4 "All three hold as written for a lease reaped as `owner-gone`, `expired`")"""
        self.given_store(*gone_and_expired())

        result = self.reap()

        self.assertEqual((0, [], []), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)

    def test_drops_it_as_vanished_and_shuts_nothing_down__for_reap_of_an_unlisted_abandoned_release(self):
        """a lease `releasing` 121 s on `<9>`, which is not listed, is reaped as `vanished`, not finished: no shutdown — a shutdown of a device that is gone fails, and one now named by another row stops the wrong simulator (Ex. 5 "dropped as `vanished` with no `shutdown`, by `robolease-admin reap`"; P3 "unless it reaps that lease as `vanished`")"""
        self.given_store(lease(2, "Example Sim 2", 9, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - ABANDONED, clock=CLOCK))

        result = self.reap()

        self.assertEqual((0, [], []), (result.returncode, self.shutdowns(), self.stored_leases()), result.stderr)
        self.assertTrue(slot_lines_with(both_streams(result), 2, OTHER_OWNER, "vanished"), both_streams(result))

    def test_reaps_it_as_vanished_and_shuts_nothing_down__for_status_of_an_unlisted_abandoned_release(self):
        """`status --json` reports the unlisted releasing lease reaped as `vanished` and stops nothing (Ex. 5 "and by `status`"; P4 "They still drop a `releasing` lease as `vanished`")"""
        self.given_store(lease(2, "Example Sim 2", 9, owner=OTHER_OWNER, state="releasing",
                               releasing_at=CLOCK - ABANDONED, clock=CLOCK))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([{"slot": 2, "owner": OTHER_OWNER, "reason": "vanished"}], []),
                         (status["reaped"], self.shutdowns()))


class OtherReasonsAtSessionStart(ForcedStart, HookTestCase):
    """The same three-slot pool, slots 1 and 2 held by a gone owner and an expired lease, slot 3 free;
    the session starts in `OrchardApp`, an iOS project folder."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.project = self.given_project("OrchardApp")
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"),
                           sim("Example Sim 3", 3, state="Booted"))
        self.given_store(*gone_and_expired())

    def test_drops_both_and_shuts_nothing_down__for_a_session_start(self):
        """a session start reaps both and stops neither booted device — the reaped devices may be another tool's (Ex. 5 "and by a session start"; P4 "004's D18 … hold[s] as written for a lease reaped as `owner-gone`, `expired`")"""
        result = self.session_start(self.payload(self.project))

        self.assertEqual((0, [], [], []),
                         (result.returncode, self.shutdowns(), self.stored_leases_of(OTHER_OWNER),
                          self.stored_leases_of(THIRD_OWNER)), result.stderr)


if __name__ == "__main__":
    unittest.main()
