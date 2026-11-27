"""`robolease-admin converge --check` (D10, D5): silent with exit 0 when nothing has drifted, a
summary on standard output naming what drifted and `robolease-admin converge` with exit 1 when
something has, never a `create`, `delete`, `erase` or `runtime delete` call; and converge's own
sources: no spec, no live listing, the reap and ticket drop it saves, the cache it replaces.

Oversized devices are in `test_converge_size`, retired runtimes in `test_converge_retired`; each
has its own `--check` rows there.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import (
    CLOCK, GONE_PID, MODEL, OTHER_MODEL, OTHER_OWNER, RUNTIME, RUNTIME_ID, SECOND_RUNTIME_ID,
    LeaseTestCase, lease, pid_evidence, row, sim, ticket,
)

CONVERGE_COMMAND = "robolease-admin converge"


class CheckPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, matched by `<1>` and `<2>`, and no `bloat_gb`: a converged pool.
    A test changes the one thing its row is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def check(self):
        return self.converge("--check")

    def assertSilent(self, result):
        """Exit 0 and nothing on either stream (D10)."""
        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))

    def assertDrift(self, result, *facts):
        """Exit 1; standard output carries `robolease-admin converge` and every one of `facts`;
        and no call that changes a simulator or a runtime was recorded (D10)."""
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn(CONVERGE_COMMAND, result.stdout)
        for fact in facts:
            self.assertIn(fact, result.stdout)
        self.assertEqual(([], [], []), (self.changes(), self.erases(), self.runtime_deletes()))


# MARK: - R2 · no drift is silent, exit 0; a skipped row is not drift (D10, D8; D1.1, D1.2)

class Converged(CheckPool):

    def test_prints_nothing_and_exits_0__for_check_on_a_converged_pool(self):
        """a converged pool is silent — a session-start check that talks when nothing is wrong teaches people to ignore it (D10 "prints nothing and exits 0 when there is no drift"; D1.1)"""
        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_a_row_is_skipped_for_want_of_its_model(self):
        """a row this Xcode cannot build is not drift — it would nag on every Mac without that model (D8 "skipped … is neither drift nor a failure"; D1.2)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3", model="iPhone 99")])

        self.assertSilent(self.check())


# MARK: - R3 · drift is exit 1 with a summary naming what drifted and `robolease-admin converge` (D10, D5; D2.1–D2.3)
# MARK: - R4 · `--check` never creates, deletes, erases or removes a runtime (D10, D12)

