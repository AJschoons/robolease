"""A `compact` start names the simulator its session id already holds (F1,
the Lead's decision (a)): on demand — `ROBOLEASE_AUTO` unset or any value but `off` and `force` — a
session start whose `source` is `compact` reads `robolease status --json` once, with the switch
start's limit. When the report shows a slot the session id holds — `owner` the payload's session id,
`state` `leased`, kind `ios-simulator` or none, `slot` a positive integer, and device id, owner and
runtime in their forms — it prints the compact block for the lowest such slot (026's D12: the
device, slot, runtime, owner and id, and `-destination id=<id>`; no `ROBOLEASE_DEVICE_ID`, `/clear` or
`/resume`), runs no `acquire` and exports no device. Otherwise, or when the report cannot be used, it
prints nothing, as a plain start does (026's D10). `force`, `off` and plain starts do not read
`status`.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake `ps`
first on PATH, a recording `robolease` and `bin/` behind them. `status`, and `acquire` where a test
names it, are answered by the recorder. The walk finds `claude` at pid 4101, and a held entry
carries pid evidence for it unless a test says otherwise. The block's words are the implementer's;
only 026's D12 facts are asserted (`assertCompactBlock`)."""
import json
import unittest

from tests.lease_harness import (
    ABSENT, AUTO_VARIABLE, CLOCK, EARLIER_ENV_LINE, GUARD_VARIABLE, KIND, OTHER_OWNER, OWNER, PHONE_UDID, RUNTIME,
    RUNTIME_VARIABLE, SERIAL, STARTED, HookTestCase, device_id, pid_evidence, row, sim, status_report, time_limit,
)

ZSH = "zsh"
COMPACT = "compact"
INHERIT = "--inherit"
STATUS_CALL = ["status", "--json"]
OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
PHONE_KIND = "ios-device"
ANDROID_KIND = "android-emulator"
# Text placed in an entry outside its form; none of it may reach standard output (assumed Q7).
MARK = "INJECTED"


def held_entry(pid, slot=2, n=2, **changes):
    """A `status --json` slot entry that `session-abc` holds: `ios-simulator`, `leased`, named
    `Example Sim <slot>` on `iOS 27.2`, device `device_id(n)`, pid evidence for `pid`. Each of
    `changes` replaces a key, or removes it when ABSENT."""
    entry = {"slot": slot, "kind": KIND, "name": "Example Sim %d" % slot, "runtime": RUNTIME, "state": "leased",
             "device_id": device_id(n), "owner": OWNER, "evidence": pid_evidence(pid)}
    for key, value in changes.items():
        if value is ABSENT:
            entry.pop(key, None)
        else:
            entry[key] = value
    return entry


def free_entry(slot=1, n=1):
    """A free `ios-simulator` slot's `status --json` entry."""
    return {"slot": slot, "kind": KIND, "name": "Example Sim %d" % slot, "runtime": RUNTIME, "state": "free",
            "device_id": device_id(n), "owner": None, "evidence": None}


def lease_line_of(entry):
    """The line `acquire` prints for a grant with `entry`'s slot, device id, name, runtime and owner:
    what `respond` turns into its granted block."""
    return json.dumps({"schema": 1, "slot": entry["slot"], "kind": KIND, "device_id": entry["device_id"],
                       "name": entry.get("name"), "runtime": entry["runtime"], "owner": entry["owner"],
                       "evidence": time_limit(43200), "cwd": "/work/app", "acquired_at": CLOCK,
                       "renewed_at": CLOCK, "state": "held", "releasing_at": None}) + "\n"


