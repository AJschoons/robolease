"""A session start that leases nothing prints nothing, and no block promises what `/clear` keeps
(026's U2 rows S1 to S6, K1 and K2; D10, D12, D13). On demand, a plain start, a compact start
that finds nothing held, and a switch start with nothing to take over print nothing on standard
output, with `ROBOLEASE_GUARD` on or off, and `ROBOLEASE_OWNER` is still exported. A compact start
whose session id holds a simulator prints a block that names it and `-destination id=<id>`, and holds
none of `ROBOLEASE_DEVICE_ID`, `/clear` and `/resume`. The block after `force` or a take-over keeps
`$ROBOLEASE_DEVICE_ID` and holds neither `/clear` nor `/resume`. `off`, and `force` with no grant,
are unchanged: their texts are pinned to the character below.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake `ps`
first on PATH, a recording `robolease` and `bin/` behind them. Slots 1 (`H`) and 2 (`X`) are in the
spec and listed. `OrchardApp` holds `App.xcodeproj`; `Empty` holds nothing. `ROBOLEASE_AUTO`,
`ROBOLEASE_RUNTIME` and `ROBOLEASE_GUARD` are unset unless a test names them. Where `status` or
`acquire` is answered by the recorder, the test says so; otherwise they run the checkout's
`robolease` on the scratch spec and store. The words of a block are the implementer's; only the
facts a row names are asserted."""
import json
import unittest

from tests.lease_harness import (
    ABSENT, AUTO_VARIABLE, CLOCK, EARLIER_ENV_LINE, GUARD_VARIABLE, KIND, OTHER_OWNER, OWNER, RUNTIME,
    RUNTIME_VARIABLE, STARTED, HookTestCase, device_id, lease, options_of, pid_evidence, row, sim, status_report,
    time_limit,
)

H = device_id(1)
X = device_id(2)
ZSH = "zsh"
OLD_OWNER = "session-old"
STATUS_CALL = ["status", "--json"]
INHERIT = "--inherit"
OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
DEVICE_PREFIX = "export ROBOLEASE_DEVICE_ID="
DEVICE_VARIABLE = "$ROBOLEASE_DEVICE_ID"
SWITCH_SOURCES = ("clear", "resume")

# The hook's exhausted, failed and unreadable-lease texts, pinned to the character (S6).
BASE_EXHAUSTED_CONTEXT = ("## RoboLease: no iOS simulator for this session\n\nThe device pool had no device free "
                          "for this session. Use no simulator: do not boot, create or run one, and tell the person "
                          "that no pool device was free. `robolease rules` prints the rules.")
BASE_EXHAUSTED_MESSAGE = "RoboLease: no pool simulator was free for this session, so it has none."
BASE_FAILED_MESSAGE = "RoboLease leased no device for this session: robolease acquire exited %d."
BASE_UNREADABLE_LEASE_MESSAGE = ("RoboLease leased a device for this session but could not read the lease, so the "
                                 "session was not told which device it is; robolease status shows it.")


def free_entry(slot, n):
    """A free `ios-simulator` slot's `status --json` entry."""
    return {"slot": slot, "kind": KIND, "name": "Example Sim %d" % slot, "runtime": RUNTIME, "state": "free",
            "device_id": device_id(n), "owner": None, "evidence": None}


def held_entry(slot=1, n=1, owner=OWNER, evidence=None):
    """A `status --json` entry for slot `slot`, `Example Sim <slot>`, device `device_id(n)` on `iOS 27.2`,
    `leased` to `owner` with `evidence`, time-limit evidence when None."""
    return {"slot": slot, "kind": KIND, "name": "Example Sim %d" % slot, "runtime": RUNTIME, "state": "leased",
            "device_id": device_id(n), "owner": owner,
            "evidence": time_limit(43200) if evidence is None else evidence}


def report_text(*entries):
    """`status --json`'s printed report holding `entries`."""
    return json.dumps(status_report(*entries)) + "\n"


def lease_line(slot, n, evidence):
    """The line `acquire` prints for a grant of slot `slot`, device `device_id(n)`, to `session-abc`."""
    return json.dumps({"schema": 1, "slot": slot, "kind": KIND, "device_id": device_id(n),
                       "name": "Example Sim %d" % slot, "runtime": RUNTIME, "owner": OWNER, "evidence": evidence,
                       "cwd": "/work/app", "acquired_at": CLOCK, "renewed_at": CLOCK, "state": "held",
                       "releasing_at": None}) + "\n"


