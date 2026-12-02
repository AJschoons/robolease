"""Session start reads the folder made absolute and normal (P11, 004's D4 as amended; U3 check 5):
lexically, as `os.path.abspath` does and with no link resolved, before detection reads it. A
trailing `/` does not use up one of the four ancestors, `<a>/sub/..` is `<a>` whatever `sub` is
or whether it exists, and a relative folder is taken from the hook script's own working folder.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. "Leases" means the store holds
a lease for the session recording the normal folder and the hook printed a context block;
"leases nothing" means no output, no lease and no `acquire` run.

A plain start leases only with `ROBOLEASE_AUTO=force` (S1, S2), which every
test here sets unless it names the variable: the folder the lease records is still the normal one."""
import os
import unittest

from tests.lease_harness import ForcedStart, AUTO_VARIABLE, OWNER, HookTestCase, row, sim


class OneFreeSlot(ForcedStart, HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def start_in(self, cwd_text, hook_folder=None):
        """Session start whose payload's `cwd` is exactly `cwd_text`, run in `hook_folder`."""
        return self.session_start(self.payload(cwd_text), cwd=hook_folder)

    def assertLeased(self, result, folder):
        """Exit 0, a context block, and the session's lease recording `folder`."""
        self.assertEqual(0, result.returncode, result.stderr)
        self.context_of(result)
        self.assertEqual(str(folder), self.lease_held_by(OWNER)["cwd"])

    def assertLeasedNothing(self, result):
        """Exit 0, nothing on standard output, no lease, and no `acquire` run."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)
        self.assertEqual([], self.stored_leases_of(OWNER))
        self.assertEqual([], self.acquire_calls())


# MARK: - R9 · a trailing `/` is not an ancestor (P11 "`<project>/` ... is `<project>`"; D4 "one of its four nearest ancestors")

class TrailingSlash(OneFreeSlot):

    def test_leases__when_the_marker_is_four_folders_up_and_the_cwd_ends_in_a_slash(self):
        """`pkg/Sources/Feature/Views/Rows/` with `Package.swift` in `pkg` leases — the `/` made detection read three ancestors, not four (P11; U3 check 5)"""
        self.given_project("pkg", marker="Package.swift")
        folder = self.given_folder("pkg", "Sources", "Feature", "Views", "Rows")

        result = self.start_in(str(folder) + "/")

        self.assertLeased(result, folder)

    def test_leases_nothing_and_returns_the_no_simulator_yet_block__when_auto_is_unset_five_folders_below_the_marker(self):
        """`pkg/Sources/Feature/Views/Rows/Cells/` with `ROBOLEASE_AUTO` unset: a plain start on demand leases nothing wherever the marker is, and returns C1 (S1; D2)"""
        self.given_project("pkg", marker="Package.swift")
        folder = self.given_folder("pkg", "Sources", "Feature", "Views", "Rows", "Cells")

        result = self.session_start(self.payload(str(folder) + "/"), env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNoSimulatorYetBlock(self.context_of(result))
        self.assertEqual(([], []), (self.stored_leases_of(OWNER), self.acquire_calls()))


# MARK: - R10 · `..` is taken lexically, no link resolved (P11 "lexically (`os.path.abspath`, no link is resolved) ... `<project>/sub/..` [is] `<project>`")

class DotDot(OneFreeSlot):

    def test_leases_in_the_project__when_the_cwd_is_a_missing_sub_then_dot_dot_then_the_project(self):
        """`<work>/sub/../ExampleApp`, `sub` not existing, is read as `<work>/ExampleApp` and leases (P11; U3 check 5 "A `cwd` of `<a>/sub/../<project>` is read as `<a>/<project>`")"""
        project = self.given_project("ExampleApp")

        result = self.start_in(os.path.join(str(self.work), "sub", "..", "ExampleApp"))

        self.assertLeased(result, project)

    def test_leases_in_the_project__when_the_cwd_is_a_link_then_dot_dot_then_the_project(self):
        """`<work>/link/../ExampleApp`, `link` pointing at `<work>/elsewhere/inner`, is read as `<work>/ExampleApp`: no link is resolved (P11 "no link is resolved"; U3 check 5)"""
        project = self.given_project("ExampleApp")
        os.symlink(str(self.given_folder("elsewhere", "inner")), str(self.work / "link"))

        result = self.start_in(os.path.join(str(self.work), "link", "..", "ExampleApp"))

        self.assertLeased(result, project)


# MARK: - R11 · a relative folder is made absolute (P11 "the folder is made absolute and normal"; D4 "else the hook script's own working folder")

class RelativeFolder(OneFreeSlot):

    def test_leases__when_the_cwd_is_relative_and_the_marker_is_four_folders_up_from_it(self):
        """`cwd` `Rows`, the hook running in `pkg/Sources/Feature/Views`, is that folder's `Rows`, four below `Package.swift` — read as it is, its ancestors are never reached (P11 "made absolute")"""
        self.given_project("pkg", marker="Package.swift")
        views = self.given_folder("pkg", "Sources", "Feature", "Views")
        folder = self.given_folder("pkg", "Sources", "Feature", "Views", "Rows")

        result = self.start_in("Rows", hook_folder=views)

        self.assertLeased(result, folder)


if __name__ == "__main__":
    unittest.main()
