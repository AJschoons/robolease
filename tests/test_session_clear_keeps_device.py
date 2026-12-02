"""`/clear` and `/resume` keep the session's device (D1, D3, D4, D5, D6; rows 20 to 23b): session end
for the old session id, then session start for the new one, in one session process, leave the same
device booted and leased to the new id, in either order. A lease of the old id's with time-limit
evidence is given back and shut down. A `resume` with nothing held before leases nothing
(T2).

Both hook scripts run as `/usr/bin/python3 <script> <event>` under `tests.support.scratch_env`, set
up by `tests/lease_harness.py`, against `bin/robolease` through the recording `robolease`. Session
end's wait is 30 seconds through its seam, so the release it starts has finished when it exits.
Time is the clock seam, `CLOCK`. The session process, `claude`, is the hook script's parent: this
test's own process, alive, whose start time the fake `ps` gives as `STARTED`, so a lease carrying
its pid evidence is not reaped as gone. Another live pid is this test's parent, whose start time it
gives as `RESTARTED`."""
import os
import unittest

from tests.lease_harness import (
    CLOCK, OWNER, RESTARTED, STARTED, THIRD_OWNER, HookTestCase, device_id, lease, pid_evidence, row, sim,
)

OLD_OWNER = "session-old"
LONG_WAIT = 30
ZSH = "zsh"
OWNER_PREFIX = "export ROBOLEASE_OWNER="
DEVICE_PREFIX = "export ROBOLEASE_DEVICE_ID="


class OldSessionHoldsSlot2(HookTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed; slot 1 shut down and free, slot 2 booted and held by
    `session-old` with the session process's pid evidence. Both payloads name `ExampleApp`, an iOS
    project folder."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.slot_1_state = "Shutdown"
        self.project = self.given_project("ExampleApp")
        self.claude_pid = self.given_ancestors("claude")[0]
        self.ps.set_start(self.claude_pid, STARTED)
        self.old = lease(2, "Example Sim 2", 2, owner=OLD_OWNER, evidence=pid_evidence(self.claude_pid, STARTED),
                         clock=CLOCK)
        self.others = []

    def given_pool(self):
        self.given_devices(sim("Example Sim 1", 1, state=self.slot_1_state), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(*(self.others + [self.old]))

    def end_old(self, reason):
        result = self.session_end(self.end_payload(owner=OLD_OWNER, folder=self.project, reason=reason),
                                  cwd=self.project)
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)

    def start_new(self, source):
        result = self.session_start(self.payload(self.project, source=source), cwd=self.project)
        self.assertEqual(0, result.returncode, result.stderr)
        return result

    def last_line(self, prefix):
        lines = [line for line in self.env_file_lines() if line.startswith(prefix)]
        return lines[-1] if lines else None

    def assertKeptSlot2(self, started):
        """D1: slot 2's device named in the context with the new owner, slot 2 the new owner's in
        the store, and the environment file's last lines naming both."""
        context = self.context_of(started)
        self.assertIn(device_id(2), context)
        self.assertIn(OWNER, context)
        self.assertEqual([(2, OWNER)], [(entry["slot"], entry["owner"]) for entry in self.stored_leases()
                                        if entry["owner"] in (OWNER, OLD_OWNER)])
        self.assertEqual((OWNER_PREFIX + OWNER, DEVICE_PREFIX + device_id(2)),
                         (self.last_line(OWNER_PREFIX), self.last_line(DEVICE_PREFIX)))


# MARK: - D1 · /clear and /resume keep the device, booted, under the new id (rows 20, 21, 23a)

class ClearKeepsTheDevice(OldSessionHoldsSlot2):

    def test_keeps_slot_2_booted_under_the_new_id__for_clear(self):
        """session end `clear` for `session-old`, then session start `clear` for `session-abc`: slot 2, owner `session-abc`, no shutdown — otherwise `/clear` leaves the session a cold device or none (D1; row 20)"""
        self.given_pool()

        self.end_old("clear")
        started = self.start_new("clear")

        self.assertKeptSlot2(started)
        self.assertEqual(1, len(self.stored_leases()), self.stored_leases())
        self.assertEqual([], self.shutdowns())

    def test_keeps_slot_2_and_leaves_slot_1s_lease__when_a_third_owner_holds_slot_1(self):
        """a live third owner on slot 1 changes nothing: slot 2 kept, slot 1's lease as it was, no shutdown (D1; row 21)"""
        third = lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, evidence=pid_evidence(os.getppid(), RESTARTED),
                      clock=CLOCK)
        self.ps.set_start(os.getppid(), RESTARTED)
        self.others = [third]
        self.given_pool()

        self.end_old("clear")
        started = self.start_new("clear")

        self.assertKeptSlot2(started)
        self.assertEqual([third], self.stored_leases_of(THIRD_OWNER))
        self.assertEqual([], self.shutdowns())

    def test_keeps_slot_2_booted_under_the_new_id__for_resume(self):
        """session end `resume`, then session start `resume`: as for `clear` (D1; row 23a)"""
        self.given_pool()

        self.end_old("resume")
        started = self.start_new("resume")

        self.assertKeptSlot2(started)
        self.assertEqual([], self.shutdowns())


# MARK: - D6 · either order works (row 22)

class EitherOrder(OldSessionHoldsSlot2):

    def test_keeps_slot_2_booted_under_the_new_id__when_session_start_runs_first(self):
        """session start `clear` for `session-abc`, then session end `clear` for `session-old`: as row 20 — the order of the two hooks is not documented (D6; row 22)"""
        self.given_pool()

        started = self.start_new("clear")
        self.end_old("clear")

        self.assertKeptSlot2(started)
        self.assertEqual(1, len(self.stored_leases()), self.stored_leases())
        self.assertEqual([], self.shutdowns())


# MARK: - D3, D4 · a time-limit lease of the old id still goes back (row 23)

class TimeLimitLeaseGoesBack(OldSessionHoldsSlot2):

    def test_gives_back_slot_1_with_one_shutdown_and_keeps_slot_2__when_session_old_also_holds_slot_1_on_a_time_limit(self):
        """`session-old`'s time-limit lease on slot 1 is gone with one shutdown, of <1>; slot 2 is kept — no later inherit could carry a lease with no pid (D3; D4; row 23)"""
        self.slot_1_state = "Booted"
        self.others = [lease(1, "Example Sim 1", 1, owner=OLD_OWNER, clock=CLOCK)]
        self.given_pool()

        self.end_old("clear")
        started = self.start_new("clear")

        self.assertKeptSlot2(started)
        self.assertEqual(1, len(self.stored_leases()), self.stored_leases())
        self.assertEqual([device_id(1)], self.shutdowns())


# MARK: - T2 · a resume at launch, with nothing held, leases nothing

class ResumeAtLaunch(HookTestCase):
    """Slots 1 and 2 free; `ExampleApp`, an iOS project folder; the ancestors `zsh` then `claude`,
    every pid with a readable start time."""

    def test_leases_nothing_and_returns_the_no_simulator_yet_block__for_source_resume_with_nothing_held_before(self):
        """`resume` with no session end before and nothing in the store: no `acquire`, no stored lease, and the "no simulator yet" block — on demand a switch start takes over only what was held (T2 "the session held nothing")"""
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        project = self.given_project("ExampleApp")
        self.ps.set_default_start(STARTED)
        self.given_ancestors(ZSH, "claude")

        result = self.session_start(self.payload(project, source="resume"), cwd=project)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.acquire_calls(), self.stored_leases()))
        self.assertNoSimulatorYetBlock(self.context_of(result))


if __name__ == "__main__":
    unittest.main()
