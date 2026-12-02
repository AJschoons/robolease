"""Session start names its owner on every path (P9, 004's D9 as amended; U3 checks 1 and 2): with
`CLAUDE_ENV_FILE` set and a `session_id` in the owner form, the environment file gains
`export ROBOLEASE_OWNER=<session_id>` whether or not a device is granted — leasing turned off, a
folder that is not an iOS project, any exit status of `acquire`, a lease line outside its forms,
no `robolease` on PATH. Only a grant also writes `ROBOLEASE_DEVICE_ID`. A `session_id` outside
the form, or none, writes no line. A file that is not empty and does not end in a newline gets a
newline first.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. The environment file holds
`export EXAMPLE_EARLIER=1` and a newline unless a test says otherwise. The grant and exit 3 rows
of check 1 are `tests.test_session_start_grant.EnvironmentFile`'s; the no-spec and
lease-line rows are the two tests check 7 rewrites.

A start in `OrchardApp` leases only with `ROBOLEASE_AUTO=force` (S1, S2),
which every test here sets unless it names the variable; a start in `notes` runs with it unset, a
plain start on demand that leases nothing."""
import unittest

from tests.lease_harness import (
    ForcedStart, AUTO_VARIABLE, EARLIER_ENV_LINE, OWNER, RUNTIME_VARIABLE, HookTestCase, device_id, row, sim,
)

OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
LONGEST_OWNER = "s" * 128
TOO_LONG_OWNER = "s" * 129


class OneSlotInOrchardApp(ForcedStart, HookTestCase):
    """Slot 1, `Example Sim 1`, listed and free; `OrchardApp` is an iOS project folder and `notes`
    a folder with no marker."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("OrchardApp")
        self.plain = self.given_folder("notes")

    def start_in(self, folder, owner=OWNER, env=None):
        return self.session_start(self.payload(folder, owner=owner), env=env)


# MARK: - R1 · the owner line on every path that leases nothing (P9 "appends `export ROBOLEASE_OWNER=<session_id>` on every path")

class OwnerLineWithoutADevice(OneSlotInOrchardApp):

    def test_appends_only_the_owner_line__when_auto_is_off_in_an_ios_project(self):
        """`ROBOLEASE_AUTO=off` still names the owner — the session could not acquire by hand as itself (P9 "`ROBOLEASE_AUTO=off`"; U3 check 1)"""
        self.start_in(self.project, env=self.hook_env(**{AUTO_VARIABLE: "off"}))

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_appends_only_the_owner_line__in_a_folder_with_no_marker(self):
        """a folder that is not an iOS project still names the owner — the session could not acquire by hand as itself (P9 "a folder that is not an iOS project"; U3 check 1). With `ROBOLEASE_AUTO` unset, a plain start on demand (S1)"""
        self.start_in(self.plain, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_appends_only_the_owner_line__when_the_store_cannot_be_opened(self):
        """exit 5 from `acquire` still names the owner, and no device line (P9 "any exit status of `acquire`"; U3 check 1)"""
        self.given_store()
        self.given_unopenable(self.store_path)

        self.start_in(self.project)

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_appends_only_the_owner_line__when_acquire_refuses_the_runtime(self):
        """exit 2 from `acquire`, for `ROBOLEASE_RUNTIME=26.5;x`, still names the owner (P9 "any exit status of `acquire`")"""
        self.start_in(self.project, env=self.hook_env(**{RUNTIME_VARIABLE: "26.5;x"}))

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_appends_only_the_owner_line__when_robolease_is_not_on_path(self):
        """no `robolease` on PATH still names the owner — it is what the person would acquire as once it is installed (P9 "and no `robolease` on `PATH`"; U3 check 1)"""
        self.start_in(self.project, env=self.hook_env_without_robolease())

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())


# MARK: - R2 · only a session_id in the owner form is written (P9 "in the owner form (1 to 128 of `[A-Za-z0-9._:-]`) ... A `session_id` outside the form writes no line")

class OwnerForm(OneSlotInOrchardApp):

    def test_appends_the_owner_line__for_a_session_id_of_128_characters(self):
        """128 characters is the longest owner the form allows, and it is written (P9 "1 to 128")"""
        self.start_in(self.plain, owner=LONGEST_OWNER, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([EARLIER_ENV_LINE, "export ROBOLEASE_OWNER=%s" % LONGEST_OWNER], self.env_file_lines())

    def test_writes_no_line__for_a_session_id_of_129_characters(self):
        """129 characters is outside the form: nothing is written (P9 "1 to 128"; "A `session_id` outside the form writes no line")"""
        self.start_in(self.plain, owner=TOO_LONG_OWNER, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())

    def test_writes_no_line__for_the_session_id_bad_owner(self):
        """`bad owner!` holds a space and a `!`: nothing is written — a shell metacharacter would run in the session's every command (P9 "A `session_id` outside the form writes no line"; U3 check 1)"""
        self.start_in(self.project, owner="bad owner!")

        self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())

    def test_writes_no_line__for_a_missing_empty_or_numeric_session_id(self):
        """no `session_id`, `""` and `5` name no owner, so nothing is written (P9 "the payload's `session_id` is in the owner form"; D6 "A usable `session_id` is a JSON string that is not empty"; U3 check 1)"""
        for document in ({"cwd": str(self.project)},
                         {"session_id": "", "cwd": str(self.project)},
                         {"session_id": 5, "cwd": str(self.project)}):
            with self.subTest(document=document):
                self.session_start(document)

                self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())

    def test_writes_no_line__for_a_payload_that_is_not_json(self):
        """text that is not JSON has no `session_id`: nothing is written (P9; D2; U3 check 1 "No usable `session_id` writes no line")"""
        self.session_start("not json")

        self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())


# MARK: - R3 · a newline before the line when the file does not end in one (P9 "When the file is not empty and does not end in a newline, a newline is written first")

class TheFilesLastNewline(OneSlotInOrchardApp):

    def test_holds_two_lines_the_second_the_owner_line__when_the_file_has_no_final_newline(self):
        """`export EXAMPLE_EARLIER=1` with no newline and the owner line stay two lines — joined, the session would export `1export` and no owner (P9; U3 check 2)"""
        self.given_env_file_text(EARLIER_ENV_LINE)

        self.start_in(self.plain, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_gains_no_empty_line__when_the_file_ends_in_a_newline(self):
        """a file that ends in a newline gets the owner line straight after it (P9 "does not end in a newline, a newline is written first"; U3 check 2)"""
        self.given_env_file_text(EARLIER_ENV_LINE + "\n")

        self.start_in(self.plain, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_gains_no_empty_first_line__when_the_file_is_empty(self):
        """an empty file's first line is the owner line (P9 "When the file is not empty"; U3 check 2)"""
        self.given_env_file_text("")

        self.start_in(self.plain, env=self.hook_env(**{AUTO_VARIABLE: None}))

        self.assertEqual([OWNER_LINE], self.env_file_lines())

    def test_keeps_the_earlier_line_whole_and_appends_both_lines__after_a_grant_when_the_file_has_no_final_newline(self):
        """a grant after a file with no final newline leaves `export EXAMPLE_EARLIER=1` whole and adds the owner and device lines (P9; the device line; order between the two assumed Q1)"""
        self.given_env_file_text(EARLIER_ENV_LINE)

        self.start_in(self.project)

        lines = self.env_file_lines()
        self.assertEqual(EARLIER_ENV_LINE, lines[0])
        self.assertCountEqual([OWNER_LINE, "export ROBOLEASE_DEVICE_ID=%s" % device_id(1)], lines[1:])


if __name__ == "__main__":
    unittest.main()
