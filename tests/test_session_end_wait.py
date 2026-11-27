"""Session end within its wait, whatever `simctl` does (D11, D12; rows HE4, HE5): the hook script
waits at most its wait for the release it starts, exits 0 with its standard output and error
closed, and the release, in a session of its own, runs on after it and finishes once `simctl`
answers. While a blocked `simctl` call holds the release, the lease reads `releasing`.

Every hook script runs as `/usr/bin/python3 <script> session-end` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. Time for the leases is the
clock seam, `CLOCK`; the wait is timed on the real clock, never on that seam (Landmines). Session
end's wait is 0.5 seconds through its seam unless a test says otherwise; the fake holds the blocked
call until the test lets it go, so a hook script that waited for the release would not exit at all.
"""
import os
import signal
import unittest

from tests.lease_harness import CLOCK, OWNER, HookTestCase, device_id, lease, row, sim

SHORT_WAIT = 0.5
HOOK_EXIT_BOUND = 5
DEFAULT_WAIT_BOUND = 3
BLOCK_WAIT = 30
STALE = CLOCK - 3600


class BlockedReleasePool(HookTestCase):
    """Slot 1, `Example Sim 1` on <1>, listed and booted; `session-abc` holds it; the session ran
    in `ExampleApp`, an iOS project folder. A subclass blocks one `simctl` operation."""

    BLOCKED = None

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_end_wait(SHORT_WAIT)
        self.given_spec([row(1, "Example Sim 1")])
        self.devices = [sim("Example Sim 1", 1, state="Booted")]
        self.given_devices(*self.devices)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK))
        self.project = self.given_project("ExampleApp")
        self.fake.block(self.BLOCKED)
        self.addCleanup(self.let_blocked_release_finish, self.BLOCKED)

    def end_session_within(self, seconds=HOOK_EXIT_BOUND, own_group=False):
        return self.session_end_within(self.end_payload(folder=self.project), seconds, own_group=own_group)

    def wait_until_release_is_blocked(self):
        self.assertTrue(self.fake.wait_until_blocked(self.BLOCKED, BLOCK_WAIT),
                        "the release never reached `simctl %s`" % self.BLOCKED)

    def wait_until_given_back(self):
        self.wait_until(lambda: self.stored_lease_of(OWNER) is None, "session-abc's lease to go")


# MARK: - R5 · a blocked `simctl shutdown` does not hold session end past its wait (D12 "waits at most 1 second for it, and exits 0 either way"; U2 check 3)

class BlockedShutdown(BlockedReleasePool):

    BLOCKED = "shutdown"

    def test_exits_0_within_5_seconds_printing_nothing__while_the_shutdown_is_blocked(self):
        """with a 0.5 s wait and `simctl shutdown` blocked, the hook script has exited 0 and closed its output within 5 s, printing nothing — the harness cuts session end off at 1.5 s, or waits on a held pipe (D12; HE4; hotspot "must not hold the hook script's standard streams open"; U2 check 3)"""
        code, stdout, stderr, _pid = self.end_session_within()

        self.assertEqual((0, ""), (code, stdout), stderr)
        self.assertNotIn("Traceback", stderr)

    def test_stores_the_lease_releasing__once_the_shutdown_is_blocked(self):
        """after the hook script exits, once the release waits in `simctl shutdown`, the lease reads `releasing` — no one may be granted a device that is shutting down (D12; D11; U2 check 3)"""
        self.end_session_within()

        self.wait_until_release_is_blocked()

        stored = self.stored_lease_of(OWNER)
        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual("releasing", stored.get("state"))

    def test_removes_the_lease_and_records_the_shutdown__once_the_shutdown_is_unblocked_after_the_hook_exited(self):
        """let go after the hook script has exited, the release runs on: the lease goes and one shutdown of <1> is recorded — a release killed with the hook would leave the device booted and the lease `releasing` (D12 "The release keeps running after the hook script has exited"; U2 check 3)"""
        self.end_session_within()
        self.wait_until_release_is_blocked()

        self.fake.release_block(self.BLOCKED)

        self.wait_until_given_back()
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_still_removes_the_lease_and_records_the_shutdown__when_the_hook_scripts_process_group_is_killed_after_it_exits(self):
        """the release is in a session of its own: SIGKILL to the hook script's process group, once it has exited, leaves the release to finish — a harness that kills a hook's group would kill the release with it (D12 "in a session of its own (`start_new_session`)"; Landmines "whether the harness kills a hook's detached child")"""
        _code, _stdout, _stderr, pid = self.end_session_within(own_group=True)
        self.wait_until_release_is_blocked()

        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.fake.release_block(self.BLOCKED)

        self.wait_until_given_back()
        self.assertEqual([device_id(1)], self.shutdowns())

    def test_exits_0_within_3_seconds__with_the_default_wait_while_the_shutdown_is_blocked(self):
        """with no wait seam the hook script waits its own 1 s: exit 0 within 3 s with `simctl shutdown` blocked — the documented budget for session end is 1.5 s (D12 "waits at most 1 second"; Goal "waits at most one second for the release whatever `simctl` does")"""
        self.given_default_end_wait()

        code, stdout, stderr, _pid = self.end_session_within(DEFAULT_WAIT_BOUND)

        self.assertEqual((0, ""), (code, stdout), stderr)


# MARK: - R5 · a blocked `simctl list` on a stale cache does not hold session end past its wait, and the lease is already `releasing` (D11, D12; HE4 by cause K; U2 check 3)

class BlockedListOnAStaleCache(BlockedReleasePool):
    """The listing cache was fetched an hour before CLOCK, so the release fetches."""

    BLOCKED = "list"

    def setUp(self):
        super().setUp()
        self.given_cache(self.devices, fetched_at=STALE)

    def test_exits_0_within_5_seconds_printing_nothing__while_the_list_call_is_blocked(self):
        """with a 0.5 s wait and `simctl list` blocked, the hook script has exited 0 and closed its output within 5 s, printing nothing — a fetch before the release could hold session end for the fetch's whole length (D12; HE4; U2 check 3)"""
        code, stdout, stderr, _pid = self.end_session_within()

        self.assertEqual((0, ""), (code, stdout), stderr)
        self.assertNotIn("Traceback", stderr)

    def test_stores_the_lease_releasing__once_the_list_call_is_blocked(self):
        """once the release waits in `simctl list`, the lease already reads `releasing` — marked before the fetch, so a session end cut off mid-fetch has still given the device up (D11; HE4; U2 check 3)"""
        self.end_session_within()

        self.wait_until_release_is_blocked()

        stored = self.stored_lease_of(OWNER)
        self.assertIsNotNone(stored, self.stored_leases())
        self.assertEqual("releasing", stored.get("state"))

    def test_removes_the_lease_and_records_the_shutdown__once_the_list_call_is_unblocked_after_the_hook_exited(self):
        """let go after the hook script has exited, the release fetches, shuts <1> down and removes the lease (D11; D12 "The release keeps running after the hook script has exited"; U2 check 3)"""
        self.end_session_within()
        self.wait_until_release_is_blocked()

        self.fake.release_block(self.BLOCKED)

        self.wait_until_given_back()
        self.assertEqual([device_id(1)], self.shutdowns())


if __name__ == "__main__":
    unittest.main()