class CompactStarts(HookTestCase):
    """Slots 1 to 3 in the spec and listed; starts in `Empty`; the walk finds `claude` at 4101."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3))
        self.empty = self.given_folder("Empty")
        self.claude_pid = self.given_ancestors(ZSH, "claude")[1]
        self.ps.set_default_start(STARTED)

    def on_demand_env(self, **variables):
        """`hook_env()` on demand: `ROBOLEASE_AUTO`, `ROBOLEASE_RUNTIME` and `ROBOLEASE_GUARD` unset
        unless named."""
        for name in (AUTO_VARIABLE, RUNTIME_VARIABLE, GUARD_VARIABLE):
            variables.setdefault(name, None)
        return self.hook_env(**variables)

    def start(self, source=COMPACT, owner=OWNER, env=None, **variables):
        """One session start in `Empty` with `source`, as `owner`."""
        return self.session_start(self.payload(self.empty, owner=owner, source=source),
                                  env=self.on_demand_env(**variables) if env is None else env, cwd=self.empty)

    def compact_start(self, owner=OWNER, env=None, **variables):
        return self.start(COMPACT, owner=owner, env=env, **variables)

    def given_status_shows(self, *entries, exit_code=0):
        self.given_status_answer_only(*entries, exit_code=exit_code)

    def assertCompactBlockFor(self, result, entry, named=True):
        """026's D12 (K1): the block for `entry`'s lease — its device id, slot, runtime and owner, and
        its name when `named` — with no `ROBOLEASE_DEVICE_ID`, `/clear` or `/resume`."""
        return self.assertCompactBlock(result, entry["device_id"], entry["slot"], entry["runtime"], entry["owner"],
                                       name=entry["name"] if named else None)


# MARK: - R1 · a compact start whose session id holds a simulator gets the compact block (026's D12)

class HeldSimulator(CompactStarts):

    def setUp(self):
        super().setUp()
        self.held = held_entry(self.claude_pid)
        self.given_status_shows(free_entry(), self.held)

    def test_names_the_held_devices_name_slot_runtime_owner_and_id__when_the_session_id_holds_slot_2(self):
        """slot 2 leased to `session-abc`: one object, `hookSpecificOutput` alone, naming `Example Sim 2`, slot 2, `iOS 27.2`, `session-abc` and `device_id(2)` — otherwise a compacted agent cannot see its device (F1.1; Contract "prints the base `GRANTED_CONTEXT` for that simulator")"""
        result = self.compact_start()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["hookSpecificOutput"], sorted(self.printed_object(result)), result.stdout)
        context = self.context_of(result)
        for text in ("Example Sim 2", RUNTIME, OWNER, device_id(2)):
            with self.subTest(names=text):
                self.assertIn(text, context)
        self.assertRegex(context, r"\bslot 2\b")

    def test_names_the_held_lease_and_no_device_variable_clear_or_resume__when_the_session_id_holds_slot_2(self):
        """the block names slot 2's lease and `-destination id=<id>`, and holds none of `ROBOLEASE_DEVICE_ID`, `/clear` and `/resume` — no shell of this session may have received the id, and `/clear` keeps nothing outside the terminal CLI (F1.2; 026's D12)"""
        result = self.compact_start()

        self.assertCompactBlockFor(result, self.held)

    def test_runs_one_status_call_and_no_acquire__when_the_session_id_holds_slot_2(self):
        """the only `robolease` call is `status --json` — an `acquire` would renew or lease where the contract says only to read (F1.3; Contract "reads `status --json` once … runs no `acquire`")"""
        self.compact_start()

        self.assertEqual([STATUS_CALL], self.robolease_calls())

    def test_appends_only_the_owner_line_and_no_device_line__when_the_session_id_holds_slot_2(self):
        """the environment file keeps its line and gains the owner line alone, no `ROBOLEASE_DEVICE_ID` line — the export is left as on-demand starts leave it (F1.4; Contract "leaves the export unchanged"; assumed Q3)"""
        self.compact_start()

        self.assertEqual([EARLIER_ENV_LINE, OWNER_LINE], self.env_file_lines())

    def test_prints_what_an_unset_auto_prints__for_auto_values_other_than_off_and_force(self):
        """`ROBOLEASE_AUTO` `on`, `yes` and empty are on demand too: each prints the object a compact start with it unset prints — otherwise a set but meaningless value hides the device (F1.5; Context "unset or any value but `off`/`force`")"""
        printed = [(auto, self.printed_object(self.compact_start(**{AUTO_VARIABLE: auto})))
                   for auto in ("on", "yes", "")]

        expected = self.printed_object(self.compact_start())
        for auto, document in printed:
            with self.subTest(auto=auto):
                self.assertEqual(expected, document)


# MARK: - R2 · what counts as a held simulator

class WhatCountsAsHeld(CompactStarts):

    def assertBlockFor(self, entry, owner=OWNER):
        """The report shows a free slot 3 and `entry`; a compact start as `owner` prints the
        compact block for `entry` (026's D12)."""
        self.given_status_shows(free_entry(slot=3, n=3), entry)

        result = self.compact_start(owner=owner)

        self.assertCompactBlockFor(result, entry)

    def test_prints_the_block_for_the_held_lease__for_each_boundary_of_a_held_simulator(self):
        """no `kind`; a 64-character device id; a 64-character runtime; a 128-character owner that is the session id; slot 1: each is held — a check tighter than the forms hides a device the session holds (F1.6; Context "`kind` `ios-simulator` (or absent)", "in their forms")"""
        pid = self.claude_pid
        cases = (
            ("no kind", {"kind": ABSENT}, OWNER),
            ("device id of 64 characters", {"device_id": "A" * 64}, OWNER),
            ("runtime of 64 characters", {"runtime": "R" * 64}, OWNER),
            ("owner of 128 characters", {"owner": "s" * 128}, "s" * 128),
            ("slot 1", {"slot": 1, "name": "Example Sim 1", "device_id": device_id(1)}, OWNER),
        )
        for label, changes, owner in cases:
            with self.subTest(label):
                self.assertBlockFor(held_entry(pid, **changes), owner=owner)

    def test_prints_the_block_for_the_held_lease__when_it_has_time_limit_evidence(self):
        """slot 2 held by `session-abc` with time-limit evidence: the block for it — the session id, not the process, says whose lease it is (F1.7; assumed Q5; 026's D12)"""
        self.assertBlockFor(held_entry(self.claude_pid, evidence=time_limit(43200)))

    def test_prints_the_block_for_the_held_lease__when_the_held_slot_is_on_request(self):
        """slot 2 held by `session-abc` with `"on_request": true`: the block for it — printing nothing would hide a simulator the session holds (F1.9; assumed Q4; 026's D12)"""
        self.assertBlockFor(held_entry(self.claude_pid, on_request=True))

    def test_prints_the_block_without_the_name__when_the_name_is_outside_its_form(self):
        """slot 2 held, named `INJECTED/name`: the block for it, which leaves the name out, and no `INJECTED` printed — the name is text another session's spec supplied (F1.10; Context "`device=device_words(lease)`"; assumed Q7; 026's D12)"""
        entry = held_entry(self.claude_pid, name=MARK + "/name")
        self.given_status_shows(free_entry(), entry)

        result = self.compact_start()

        self.assertNotIn(MARK, result.stdout)
        self.assertCompactBlockFor(result, entry, named=False)


# MARK: - R3 · several held slots: the lowest one that qualifies

class SeveralHeld(CompactStarts):

    def test_names_the_lowest_held_slot__when_slots_3_and_2_are_both_held(self):
        """slots 3 and 2 both `session-abc`'s, slot 3 listed first: the block for slot 2, and `device_id(3)` not printed — one block must name one device, the same one each time (F1.11; Context "default: lowest slot"; assumed Q2)"""
        slot_2 = held_entry(self.claude_pid)
        self.given_status_shows(free_entry(), held_entry(self.claude_pid, slot=3, n=3), slot_2)

        result = self.compact_start()

        self.assertNotIn(device_id(3), result.stdout)
        self.assertCompactBlockFor(result, slot_2)

    def test_names_the_simulator_not_the_phone__when_the_session_also_holds_a_phone_on_a_lower_slot(self):
        """slot 1 an `ios-device` and slot 2 a simulator, both `session-abc`'s: the block for slot 2, and the phone's id not printed — the block is the simulator block (F1.12; Context "`kind` `ios-simulator` (or absent)")"""
        phone = held_entry(self.claude_pid, slot=1, kind=PHONE_KIND, name="Example Phone", device_id=PHONE_UDID)
        simulator = held_entry(self.claude_pid)
        self.given_status_shows(phone, simulator)

        result = self.compact_start()

        self.assertNotIn(PHONE_UDID, result.stdout)
        self.assertCompactBlockFor(result, simulator)

    def test_names_the_good_slot_and_prints_nothing_of_the_other__when_a_lower_slot_is_outside_its_forms(self):
        """slot 1 `session-abc`'s with device id, runtime and name carrying `INJECTED` outside their forms, slot 2 good: the block for slot 2, no `INJECTED` printed (F1.13; Context "in their forms"; assumed Q7)"""
        bad = held_entry(self.claude_pid, slot=1, n=1, name=MARK + "/name", runtime=MARK + "/runtime",
                         device_id=MARK + " device")
        good = held_entry(self.claude_pid)
        self.given_status_shows(bad, good)

        result = self.compact_start()

        self.assertNotIn(MARK, result.stdout)
        self.assertCompactBlockFor(result, good)


# MARK: - R4 · the session id holds no simulator: nothing printed, as a plain start (026's D10)

class NothingHeld(CompactStarts):

    def assertPrintsNothingFor(self, *entries, owner=OWNER):
        """The report shows a free slot 1 and `entries`; a compact start as `owner` runs no
        `acquire` and prints nothing, as a plain start does (026's D10)."""
        self.given_status_shows(free_entry(), *entries)
        before = len(self.acquire_calls())

        result = self.compact_start(owner=owner)

        self.assertEqual([], self.acquire_calls()[before:])
        self.assertNotIn(MARK, result.stdout)
        self.assertPrintsNothing(result)

    def test_prints_nothing_and_runs_no_acquire__when_slot_2_is_another_owners_lease_on_this_process(self):
        """slot 2 leased to `session-def`, its pid evidence naming this session's process: nothing printed — another id's device is not this session's (F1.14; Context "`owner` equal to the payload's `session_id`"; 026's D10)"""
        self.assertPrintsNothingFor(held_entry(self.claude_pid, owner=OTHER_OWNER))

    def test_prints_nothing__when_the_owner_differs_from_the_session_id_only_in_letter_case(self):
        """slot 2 leased to `SESSION-ABC`, the session id `session-abc`: nothing printed — owners are compared exactly (F1.15; Context "`owner` equal to the payload's `session_id`"; 026's D10)"""
        self.assertPrintsNothingFor(held_entry(self.claude_pid, owner=OWNER.upper()))

    def test_prints_nothing__when_the_session_ids_slot_is_releasing_or_starting(self):
        """slot 2 `session-abc`'s but `releasing` or `starting`: nothing printed — the device is going back or not ready (F1.16; Context "`state` `leased`"; 026's D10)"""
        for state in ("releasing", "starting"):
            with self.subTest(state=state):
                self.assertPrintsNothingFor(held_entry(self.claude_pid, state=state))

    def test_prints_nothing__when_the_session_id_holds_only_a_phone(self):
        """`session-abc` holds only an `ios-device`, its other fields in form: nothing printed, the phone's id included (F1.17; Context "`kind` `ios-simulator` (or absent)"; 026's D10)"""
        self.given_status_shows(free_entry(), held_entry(self.claude_pid, slot=5, kind=PHONE_KIND,
                                                         name="Example Phone", device_id=PHONE_UDID))

        result = self.compact_start()

        self.assertNotIn(PHONE_UDID, result.stdout)
        self.assertPrintsNothing(result)

    def test_prints_nothing__when_the_session_id_holds_only_an_android_emulator(self):
        """`session-abc` holds only an `android-emulator`, its other fields in form: nothing printed (F1.18; Context "`kind` `ios-simulator` (or absent)"; 026's D10)"""
        self.assertPrintsNothingFor(held_entry(self.claude_pid, slot=11, kind=ANDROID_KIND, name="Example_AVD_1",
                                               device_id=SERIAL))

    def test_prints_nothing__when_every_slot_is_free(self):
        """slots 1 and 2 free: nothing printed (F1.19; 026's D10 "finds nothing held prints nothing"). Declared guard: no single
        edit reddens it; it guards against a free slot being named as the session's device"""
        self.assertPrintsNothingFor(free_entry(slot=2, n=2))

    def test_runs_one_status_call_and_no_acquire__when_nothing_is_held(self):
        """slot 2 another owner's: the only `robolease` call is `status --json` (F1.19a; Contract "reads `status --json` once … runs no `acquire`")"""
        self.given_status_shows(free_entry(), held_entry(self.claude_pid, owner=OTHER_OWNER))

        self.compact_start()

        self.assertEqual([STATUS_CALL], self.robolease_calls())


# MARK: - R2 · an entry outside its forms is not held, and none of it is printed

class EntriesOutsideTheirForms(CompactStarts):

    def assertPrintsNothingOf(self, field, values):
        """For each value: slot 2, `session-abc`'s, carries it as `field`; a compact start prints
        nothing (026's D10), so no `INJECTED` (assumed Q7)."""
        for value in values:
            with self.subTest(value=value):
                self.given_status_shows(free_entry(), held_entry(self.claude_pid, **{field: value}))

                result = self.compact_start()

                self.assertNotIn(MARK, result.stdout)
                self.assertPrintsNothing(result)

    def test_prints_nothing__for_a_device_id_outside_its_form(self):
        """`device_id` with a space, of 65 characters, or null: nothing printed — the block would aim tools at text another process wrote (F1.20; Context "`device_id` … in their forms"; assumed Q7; 026's D10)"""
        self.assertPrintsNothingOf("device_id", (MARK + " device", MARK + "0" * 57, None))

    def test_prints_nothing__for_a_runtime_outside_its_form(self):
        """`runtime` with a `/`, of 65 characters, or null: nothing printed (F1.20; Context "the runtime check `usable_lease` uses"; assumed Q7; 026's D10)"""
        self.assertPrintsNothingOf("runtime", (MARK + "/runtime", MARK + "r" * 57, None))

    def test_prints_nothing__when_the_matching_owner_is_outside_the_owner_form(self):
        """session id `session abc` and slot 2 leased to `session abc`: nothing printed — an owner outside its form is never printed as one (F1.21; Context "`owner` … in their forms"; 026's D10)"""
        owner = "session abc"
        self.given_status_shows(free_entry(), held_entry(self.claude_pid, owner=owner))

        result = self.compact_start(owner=owner)

        self.assertPrintsNothing(result)

    def test_prints_nothing__when_the_slot_is_not_a_positive_integer(self):
        """`slot` `"2"`, 0, true or null on `session-abc`'s entry: nothing printed — the block names the slot as a number (F1.22; assumed Q6; 026's D10)"""
        for slot in ("2", 0, True, None):
            with self.subTest(slot=slot):
                self.given_status_shows(free_entry(), dict(held_entry(self.claude_pid), slot=slot))

                self.assertPrintsNothing(self.compact_start())

    def test_prints_nothing__when_the_slot_entries_are_not_objects(self):
        """`slots` holding `"INJECTED"` and `["INJECTED"]`: nothing printed (F1.23; Context "a non-dict/non-list shape counts as 'nothing found'"; 026's D10)"""
        self.given_answer_for("status", json.dumps({"schema": 1, "slots": [MARK, [MARK]]}) + "\n")

        result = self.compact_start()

        self.assertNotIn(MARK, result.stdout)
        self.assertPrintsNothing(result)


# MARK: - R5 · a `status` that cannot be used: nothing printed, no `acquire` (026's D10)

class StatusUnusable(CompactStarts):

    def test_prints_nothing_and_runs_no_acquire__when_status_exits_1_or_4(self):
        """`status` exits 1 or 4, its report showing slot 2 held by `session-abc`: nothing printed, no `acquire` — a failed read is not a lease (F1.24; 026's D10)"""
        for exit_code in (1, 4):
            with self.subTest(exit_code=exit_code):
                self.given_status_shows(free_entry(), held_entry(self.claude_pid), exit_code=exit_code)
                before = len(self.acquire_calls())

                result = self.compact_start()

                self.assertEqual([], self.acquire_calls()[before:])
                self.assertPrintsNothing(result)

    def test_prints_nothing_and_runs_no_acquire__when_the_report_cannot_be_read(self):
        """exit 0 with text that is not JSON, nothing, `[]`, an object with no `slots`, or `slots` not a list: nothing printed, no `acquire` (F1.25; Context "unparseable JSON, or a non-dict/non-list shape"; 026's D10)"""
        for printed in ("not json\n", "", "[]\n", '{"schema": 1}\n', '{"schema": 1, "slots": {}}\n'):
            with self.subTest(printed=printed):
                self.given_answer_for("status", printed)
                before = len(self.acquire_calls())

                result = self.compact_start()

                self.assertEqual([], self.acquire_calls()[before:])
                self.assertPrintsNothing(result)

    def test_prints_nothing_and_runs_no_acquire__when_status_outlasts_its_limit(self):
        """limit 0.5 s by the seam, `status` answering slot 2 held after 3 s: nothing printed, no `acquire` — a hung `robolease` must not hold the session start (F1.26; Contract "with a 10 s limit, as the switch start does"; Context "`_ROBOLEASE_HOOK_STATUS_TIMEOUT`")"""
        self.given_hook_status_limit(0.5)
        self.given_answer_for("status", json.dumps(status_report(free_entry(), held_entry(self.claude_pid))) + "\n",
                              delay=3)

        result = self.compact_start()

        self.assertEqual([], self.acquire_calls())
        self.assertPrintsNothing(result)

    def test_prints_nothing__when_robolease_is_not_on_path(self):
        """no `robolease` on PATH: nothing printed, as a plain start, not a "not found" message (F1.26a; Context "an `OSError` … counts as 'nothing found'"; 026's D10)"""
        env = self.hook_env_without_robolease(**{AUTO_VARIABLE: None, RUNTIME_VARIABLE: None, GUARD_VARIABLE: None})

        result = self.compact_start(env=env)

        self.assertPrintsNothing(result)

    def test_prints_the_block_for_the_held_lease__when_status_answers_after_2_seconds_under_the_default_limit(self):
        """no seam, `status` answering slot 2 held after 2 s: the block for it — a limit shorter than 10 s drops a slow but good report (F1.26b; Contract "a 10 s limit"; 026's D12)"""
        held = held_entry(self.claude_pid)
        self.given_answer_for("status", json.dumps(status_report(free_entry(), held)) + "\n", delay=2)

        result = self.compact_start()

        self.assertCompactBlockFor(result, held)


# MARK: - R6 · on demand with the guard off

class GuardOff(CompactStarts):

    def test_prints_what_it_prints_with_the_guard_on__when_the_session_id_holds_a_simulator(self):
        """`ROBOLEASE_GUARD=off`, slot 2 held by `session-abc`: the block for it, the object printed with the guard on — the start hook does not read `ROBOLEASE_GUARD` (F1.27; 026's D10, D12, K1 "with the guard on and off")"""
        held = held_entry(self.claude_pid)
        self.given_status_shows(free_entry(), held)

        result = self.compact_start(**{GUARD_VARIABLE: "off"})

        self.assertCompactBlockFor(result, held)
        self.assertEqual(self.printed_object(self.compact_start()), self.printed_object(result))

    def test_prints_nothing_and_runs_no_acquire__when_nothing_is_held(self):
        """`ROBOLEASE_GUARD=off`, every slot free: exit 0, nothing printed, no `acquire` (F1.27a; 026's D10 "with the guard on or off")"""
        self.given_status_shows(free_entry(), free_entry(slot=2, n=2))

        result = self.compact_start(**{GUARD_VARIABLE: "off"})

        self.assertEqual((0, "", []), (result.returncode, result.stdout, self.acquire_calls()), result.stderr)


# MARK: - R7 · `force`, `off` and plain starts are unaffected by the compact branch

class ForceOffAndPlainStarts(CompactStarts):

    def setUp(self):
        super().setUp()
        self.held = held_entry(self.claude_pid)
        self.given_status_shows(free_entry(), self.held)

    def test_runs_one_acquire_and_no_status__for_force_at_a_compact_start(self):
        """`force`, `compact`: the only `robolease` call is one `acquire`, with no `--inherit` (F1.28; Context "Under `force` a compact start already runs `acquire`")"""
        self.given_answer_for("acquire", lease_line_of(self.held))

        self.compact_start(**{AUTO_VARIABLE: "force"})

        calls = self.robolease_calls()
        self.assertEqual(["acquire"], [argv[0] for argv in calls], calls)
        self.assertNotIn(INHERIT, calls[0])

    def test_prints_nothing_and_runs_nothing__for_off_at_a_compact_start(self):
        """`off` and `OFF`, `compact`, slot 2 held: exit 0, nothing printed, no `robolease` call, the owner line alone (F1.29; Context "Under `off` it prints nothing"; S3)"""
        for auto in ("off", "OFF"):
            with self.subTest(auto=auto):
                self.given_env_file_text(EARLIER_ENV_LINE + "\n")

                result = self.compact_start(**{AUTO_VARIABLE: auto})

                self.assertEqual((0, "", [], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (result.returncode, result.stdout, self.robolease_calls(), self.env_file_lines()),
                                 result.stderr)

    def test_reads_no_status_and_prints_nothing__for_a_startup_fork_or_sourceless_start(self):
        """`startup`, `fork` and no `source`, slot 2 held by `session-abc`: no `robolease` call, nothing printed — a `status` read at every plain start costs time for nothing (F1.30; S1; 026's D10)"""
        for source in ("startup", "fork", ABSENT):
            with self.subTest(source=source):
                before = len(self.robolease_calls())

                result = self.start(source)

                self.assertEqual([], self.robolease_calls()[before:])
                self.assertPrintsNothing(result)


if __name__ == "__main__":
    unittest.main()
