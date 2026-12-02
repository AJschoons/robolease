"""A session starts with nothing (S1 to S3, S5, S6; corrections K4 to K6): on
demand — `ROBOLEASE_AUTO` unset or any value but `off` and `force`, letter case ignored — a plain
start runs no `robolease` command in any folder, exports the owner and returns the "no simulator
yet" block (C1) with nothing for the person; `force` leases; `off`, and on demand
with the guard off, print nothing; a switch start on demand after a session that held nothing
runs no `acquire` and returns the same block (T2).

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake
`ps` first on PATH, a recording `robolease` and `bin/` behind them. `OrchardApp` holds
`App.xcodeproj`; `Empty` holds nothing. One ordinary slot is listed and free."""
import unittest

from tests.lease_harness import (
    ABSENT, AUTO_VARIABLE, EARLIER_ENV_LINE, GUARD_VARIABLE, OWNER, HookTestCase, device_id, row, sim,
)

DEVICE = device_id(1)
OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
DEVICE_LINE = "export ROBOLEASE_DEVICE_ID=%s" % DEVICE
ZSH = "zsh"
# Values of `ROBOLEASE_AUTO` that mean "on demand" (K6): unset, and any other text.
ON_DEMAND = (None, "on", "yes", "")
# Session ids that are text, not empty and hold no NUL, but are outside the owner form (K4).
OUT_OF_FORM_IDS = ("session abc", "s" * 129, "session/abc")