class Drift(CheckPool):

    def test_exits_1_naming_the_row_and_robolease_admin_converge_with_no_call__for_check_when_a_row_is_to_create(self):
        """a row with no device is drift, named, with the command that fixes it — and check makes nothing itself (D10 "a row to create … naming each row … and `robolease-admin converge`"; D2.1)"""
        self.given_devices(sim("Example Sim 1", 1))

        self.assertDrift(self.check(), "Example Sim 2")

    def test_exits_1_naming_the_row_and_robolease_admin_converge_with_no_call__for_check_when_an_off_spec_device_is_free(self):
        """a free off-spec device is drift and is not deleted — `--apply` would delete it, `--check` must not (D10 "an off-spec device (free or waiting)", "makes no `create`, `delete` or `erase` call"; D2.2)"""
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 2", 2))

        self.assertDrift(self.check(), "Example Sim 1")

    def test_exits_1_naming_the_row_and_robolease_admin_converge_with_no_call__for_check_when_an_off_spec_device_is_held(self):
        """an off-spec device a live lease names is drift too — waiting is not converged (D10 "an off-spec device (free or waiting)")"""
        self.given_devices(sim("Example Sim 1", 5, model=OTHER_MODEL), sim("Example Sim 2", 2))
        self.given_store(lease(1, "Example Sim 1", 5, owner=OTHER_OWNER, clock=CLOCK))

        self.assertDrift(self.check(), "Example Sim 1")

    def test_exits_1_naming_the_row_and_robolease_admin_converge_with_no_call__for_check_when_two_devices_match_row_1(self):
        """two devices matching one row is drift, and neither is deleted — the person resolves it (D10 "a duplicate"; D6)"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 3), sim("Example Sim 2", 2))

        self.assertDrift(self.check(), "Example Sim 1")

    def test_exits_1_naming_the_row_and_robolease_admin_converge_with_no_call__for_check_when_two_available_runtimes_share_row_1s_runtime_name(self):
        """a row to create whose runtime name two available runtimes share is drift — converge cannot pick one (D10 "an ambiguous-runtime row"; D8)"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(runtimes=[runtime(RUNTIME, RUNTIME_ID), runtime(RUNTIME, SECOND_RUNTIME_ID)],
                           device_types=[MODEL])

        self.assertDrift(self.check(), "Example Sim 1")

    def test_exits_1_naming_ios_26_2_and_robolease_admin_converge_with_no_call__for_check_when_no_row_names_an_available_ios_26_2(self):
        """an installed iOS runtime no row names is drift, named — each one costs gigabytes nobody uses (D10 "a retired runtime"; D12; D2.3 "stdout names iOS 26.2")"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2),
                           runtimes=[runtime("iOS 26.2", "com.apple.CoreSimulator.SimRuntime.iOS-26-2")])

        self.assertDrift(self.check(), "iOS 26.2")


# MARK: - R5 · `--check` has converge's sources: spec, live listing, store and cache (D5, D16)

class CheckSources(CheckPool):

    def test_exits_4_naming_the_path_and_robolease_admin_init_with_no_simctl_call__for_check_with_no_spec_file(self):
        """no spec is exit 4 on standard error, naming where it looked and how to make one — not a silent "converged" (D5 "No spec: exit 4, naming the path and `robolease-admin init` … All of this holds for `--check` too")"""
        self.spec_path.unlink()

        result = self.check()

        self.assertEqual((4, ""), (result.returncode, result.stdout), result.stderr)
        self.assertIn(str(self.spec_path), result.stderr)
        self.assertIn("robolease-admin init", result.stderr)
        self.assertEqual([], self.fake.calls())

    def test_exits_4_with_no_call__for_check_when_simctl_list_exits_non_zero_beside_a_fresh_cache(self):
        """a check with no live listing is exit 4, though a fresh cache shows a converged pool — the cache may be the machine's past (D5 "never reads or reuses the listing cache … exit 4 … All of this holds for `--check` too")"""
        self.given_cache([sim("Example Sim 1", 1), sim("Example Sim 2", 2)], CLOCK - 10)
        self.fake.set_exit("list", 1)

        result = self.check()

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(([], [], []), (self.changes(), self.erases(), self.runtime_deletes()))

    def test_removes_a_gone_owners_lease_from_the_store_and_exits_0__for_check(self):
        """a check saves its reap like any converge — a dead session's lease would otherwise outlive every check (D5 "Every mode saves its reap and ticket drop as `status` does")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))

        result = self.check()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_keeps_the_live_ticket_and_drops_the_one_unpolled_for_31_seconds__for_check(self):
        """a check's save drops only the ticket unpolled for more than 30 seconds — losing a live one sends its waiter to the back of the queue (D5 "Every mode saves its … ticket drop"; D16)"""
        live = ticket("4242-1a2b3c", "run-4242", queued_at=CLOCK - 100, polled_at=CLOCK)
        stale = ticket("4343-1a2b3c", "run-4343", queued_at=CLOCK - 90, polled_at=CLOCK - 31)
        self.given_store(waiters=[live, stale])

        self.check()

        self.assertEqual([live], self.stored_tickets())

    def test_replaces_the_cache_with_the_fetched_listing_at_now__for_check(self):
        """a check caches what it fetched, stamped now — `acquire` reads that cache for 300 seconds (D5 "It replaces the listing cache with what it fetched … All of this holds for `--check` too")"""
        self.given_cache([sim("Example Sim 1", 1)], CLOCK - 1000)

        self.check()

        self.assertEqual({"schema": 1, "fetched_at": CLOCK, "listing": self.fake.listing()}, self.cached())


if __name__ == "__main__":
    unittest.main()