class TwoSlots(HookTestCase):
    """Slots 1 and 2 in the spec and listed, shut down; `OrchardApp` and `Empty`; every pid has a
    readable start time."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.project = self.given_project("OrchardApp")
        self.empty = self.given_folder("Empty")
        self.ps.set_default_start(STARTED)

    def start(self, folder=None, source="startup", **variables):
        """One session start for `session-abc` in `folder` (`Empty` when None), with `source`;
        `ROBOLEASE_AUTO`, `ROBOLEASE_RUNTIME` and `ROBOLEASE_GUARD` unset unless named."""
        folder = self.empty if folder is None else folder
        for name in (AUTO_VARIABLE, RUNTIME_VARIABLE, GUARD_VARIABLE):
            variables.setdefault(name, None)
        return self.session_start(self.payload(folder, source=source), env=self.hook_env(**variables), cwd=folder)

    def given_fresh_env_file(self):
        """The environment file holds its one earlier line again."""
        self.given_env_file_text(EARLIER_ENV_LINE + "\n")

    def verbs_since(self, before):
        """The verb of every `robolease` call after the first `before`."""
        return [argv[0] for argv in self.robolease_calls()[before:]]

    def the_one_acquire(self):
        calls = self.acquire_calls()
        self.assertEqual(1, len(calls), calls)
        return calls[0]


# MARK: - S1 · a plain start on demand prints nothing, with the guard on or off

class PlainStart(TwoSlots):
    """Each subtest: `OrchardApp` or `Empty`; `source` `startup` or absent; `ROBOLEASE_GUARD` unset or `off`."""

    CASES = tuple((folder, source, guard) for folder in ("OrchardApp", "Empty") for source in ("startup", ABSENT)
                  for guard in (None, "off"))

    def folder_named(self, name):
        return self.project if name == "OrchardApp" else self.empty

    def test_prints_nothing__in_any_folder_with_or_without_a_source_and_the_guard_on_or_off(self):
        """S1: exit 0 and an empty standard output, no block and no message — sessions that have nothing to do with simulators are told nothing (026's D10 "prints nothing: no context block, no message for the person, with the guard on or off")"""
        for folder, source, guard in self.CASES:
            with self.subTest(folder=folder, source=source, guard=guard):
                result = self.start(self.folder_named(folder), source=source, **{GUARD_VARIABLE: guard})

                self.assertPrintsNothing(result)

    def test_runs_neither_acquire_nor_status_and_exports_the_owner__in_any_folder_with_or_without_a_source_and_the_guard_on_or_off(self):
        """S1: no `acquire` and no `status` call, and the environment file gains `export ROBOLEASE_OWNER=session-abc` alone, as at the base — a plain start must stay free and still let the session lease by hand as itself (026's D10 "`ROBOLEASE_OWNER` is still exported at every start"; S1 "no `acquire` and no `status` runs")"""
        for folder, source, guard in self.CASES:
            with self.subTest(folder=folder, source=source, guard=guard):
                self.given_fresh_env_file()
                before = len(self.robolease_calls())

                self.start(self.folder_named(folder), source=source, **{GUARD_VARIABLE: guard})

                verbs = self.verbs_since(before)
                self.assertEqual(([], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 ([verb for verb in verbs if verb in ("acquire", "status")], self.env_file_lines()))


# MARK: - S2 · a compact start that finds nothing held prints nothing

class CompactStartNothingHeld(TwoSlots):
    """Each subtest: `status` (answered by the recorder) shows every slot free; slot 1 leased to
    `session-def`; slot 1 leased to `session-abc` but `status` exits 1; or text that is not JSON."""

    CASES = (
        ("every slot free", report_text(free_entry(1, 1), free_entry(2, 2)), 0),
        ("slot 1 another session's", report_text(held_entry(owner=OTHER_OWNER), free_entry(2, 2)), 0),
        ("status exits 1", report_text(held_entry(), free_entry(2, 2)), 1),
        ("status prints no JSON", "not json\n", 0),
    )

    def test_prints_nothing__when_status_shows_nothing_held_by_the_session_id_or_cannot_be_read(self):
        """S2: exit 0 and an empty standard output — a compacted session that holds nothing is told nothing (026's D10 "leases nothing and finds nothing held prints nothing")"""
        for label, printed, exit_code in self.CASES:
            with self.subTest(label):
                self.given_answer_for("status", printed, exit_code=exit_code)

                result = self.start(source="compact")

                self.assertPrintsNothing(result)

    def test_runs_one_status_and_no_acquire__when_status_shows_nothing_held_by_the_session_id_or_cannot_be_read(self):
        """S2: the only `robolease` call is one `status --json` — an `acquire` would lease a device nobody asked for (S2 "one `status`, no `acquire`"; 026's D10 "the compact branch's `status` read … stay[s]")"""
        for label, printed, exit_code in self.CASES:
            with self.subTest(label):
                self.given_answer_for("status", printed, exit_code=exit_code)
                before = len(self.robolease_calls())

                self.start(source="compact")

                self.assertEqual([STATUS_CALL], self.robolease_calls()[before:])


# MARK: - S3 · a switch start with nothing to take over prints nothing

class SwitchStartNothingToTakeOver(TwoSlots):
    """Each subtest, at `clear` and at `resume`: the walk finds no session process (`zsh`, `bash`);
    or it finds `claude`, P, and `status` (answered by the recorder) shows every slot free, slot 2
    leased to `session-old` with another process's pid evidence, or slot 2 leased to `session-old`
    with time-limit evidence."""

    def cases(self):
        """(label, ancestors, status report) for each subtest; P is `claude`'s pid."""
        claude = self.given_ancestors(ZSH, "claude")[1]
        return (
            ("no session process", (ZSH, "bash"),
             report_text(free_entry(1, 1), held_entry(2, 2, owner=OLD_OWNER, evidence=pid_evidence(claude)))),
            ("every slot free", (ZSH, "claude"), report_text(free_entry(1, 1), free_entry(2, 2))),
            ("another process's pid evidence", (ZSH, "claude"),
             report_text(free_entry(1, 1), held_entry(2, 2, owner=OLD_OWNER, evidence=pid_evidence(claude + 1)))),
            ("time-limit evidence", (ZSH, "claude"),
             report_text(free_entry(1, 1), held_entry(2, 2, owner=OLD_OWNER))),
        )

    def test_prints_nothing__when_no_session_process_is_found_or_status_shows_no_lease_to_take_over(self):
        """S3: exit 0 and an empty standard output — a `/clear` of a session that held nothing tells it nothing (026's D10 "leases nothing and finds nothing held prints nothing")"""
        for label, ancestors, printed in self.cases():
            for source in SWITCH_SOURCES:
                with self.subTest(label, source=source):
                    self.given_ancestors(*ancestors)
                    self.given_answer_for("status", printed)

                    result = self.start(source=source)

                    self.assertPrintsNothing(result)

    def test_runs_no_acquire__when_no_session_process_is_found_or_status_shows_no_lease_to_take_over(self):
        """S3: no `acquire` call — `--inherit` with nothing to take over leases a device the session never asked for (S3 "no `acquire`"; 026's D10 "the switch branch's order stay[s]")"""
        for label, ancestors, printed in self.cases():
            for source in SWITCH_SOURCES:
                with self.subTest(label, source=source):
                    self.given_ancestors(*ancestors)
                    self.given_answer_for("status", printed)
                    before = len(self.robolease_calls())

                    self.start(source=source)

                    self.assertNotIn("acquire", self.verbs_since(before))


# MARK: - S4 · `off` prints nothing and runs nothing, at any source

class LeasingOff(TwoSlots):
    """`ROBOLEASE_AUTO=off`. The recorder would answer `status` with slot 1 held by `session-abc` and
    slot 2 held with `claude`'s pid evidence, and `acquire` with a grant of slot 2, were either run."""

    def setUp(self):
        super().setUp()
        claude = self.given_ancestors(ZSH, "claude")[1]
        self.given_answer_for("status", report_text(held_entry(),
                                                    held_entry(2, 2, owner=OLD_OWNER, evidence=pid_evidence(claude))))
        self.given_answer_for("acquire", lease_line(2, 2, pid_evidence(claude)))

    def test_prints_nothing_runs_nothing_and_exports_only_the_owner__for_off_at_any_source(self):
        """S4: `startup`, `compact`, `clear`, `resume`, `fork` and no `source`: exit 0, nothing printed, no `robolease` call, the owner line alone — as at the base (S4 "as at the base: nothing printed, nothing run but the owner export")"""
        for source in ("startup", "compact", "clear", "resume", "fork", ABSENT):
            with self.subTest(source=source):
                self.given_fresh_env_file()
                before = len(self.robolease_calls())

                result = self.start(source=source, **{AUTO_VARIABLE: "off"})

                self.assertEqual((0, "", [], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (result.returncode, result.stdout, self.robolease_calls()[before:],
                                  self.env_file_lines()),
                                 result.stderr)


# MARK: - S5 and K2 · `force` grants, exports and prints a block that keeps the variable and not /clear

class ForceGrant(TwoSlots):
    """`ROBOLEASE_AUTO=force`, a `startup` start in `Empty`; the walk finds no session process, and the
    checkout's `acquire` leases slot 1, `H`."""

    def force_start(self):
        return self.start(**{AUTO_VARIABLE: "force"})

    def test_runs_one_acquire_and_exports_the_owner_and_the_device__for_force(self):
        """S5: one `acquire --owner session-abc --cwd <Empty>`, and the environment file gains the owner line and `export ROBOLEASE_DEVICE_ID=H` — as at the base (S5 "the grant, the device id export")"""
        self.force_start()

        self.assertEqual(["acquire", "--owner", OWNER, "--cwd", str(self.empty)], self.the_one_acquire())
        self.assertCountEqual([OWNER_LINE, DEVICE_PREFIX + H], self.env_file_lines()[1:])

    def test_prints_one_object_holding_a_block_that_names_the_device__for_force(self):
        """S5: exit 0 and one object holding `hookSpecificOutput` alone, for `SessionStart`, whose block names `H` — as at the base but for the block's words (S5)"""
        result = self.force_start()

        self.assertEqual(0, result.returncode, result.stderr)
        document = self.printed_object(result)
        self.assertEqual((["hookSpecificOutput"], "SessionStart"),
                         (sorted(document), document["hookSpecificOutput"].get("hookEventName")), result.stdout)
        self.assertIn(H, self.context_of(result))

    def test_names_the_device_variable_and_neither_clear_nor_resume__in_the_block_after_force(self):
        """K2: the block holds `$ROBOLEASE_DEVICE_ID` and neither `/clear` nor `/resume` — the hook exported the id, and outside the terminal CLI `/clear` keeps nothing (026's D13 "keeps its `$ROBOLEASE_DEVICE_ID` clause", "No block says `/clear` or `/resume` keeps the device")"""
        context = self.context_of(self.force_start())

        self.assertIn(DEVICE_VARIABLE, context)
        self.assertEqual([], [text for text in ("/clear", "/resume") if text in context], context)


# MARK: - S5 and K2 · a switch start that takes a lease over

class TakeOverGrant(TwoSlots):
    """On demand; the walk finds `claude`, P; `status` (answered by the recorder) shows slot 2 leased
    to `session-old` with P's pid evidence, and `acquire` (answered too) grants slot 2, `X`."""

    def setUp(self):
        super().setUp()
        self.claude_pid = self.given_ancestors(ZSH, "claude")[1]
        evidence = pid_evidence(self.claude_pid)
        self.given_answer_for("status", report_text(free_entry(1, 1),
                                                    held_entry(2, 2, owner=OLD_OWNER, evidence=evidence)))
        self.given_answer_for("acquire", lease_line(2, 2, evidence))

    def test_runs_one_acquire_with_inherit_and_exports_the_owner_and_the_device__for_a_clear_that_takes_slot_2_over(self):
        """S5: one `acquire` with `--owner session-abc --cwd <Empty> --owner-pid P` and `--inherit`, and the environment file gains the owner line and `export ROBOLEASE_DEVICE_ID=X` — as at the base (S5 "a switch start that takes a lease over … the grant, the device id export")"""
        self.start(source="clear")

        argv = self.the_one_acquire()
        self.assertEqual((1, {"--owner": OWNER, "--cwd": str(self.empty), "--owner-pid": str(self.claude_pid)}),
                         (argv.count(INHERIT), options_of([word for word in argv if word != INHERIT])), argv)
        self.assertCountEqual([OWNER_LINE, DEVICE_PREFIX + X], self.env_file_lines()[1:])

    def test_prints_one_object_holding_a_block_that_names_the_device__for_a_clear_that_takes_slot_2_over(self):
        """S5: exit 0 and one object holding `hookSpecificOutput` alone, whose block names `X` — as at the base but for the block's words (S5)"""
        result = self.start(source="clear")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["hookSpecificOutput"], sorted(self.printed_object(result)), result.stdout)
        self.assertIn(X, self.context_of(result))

    def test_names_the_device_variable_and_neither_clear_nor_resume__in_the_block_after_a_take_over(self):
        """K2: at `clear` and at `resume`, the block holds `$ROBOLEASE_DEVICE_ID` and neither `/clear` nor `/resume` — the promise is false outside the terminal CLI (026's D13 "the granted block after `force` or a take-over included")"""
        for source in SWITCH_SOURCES:
            with self.subTest(source=source):
                context = self.context_of(self.start(source=source))

                self.assertIn(DEVICE_VARIABLE, context)
                self.assertEqual([], [text for text in ("/clear", "/resume") if text in context], context)


# MARK: - S6 · `force` with no grant: as at the base, to the character

class ForceWithoutAGrant(TwoSlots):
    """`ROBOLEASE_AUTO=force`, a `startup` start in `Empty`."""

    def force_start(self):
        return self.start(**{AUTO_VARIABLE: "force"})

    def test_prints_the_bases_exhausted_block_and_message__when_no_device_is_free(self):
        """S6: slots 1 and 2 leased to `session-def`: `acquire` exits 3 and the object is the base's exhausted block and `systemMessage`, to the character (S6 "`force` with no device free … as at the base, to the character")"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER), lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

        result = self.force_start()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": BASE_EXHAUSTED_CONTEXT},
                          "systemMessage": BASE_EXHAUSTED_MESSAGE}, self.printed_object(result))

    def test_prints_the_bases_failed_message__when_acquire_exits_7(self):
        """S6: `acquire` (answered by the recorder) exits 7: the object is the base's failed `systemMessage` naming 7, to the character (S6 "`acquire` failing")"""
        self.given_answer_for("acquire", "", exit_code=7)

        result = self.force_start()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"systemMessage": BASE_FAILED_MESSAGE % 7}, self.printed_object(result))

    def test_prints_the_bases_unreadable_lease_message_and_exports_no_device__when_the_lease_line_cannot_be_read(self):
        """S6: `acquire` (answered by the recorder) exits 0 printing `not a lease`: the base's unreadable-lease `systemMessage`, to the character, and the owner line alone (S6 "a lease the hook cannot read")"""
        self.given_answer_for("acquire", "not a lease\n")

        result = self.force_start()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(({"systemMessage": BASE_UNREADABLE_LEASE_MESSAGE}, [EARLIER_ENV_LINE, OWNER_LINE]),
                         (self.printed_object(result), self.env_file_lines()))


