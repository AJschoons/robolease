"""Whether session start leases (D3, D4; rows HS3 to HS10, HS17, HS20): `ROBOLEASE_AUTO` `off`
never, `force` always, anything else by detection, letter case ignored. Detection accepts a
folder when it or one of its four nearest ancestors holds a marker, or when it holds four or
fewer visible subfolders and one of them holds a marker; a folder that cannot be listed ends the
search as not a project.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. "Leases" means the store holds
a lease for the session and the hook printed a context block; "leases nothing" means no output,
no lease and no `acquire` run."""
import unittest

from tests.lease_harness import AUTO_VARIABLE, OWNER, HookTestCase, row, sim


class OneFreeSlot(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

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


# MARK: - R4 · ROBOLEASE_AUTO (D3 "`off` never, `force` always, unset or any other text by detection (D4). Letter case is ignored")

class AutoVariable(OneFreeSlot):

    def test_leases_nothing__when_auto_is_OFF_in_an_ios_project(self):
        """`ROBOLEASE_AUTO=OFF` leases nothing in a project — the person turned leasing off (D3; HS3; U1 check 3)"""
        project = self.given_project("ExampleApp")

        result = self.session_start(self.payload(project), env=self.hook_env(**{AUTO_VARIABLE: "OFF"}))

        self.assertLeasedNothing(result)

    def test_leases__when_auto_is_force_in_a_folder_with_no_marker(self):
        """`ROBOLEASE_AUTO=force` leases outside a project — the person asked for a device anyway (D3; HS10; U1 check 3)"""
        plain = self.given_folder("notes")

        result = self.session_start(self.payload(plain), env=self.hook_env(**{AUTO_VARIABLE: "force"}))

        self.assertLeased(result, plain)

    def test_leases__when_auto_is_Force_in_a_folder_with_no_marker(self):
        """`ROBOLEASE_AUTO=Force` is `force` — letter case is ignored (D3 "Letter case is ignored")"""
        plain = self.given_folder("notes")

        result = self.session_start(self.payload(plain), env=self.hook_env(**{AUTO_VARIABLE: "Force"}))

        self.assertLeased(result, plain)

    def test_leases_nothing__when_auto_is_unset_in_a_folder_with_no_marker(self):
        """unset, a folder with no marker leases nothing — every session on the machine would take a device (D3; HS9; U1 check 3)"""
        plain = self.given_folder("notes")

        result = self.session_start(self.payload(plain), env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertLeasedNothing(result)

    def test_leases_nothing__when_auto_is_other_text_in_a_folder_with_no_marker(self):
        """`ROBOLEASE_AUTO=on` detects, it does not force — only `force` leases outside a project (D3 "any other text by detection")"""
        plain = self.given_folder("notes")

        result = self.session_start(self.payload(plain), env=self.hook_env(**{AUTO_VARIABLE: "on"}))

        self.assertLeasedNothing(result)

    def test_leases__when_auto_is_other_text_in_an_ios_project(self):
        """`ROBOLEASE_AUTO=on` detects, it does not turn leasing off — only `off` does (D3 "any other text by detection")"""
        project = self.given_project("ExampleApp")

        result = self.session_start(self.payload(project), env=self.hook_env(**{AUTO_VARIABLE: "on"}))

        self.assertLeased(result, project)


# MARK: - R5 · a marker in the folder (D4; Language "Marker"; HS4)

class MarkerInTheFolder(OneFreeSlot):

    def test_leases__when_the_folder_holds_an_xcodeproj(self):
        """`App.xcodeproj` in the folder makes it a project — the ordinary app session gets no device (D4; HS4; U1 check 4)"""
        project = self.given_project("ExampleApp", marker="App.xcodeproj")

        result = self.session_start(self.payload(project))

        self.assertLeased(result, project)

    def test_leases__when_the_folder_holds_an_xcworkspace(self):
        """`App.xcworkspace` is a marker (Language "Marker": "a folder entry ending `.xcodeproj` or `.xcworkspace`")"""
        project = self.given_project("ExampleApp", marker="App.xcworkspace")

        result = self.session_start(self.payload(project))

        self.assertLeased(result, project)

    def test_leases__when_the_folder_holds_package_swift(self):
        """`Package.swift` is a marker — a Swift package session gets no device (Language "Marker": "or named `Package.swift`")"""
        project = self.given_project("ExamplePackage", marker="Package.swift")

        result = self.session_start(self.payload(project))

        self.assertLeased(result, project)

    def test_leases_nothing__when_names_only_start_like_a_marker(self):
        """`App.xcodeproj.zip` and `Package.swift.orig` are not markers — a backup would hand a device to a session that builds nothing (Language "Marker": "ending", "named")"""
        folder = self.given_folder("archive")
        (folder / "App.xcodeproj.zip").write_text("", encoding="utf-8")
        (folder / "Package.swift.orig").write_text("", encoding="utf-8")

        result = self.session_start(self.payload(folder))

        self.assertLeasedNothing(result)


# MARK: - R5 · a marker in one of the four nearest ancestors (D4; HS5, HS6)

class MarkerAbove(OneFreeSlot):

    def test_leases__when_the_marker_is_four_folders_up(self):
        """a `Package.swift` four folders up makes it a project — a session started deep in a package gets no device (D4 "one of its four nearest ancestors"; HS5; U1 check 4)"""
        self.given_project("pkg", marker="Package.swift")
        folder = self.given_folder("pkg", "Sources", "Feature", "Views", "Rows")

        result = self.session_start(self.payload(folder))

        self.assertLeased(result, folder)

    def test_leases_nothing__when_the_marker_is_five_folders_up(self):
        """a `Package.swift` five folders up is too far — the search would climb into unrelated folders (D4; HS6; U1 check 4)"""
        self.given_project("pkg", marker="Package.swift")
        folder = self.given_folder("pkg", "Sources", "Feature", "Views", "Rows", "Cells")

        result = self.session_start(self.payload(folder))

        self.assertLeasedNothing(result)


# MARK: - R5 · a marker in one of four or fewer visible subfolders (D4; HS7, HS8 cause J preserved)

class MarkerBelow(OneFreeSlot):

    def given_subfolders(self, *names, marked):
        """A folder `repo` holding subfolders `names`; `marked` holds `App.xcworkspace`."""
        repo = self.given_folder("repo")
        for name in names:
            self.given_folder("repo", name)
        (repo / marked / "App.xcworkspace").mkdir()
        return repo

    def test_leases__when_one_of_three_visible_subfolders_holds_a_marker(self):
        """three subfolders, one with `App.xcworkspace`: a project — a monorepo session gets no device (D4; HS7; U1 check 4)"""
        repo = self.given_subfolders("ios", "android", "web", marked="ios")

        result = self.session_start(self.payload(repo))

        self.assertLeased(result, repo)

    def test_leases__when_one_of_four_visible_subfolders_holds_a_marker(self):
        """four subfolders is still a project — the bound is "four or fewer" (D4 "four or fewer visible subfolders")"""
        repo = self.given_subfolders("ios", "android", "web", "docs", marked="ios")

        result = self.session_start(self.payload(repo))

        self.assertLeased(result, repo)

    def test_leases_nothing__when_one_of_five_visible_subfolders_holds_a_marker(self):
        """five subfolders is not a project — the bound is four (D4; HS8; U1 check 4)"""
        repo = self.given_subfolders("ios", "android", "web", "docs", "tools", marked="ios")

        result = self.session_start(self.payload(repo))

        self.assertLeasedNothing(result)

    def test_leases__when_four_visible_subfolders_and_a_hidden_one_include_a_marker(self):
        """a hidden subfolder is not counted — `.git` would push a four-folder repo past the bound (D4 "Visible means the name does not start with `.`"; U1 check 4)"""
        repo = self.given_subfolders("ios", "android", "web", "docs", ".git", marked="ios")

        result = self.session_start(self.payload(repo))

        self.assertLeased(result, repo)

    def test_leases_nothing__when_only_a_hidden_subfolder_holds_a_marker(self):
        """a marker inside a hidden subfolder does not count — a tool's cache folder would make any folder a project (D4 "one of them holds a marker", "them" the visible subfolders)"""
        repo = self.given_subfolders("docs", ".swiftpm", marked=".swiftpm")

        result = self.session_start(self.payload(repo))

        self.assertLeasedNothing(result)


# MARK: - R5 · the folder when the payload has no `cwd` (D4 "else the hook script's own working folder"; HS17)

class NoFolderInPayload(OneFreeSlot):

    def test_leases_with_the_hook_scripts_own_folder__when_the_payload_has_no_cwd(self):
        """no `cwd`: the hook script's own folder is detected and recorded — the session would get no device, or the wrong folder (D4; D6; HS17; U1 check 4)"""
        project = self.given_project("ExampleApp")

        result = self.session_start({"session_id": OWNER}, cwd=project)

        self.assertLeased(result, project)


# MARK: - R5 · a folder that cannot be listed (D4 "A folder that cannot be listed ends the search as 'not a project'"; HS20)

class UnlistableFolder(OneFreeSlot):

    def test_leases_nothing__when_the_folder_cannot_be_listed(self):
        """an unlistable folder is not a project, though its parent holds a marker — the search does not go on past it (D4; HS20; U1 check 4)"""
        self.given_project("ExampleApp")
        locked = self.given_folder("ExampleApp", "locked")
        self.given_unlistable(locked)

        result = self.session_start(self.payload(locked))

        self.assertLeasedNothing(result)

    def test_leases_nothing__when_an_ancestor_below_the_marker_cannot_be_listed(self):
        """an unlistable ancestor ends the search: the marker above it is not checked (HS20 "ancestors above the unlistable one are not checked"; D4)"""
        self.given_project("ExampleApp", marker="Package.swift")
        folder = self.given_folder("ExampleApp", "locked", "Sources")
        self.given_unlistable(self.work / "ExampleApp" / "locked")

        result = self.session_start(self.payload(folder))

        self.assertLeasedNothing(result)


if __name__ == "__main__":
    unittest.main()
