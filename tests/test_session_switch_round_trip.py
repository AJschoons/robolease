"""`/clear` keeps a first-need lease and gives nothing to a session that held nothing (T6, T7; E1): session end with `reason` `clear` for the old id and the switch start for the new
one, in one session process and on demand, leave a lease with the process's pid evidence on the same
device, never shut down, under the new id, in either order; a session that held nothing still
holds nothing after them.

Both hook scripts run as `/usr/bin/python3 <script> <event>` under `tests.support.scratch_env`, set
up by `tests/lease_harness.py`, against `bin/robolease` through the recording `robolease`, with
`ROBOLEASE_AUTO` unset. Session end's wait is 30 seconds through its seam, so the release it starts
has finished when it exits. Time is the clock seam, `CLOCK`. The session process, `claude`, is the
hook script's parent: this test's own process, alive, whose start time the fake `ps` gives as
`STARTED`. `Empty` holds nothing."""
import unittest

from tests.lease_harness import (
    AUTO_VARIABLE, CLOCK, GUARD_VARIABLE, OWNER, RUNTIME_VARIABLE, STARTED, HookTestCase, device_id, lease,
    pid_evidence, row, sim,
)

OLD_OWNER = "session-old"
LONG_WAIT = 30


class SwitchInAnEmptyFolder(HookTestCase):
    """Slots 1 and 2 listed; slot 1 shut down, slot 2 booted. Every hook runs in `Empty`, on demand."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(LONG_WAIT)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.empty = self.given_folder("Empty")
        self.claude_pid = self.given_ancestors("claude")[0]
        self.ps.set_start(self.claude_pid, STARTED)

    def on_demand_env(self):
        return self.hook_env(**{AUTO_VARIABLE: None, RUNTIME_VARIABLE: None, GUARD_VARIABLE: None})

    def end_old(self):
        result = self.session_end(self.end_payload(owner=OLD_OWNER, folder=self.empty, reason="clear"),
                                  env=self.on_demand_env(), cwd=self.empty)
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)

    def start_new(self):
        result = self.session_start(self.payload(self.empty, source="clear"), env=self.on_demand_env(),
                                    cwd=self.empty)
        self.assertEqual(0, result.returncode, result.stderr)
        return result

    def held(self):
        """Every stored lease as (slot, owner, device id)."""
        return [(entry["slot"], entry["owner"], entry["device_id"]) for entry in self.stored_leases()]


# MARK: - T6 · a first-need lease with pid evidence survives /clear, in either order

class FirstNeedLeaseAcrossClear(SwitchInAnEmptyFolder):
    """`session-old`'s first-need lease: slot 2, pid evidence for `claude`, taken in `Empty`."""

    def setUp(self):
        super().setUp()
        self.given_store(lease(2, "Example Sim 2", 2, owner=OLD_OWNER, cwd=str(self.empty),
                               evidence=pid_evidence(self.claude_pid, STARTED), clock=CLOCK))

    def test_keeps_slot_2_unshut_under_the_new_id__when_session_end_runs_first(self):
        """session end `clear` for `session-old`, then the switch start for `session-abc`: one lease, slot 2's device, `session-abc`'s; no shutdown — otherwise `/clear` costs the session its booted device (T6)"""
        self.end_old()
        self.start_new()

        self.assertEqual([(2, OWNER, device_id(2))], self.held())
        self.assertEqual([], self.shutdowns())

    def test_keeps_slot_2_unshut_under_the_new_id__when_session_start_runs_first(self):
        """the switch start first, then session end `clear`: as when the end runs first — the two hooks' order is not documented (T6 "and the same two in the other order")"""
        self.start_new()
        self.end_old()

        self.assertEqual([(2, OWNER, device_id(2))], self.held())
        self.assertEqual([], self.shutdowns())


# MARK: - T7 · a session that held nothing gets nothing across /clear

class NothingHeldAcrossClear(SwitchInAnEmptyFolder):

    def test_leases_nothing__when_the_session_held_nothing_before_clear(self):
        """an empty store, session end `clear`, then the switch start: no stored lease and no `acquire` — a `/clear` must not lease a device the session never asked for (T7)"""
        self.given_store()

        self.end_old()
        self.start_new()

        self.assertEqual(([], []), (self.held(), self.acquire_calls()))


if __name__ == "__main__":
    unittest.main()