# MARK: - K1 · a compact start whose session id holds H

class CompactStartHoldingH(TwoSlots):
    """On demand, `source` `compact`; `status` (answered by the recorder) shows slot 1, `H`,
    `Example Sim 1` on `iOS 27.2`, leased to `session-abc`, and slot 2 free. Each subtest:
    `ROBOLEASE_GUARD` unset or `off`."""

    def setUp(self):
        super().setUp()
        self.given_answer_for("status", report_text(held_entry(), free_entry(2, 2)))

    def test_names_the_device_slot_runtime_owner_and_destination_and_no_device_variable_clear_or_resume__with_the_guard_on_or_off(self):
        """K1: one object, `hookSpecificOutput` alone, whose block names `Example Sim 1`, slot 1, `iOS 27.2`, `session-abc`, `H` and `-destination id=H`, and holds none of `ROBOLEASE_DEVICE_ID`, `/clear` and `/resume` — no shell of this session received the id, and `/clear` keeps nothing outside the terminal CLI (026's D12; slot wording assumed Q1, name assumed Q2)"""
        for guard in (None, "off"):
            with self.subTest(guard=guard):
                result = self.start(source="compact", **{GUARD_VARIABLE: guard})

                self.assertCompactBlock(result, H, 1, RUNTIME, OWNER, name="Example Sim 1")

    def test_runs_one_status_and_no_acquire_and_exports_only_the_owner__with_the_guard_on_or_off(self):
        """K1: the only `robolease` call is one `status --json`, and the environment file gains the owner line alone — the export unchanged (K1 "one `status`, no `acquire`, the export unchanged"; 026's D10)"""
        for guard in (None, "off"):
            with self.subTest(guard=guard):
                self.given_fresh_env_file()
                before = len(self.robolease_calls())

                self.start(source="compact", **{GUARD_VARIABLE: guard})

                self.assertEqual(([STATUS_CALL], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (self.robolease_calls()[before:], self.env_file_lines()))


if __name__ == "__main__":
    unittest.main()