class OneFreeSlot(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.project = self.given_project("OrchardApp")
        self.empty = self.given_folder("Empty")

    def start(self, folder, auto=None, owner=OWNER, source="startup", **variables):
        """One session start in `folder`, with `ROBOLEASE_AUTO` `auto` (None: unset)."""
        variables[AUTO_VARIABLE] = auto
        return self.session_start(self.payload(folder, owner=owner, source=source), env=self.hook_env(**variables),
                                  cwd=folder)

    def assertOnlyContext(self, result):
        """Exit 0 and one object whose only key is `hookSpecificOutput`, for `SessionStart`: no
        `systemMessage`. Returns the context."""
        self.assertEqual(0, result.returncode, result.stderr)
        document = self.printed_object(result)
        self.assertEqual(["hookSpecificOutput"], sorted(document), result.stdout)
        self.assertEqual("SessionStart", document["hookSpecificOutput"].get("hookEventName"), result.stdout)
        return self.context_of(result)


# MARK: - S1 · a plain start on demand leases nothing and returns C1

class PlainStartOnDemand(OneFreeSlot):

    def test_returns_the_no_simulator_yet_block_and_no_system_message__in_an_ios_project(self):
        """`OrchardApp`, holding `App.xcodeproj`, `ROBOLEASE_AUTO` unset: one object with C1 as `additionalContext`, no `systemMessage`, exit 0 (S1; D16 C1; D17)"""
        context = self.assertOnlyContext(self.start(self.project))

        self.assertNoSimulatorYetBlock(context)

    def test_returns_the_no_simulator_yet_block_and_no_system_message__in_an_empty_folder(self):
        """`Empty`, `ROBOLEASE_AUTO` unset: the same shape and C1 (S1 "any folder, an iOS project or not")"""
        context = self.assertOnlyContext(self.start(self.empty))

        self.assertNoSimulatorYetBlock(context)

    def test_returns_the_same_block__in_an_ios_project_and_in_an_empty_folder(self):
        """the block does not depend on the folder (S1 "print the same block")"""
        in_project = self.context_of(self.start(self.project))
        in_empty = self.context_of(self.start(self.empty))

        self.assertEqual(in_project, in_empty)

    def test_runs_no_robolease_command_and_stores_no_lease__in_an_ios_project_or_an_empty_folder(self):
        """neither start runs `robolease`, and the store holds no lease for the session (S1 "No `robolease` command runs"; "lease nothing")"""
        for folder in (self.project, self.empty):
            with self.subTest(folder=folder.name):
                self.start(folder)

                self.assertEqual(([], []), (self.robolease_calls(), self.stored_leases_of(OWNER)))

    def test_appends_only_the_owner_line__in_an_ios_project(self):
        """the environment file keeps its line and gains `export ROBOLEASE_OWNER=session-abc` alone — no device line (S1 "`ROBOLEASE_OWNER` is exported")"""
        self.start(self.project)

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_returns_the_block_and_runs_nothing__for_auto_values_other_than_off_and_force(self):
        """`ROBOLEASE_AUTO` `on`, `yes` and empty are on demand too, in the iOS project (K6 "unset or any value but `off` and `force`")"""
        for auto in ON_DEMAND[1:]:
            with self.subTest(auto=auto):
                before = len(self.robolease_calls())
                context = self.assertOnlyContext(self.start(self.project, auto=auto))

                self.assertNoSimulatorYetBlock(context)
                self.assertEqual([], self.robolease_calls()[before:])

    def test_returns_the_block_and_runs_nothing__for_source_fork_or_none(self):
        """`fork` and no `source` are plain starts too (Language: "Plain start — a session start that is not a switch"; S1); `compact` reads status (tests.test_session_compact_start)"""
        for source in ("fork", ABSENT):
            with self.subTest(source=source):
                before = len(self.robolease_calls())
                context = self.assertOnlyContext(self.start(self.project, source=source))

                self.assertNoSimulatorYetBlock(context)
                self.assertEqual([], self.robolease_calls()[before:])


# MARK: - S1 with K4 · any usable session id gets C1; only one in the owner form is exported

class SessionIdOutsideTheOwnerForm(OneFreeSlot):

    def test_returns_the_block_and_runs_no_robolease_command__for_ids_outside_the_owner_form(self):
        """`session abc`, 129 letters and `session/abc` — text, not empty, no NUL — still get C1, and nothing runs (K4)"""
        for owner in OUT_OF_FORM_IDS:
            with self.subTest(owner=owner):
                context = self.assertOnlyContext(self.start(self.project, owner=owner))

                self.assertNoSimulatorYetBlock(context)
                self.assertEqual([], self.robolease_calls())

    def test_writes_no_line__for_ids_outside_the_owner_form(self):
        """no `ROBOLEASE_OWNER` line for an id outside the form (K4 "exported only for an id in the owner form")"""
        for owner in OUT_OF_FORM_IDS:
            with self.subTest(owner=owner):
                self.start(self.project, owner=owner)

                self.assertEqual([EARLIER_ENV_LINE], self.env_file_lines())

    def test_appends_the_owner_line__for_an_id_of_128_characters(self):
        """the longest id in the form is exported (K4; owner form 1 to 128 characters)"""
        owner = "s" * 128

        self.start(self.empty, owner=owner)

        self.assertEqual([EARLIER_ENV_LINE, "export ROBOLEASE_OWNER=%s" % owner], self.env_file_lines())


# MARK: - S2 · `force` leases at any start, in any folder

class Forced(OneFreeSlot):

    def test_runs_one_acquire_and_returns_the_granted_block__for_force_or_FORCE_in_an_empty_folder(self):
        """`force` and `FORCE` in `Empty`: one `acquire --owner session-abc --cwd <Empty>`, and a context naming the device (S2; D2 "letter case is ignored")"""
        for auto in ("force", "FORCE"):
            with self.subTest(auto=auto):
                self.given_store()
                before = len(self.acquire_calls())

                context = self.context_of(self.start(self.empty, auto=auto))

                self.assertEqual([["acquire", "--owner", OWNER, "--cwd", str(self.empty)]], self.acquire_calls()[before:])
                self.assertIn(DEVICE, context)

    def test_appends_the_owner_and_device_lines__for_force_in_an_empty_folder(self):
        """after the grant the file gains the owner line and `export ROBOLEASE_DEVICE_ID=<id>` (S2 "the `ROBOLEASE_DEVICE_ID` export on a grant")"""
        self.start(self.empty, auto="force")

        self.assertCountEqual([OWNER_LINE, DEVICE_LINE], self.env_file_lines()[1:])

    def test_runs_acquire_with_the_hook_scripts_own_folder__for_force_and_a_payload_with_no_cwd(self):
        """no `cwd` in the payload, the hook running in `Empty`: `--cwd <Empty>`, the fallback when the payload has no `cwd` (S2)"""
        document = self.payload(owner=OWNER)

        self.session_start(document, env=self.hook_env(**{AUTO_VARIABLE: "force"}), cwd=self.empty)

        self.assertEqual([["acquire", "--owner", OWNER, "--cwd", str(self.empty)]], self.acquire_calls())


# MARK: - S3 · `off` prints nothing and runs nothing

class Off(OneFreeSlot):

    def test_prints_nothing_runs_no_robolease_and_appends_only_the_owner_line__for_off_or_OFF_in_an_ios_project(self):
        """`off` and `OFF` in `OrchardApp`: exit 0, empty output, no `robolease` call, the owner line alone (S3)"""
        for auto in ("off", "OFF"):
            with self.subTest(auto=auto):
                self.given_env_file_text(EARLIER_ENV_LINE + "\n")

                result = self.start(self.project, auto=auto)

                self.assertEqual((0, "", [], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (result.returncode, result.stdout, self.robolease_calls(), self.env_file_lines()),
                                 result.stderr)


# MARK: - S6 (K5) · on demand with the guard off is as `off`

class OnDemandWithTheGuardOff(OneFreeSlot):

    def test_prints_nothing_runs_no_robolease_and_appends_only_the_owner_line__with_robolease_guard_off(self):
        """`ROBOLEASE_AUTO` unset and `ROBOLEASE_GUARD` `off` or `OFF`, in `OrchardApp`: as S3 — C1 would be false, since nothing leases at first need (K5, S6)"""
        for guard in ("off", "OFF"):
            with self.subTest(guard=guard):
                self.given_env_file_text(EARLIER_ENV_LINE + "\n")

                result = self.start(self.project, **{GUARD_VARIABLE: guard})

                self.assertEqual((0, "", [], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (result.returncode, result.stdout, self.robolease_calls(), self.env_file_lines()),
                                 result.stderr)


# MARK: - T2 · a switch start after holding nothing leases nothing

class SwitchStartOnDemand(OneFreeSlot):

    def setUp(self):
        super().setUp()
        self.claude_pid = self.given_ancestors(ZSH, "claude")[1]

    def test_runs_no_acquire_and_returns_the_no_simulator_yet_block__for_clear_or_resume_when_the_session_held_nothing(self):
        """`clear` and `resume` in `Empty`, `ROBOLEASE_AUTO` unset or `on`, an empty store and the session process found: no `acquire`, and one object holding C1 alone — `--inherit` with nothing to take over would lease a device the session never asked for (T2 "the session held nothing"; K6)"""
        for auto in (None, "on"):
            for source in ("clear", "resume"):
                with self.subTest(auto=auto, source=source):
                    self.given_store()
                    before = len(self.acquire_calls())

                    context = self.assertOnlyContext(self.start(self.empty, auto=auto, source=source))

                    self.assertEqual([], self.acquire_calls()[before:])
                    self.assertNoSimulatorYetBlock(context)


if __name__ == "__main__":
    unittest.main()
