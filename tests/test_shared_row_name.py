"""A spec in which two rows carry one `name` does not load: every verb of both commands that reads
the spec — `robolease acquire`, `release` and `run`, and `robolease-admin converge` in all three
modes, `release --force` and `reap` — exits 5 and changes nothing. `status` is in
`test_state_errors`, beside the other load rules.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, LeaseTestCase, contents_of, lease, pid_evidence, row, sim,
)


class SharedRowNamePool(LeaseTestCase):
    """Slots 1 and 2 both named `Example Sim 1`, and slot 3 `Example Sim 3`; only `<1>`, named
    `Example Sim 1`, is listed, so a converge that read the spec would have slot 3 to create."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 1"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"))
        self.spec_before = contents_of(self.spec_path)

    def assertRefusesTheSpec(self, result):
        """Exit 5, the spec's path and the shared name on standard error, no traceback, and the spec
        as it was."""
        self.assertUnreadableStateError(result, self.spec_path, self.spec_before)
        self.assertIn("Example Sim 1", result.stderr)


# MARK: - a row's name on two rows is exit 5 from every verb, and nothing changes

class SharedRowNameEveryVerb(SharedRowNamePool):

    def test_exits_5_and_stores_no_lease__for_acquire_when_two_rows_share_a_name(self):
        """`acquire` refuses the spec and leases nothing, not even slot 3 — a spec converge can never settle must not lease either"""
        result = self.acquire(OWNER)

        self.assertRefusesTheSpec(result)
        self.assertEqual([], self.stored_leases())

    def test_exits_5_and_keeps_the_lease__for_release_when_two_rows_share_a_name(self):
        """`release` refuses the spec, so the caller's lease stays and nothing is shut down — its usual exit 0 would hide that nothing was released"""
        held = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK)
        self.given_store(held)

        result = self.release(OWNER)

        self.assertRefusesTheSpec(result)
        self.assertEqual(([held], []), (self.stored_leases(), self.shutdowns()))

    def test_exits_5_and_starts_nothing__for_run_when_two_rows_share_a_name(self):
        """`run` refuses the spec before the command starts — the command would run on a device from a spec converge can never settle"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--", *command)

        self.assertRefusesTheSpec(result)
        self.assertFalse(marker.exists())

    def test_exits_5_and_changes_nothing__for_converge_in_each_mode_when_two_rows_share_a_name(self):
        """the dry run, `--apply` and `--check` all refuse the spec, and no device is created or deleted though slot 3 is missing — `--apply` on it would make two devices of one name"""
        for mode in ((), ("--apply",), ("--check",)):
            with self.subTest(mode=mode):
                result = self.converge(*mode)

                self.assertRefusesTheSpec(result)
                self.assertEqual([], self.changes())

    def test_exits_5_keeps_the_store_and_shuts_nothing_down__for_release_force_when_two_rows_share_a_name(self):
        """`release --force --slot 1` refuses the spec: the lease stays and its device keeps running — a forced release would shut down a device the refused spec cannot say is the pool's"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.force_release(1)

        self.assertRefusesTheSpec(result)
        self.assertEqual((before, []), (contents_of(self.store_path), self.shutdowns()))

    def test_exits_5_and_keeps_the_store__for_reap_when_two_rows_share_a_name(self):
        """`reap` refuses the spec and reaps nothing, though slot 1's owner is gone — every verb must read the one spec the same way, or a broken spec half works"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID),
                               clock=CLOCK))
        before = contents_of(self.store_path)

        result = self.reap()

        self.assertRefusesTheSpec(result)
        self.assertEqual((before, []), (contents_of(self.store_path), self.shutdowns()))


if __name__ == "__main__":
    unittest.main()
