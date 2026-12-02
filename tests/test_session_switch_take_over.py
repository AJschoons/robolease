"""A switch start takes a held simulator over, and leases nothing when there is none (T1 to T5, T8, the hook script's `status` limit; corrections K5, K6, K8): on demand, a session
start whose `source` is `clear` or `resume` reads `robolease status --json` when the owner walk finds
the session's process, P, and runs `acquire --inherit` only when the report shows a slot to take
over: kind `ios-simulator` or none, not on request, `leased`, pid evidence for P, a device id in its
form, and an owner in its form. Otherwise it returns the "no simulator yet" block exactly as a plain
start does. At a switch, `force` runs `acquire --inherit`, when it finds the session's process, without reading `status`, and `off` runs nothing.

Every hook script runs as `/usr/bin/python3 <script> session-start` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`: the fake `xcrun` and the fake `ps`
first on PATH, a recording `robolease` and `bin/` behind them. `Empty` holds nothing. In the canned
suites `status` (and, where named, `acquire`) is answered by the recorder; the walk finds `claude`
at pid 4101. In `TakeOverFromTheStore` every verb runs the checkout's `robolease` on the scratch
store, and `claude` is this test's own live process."""
import json
import unittest

from tests.lease_harness import (
    ABSENT, AUTO_VARIABLE, CLOCK, EARLIER_ENV_LINE, GUARD_VARIABLE, KIND, OWNER, PHONE_UDID, RESTARTED, RUNTIME,
    RUNTIME_VARIABLE, STARTED, HookTestCase, device_id, lease, options_of, pid_evidence, row, sim, slot_entry,
    status_report,
)

OLD_OWNER = "session-old"
ZSH = "zsh"
INHERIT = "--inherit"
OWNER_LINE = "export ROBOLEASE_OWNER=%s" % OWNER
DEVICE_PREFIX = "export ROBOLEASE_DEVICE_ID="
# Text placed in an entry outside its form; none of it may reach standard output (T8).
MARK = "INJECTED"


def take_over_entry(pid, slot=2, n=2, **changes):
    """A `status --json` slot entry that is a slot to take over for `pid` (K8): `ios-simulator`,
    `leased` to `session-old` with pid evidence for `pid`, device `device_id(n)`. Each of `changes`
    replaces a key, or removes it when ABSENT."""
    entry = {"slot": slot, "kind": KIND, "name": "Example Sim %d" % slot, "runtime": RUNTIME, "state": "leased",
             "device_id": device_id(n), "owner": OLD_OWNER, "evidence": pid_evidence(pid)}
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


def lease_line(pid, slot=2, device=None):
    """The line `acquire` prints for a grant of `slot` to `session-abc`, with pid evidence for `pid`."""
    return json.dumps({"schema": 1, "slot": slot, "kind": KIND, "device_id": device or device_id(slot),
                       "name": "Example Sim %d" % slot, "runtime": RUNTIME, "owner": OWNER,
                       "evidence": pid_evidence(pid), "cwd": "/work/app", "acquired_at": CLOCK,
                       "renewed_at": CLOCK, "state": "held", "releasing_at": None}) + "\n"


class SwitchStarts(HookTestCase):
    """Starts in `self.empty`; `self.claude_pid` is the pid the walk finds. Subclasses set both."""

    def on_demand_env(self, **variables):
        """`hook_env()` on demand: `ROBOLEASE_AUTO`, `ROBOLEASE_RUNTIME` and `ROBOLEASE_GUARD` unset
        unless named."""
        for name in (AUTO_VARIABLE, RUNTIME_VARIABLE, GUARD_VARIABLE):
            variables.setdefault(name, None)
        return self.hook_env(**variables)

    def switch_start(self, source="clear", env=None, **variables):
        """One session start in `Empty` with `source`, under `session-abc`."""
        return self.session_start(self.payload(self.empty, source=source),
                                  env=self.on_demand_env(**variables) if env is None else env, cwd=self.empty)

    def plain_start_object(self, env=None):
        """The object a plain start (`startup`) in `Empty` prints under `env`: S1's."""
        result = self.session_start(self.payload(self.empty, source="startup"),
                                    env=self.on_demand_env() if env is None else env, cwd=self.empty)
        return self.printed_object(result)

    def forced_start_object(self, env=None):
        """The object a `force` plain start in `Empty` prints: the granted or refusal answer for whatever
        `acquire` gives it (S2)."""
        result = self.session_start(self.payload(self.empty, source="startup"),
                                    env=self.on_demand_env(**{AUTO_VARIABLE: "force"}) if env is None else env,
                                    cwd=self.empty)
        return self.printed_object(result)

    def assertS1Block(self, result, env=None):
        """Exit 0, and the printed object is the one a plain start prints under the same `env`, the
        C1 block (T2–T4 "The C1 block, as S1")."""
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(self.plain_start_object(env), self.printed_object(result))
        self.assertNoSimulatorYetBlock(self.context_of(result))

    def the_one_acquire(self, before=0):
        calls = self.acquire_calls()[before:]
        self.assertEqual(1, len(calls), calls)
        return calls[0]

    def assertTakeOverLine(self, argv, runtime=None):
        """T1's line: `acquire`, `--owner session-abc --cwd <Empty> --owner-pid P`, `--inherit` once,
        and `--runtime <runtime>` only when given; the words' order is not the behavior."""
        self.assertEqual(1, argv.count(INHERIT), argv)
        expected = {"--owner": OWNER, "--cwd": str(self.empty), "--owner-pid": str(self.claude_pid)}
        if runtime is not None:
            expected["--runtime"] = runtime
        self.assertEqual(("acquire", expected), (argv[0], options_of([word for word in argv if word != INHERIT])))


class CannedPool(SwitchStarts):
    """Slots 1 and 2 in the spec and listed; the walk finds `claude` at 4101, after `zsh`."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.empty = self.given_folder("Empty")
        self.claude_pid = self.given_ancestors(ZSH, "claude")[1]
        self.ps.set_default_start(STARTED)

    def given_status_shows(self, *entries, exit_code=0, gone_after=False):
        self.given_status_answer_only(*entries, exit_code=exit_code, gone_after=gone_after)

    def given_acquire_grants(self, slot=2, device=None):
        """`acquire` prints a grant of `slot` (device `device`, else `device_id(slot)`) and exits 0."""
        self.given_answer_for("acquire", lease_line(self.claude_pid, slot=slot, device=device))


# MARK: - T1 · a held simulator is taken over: the store after it (real `robolease`)

class TakeOverFromTheStore(SwitchStarts):
    """Slot 1 listed, shut down, free; slot 2 listed, booted, leased to `session-old` with the
    evidence the test gives. `claude` is this test's process, alive, started at `STARTED`."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.empty = self.given_folder("Empty")
        self.claude_pid = self.given_ancestors("claude")[0]
        self.ps.set_start(self.claude_pid, STARTED)

    def given_slot_2_held(self, evidence=None):
        """`session-old` holds slot 2 with `evidence`, time-limit evidence when None."""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OLD_OWNER, evidence=evidence, cwd=str(self.empty),
                               clock=CLOCK))

    def test_leaves_slot_2_leased_to_the_new_id_and_shuts_nothing_down__for_clear_or_resume(self):
        """slot 2 held with `claude`'s pid evidence: one `acquire --inherit`; `status` then shows slot 2 `leased` to `session-abc` and slot 1 free; nothing shut down — otherwise `/clear` loses the device or leases a second one (T1; D4)"""
        for source in ("clear", "resume"):
            with self.subTest(source=source):
                self.given_slot_2_held(pid_evidence(self.claude_pid, STARTED))
                before = len(self.acquire_calls())

                result = self.switch_start(source)

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn(INHERIT, self.the_one_acquire(before))
                _, status = self.status_json()
                self.assertEqual((("leased", OWNER), "free"),
                                 ((slot_entry(status, 2)["state"], slot_entry(status, 2)["owner"]),
                                  slot_entry(status, 1)["state"]))
                self.assertEqual([], self.shutdowns())

    def test_names_slot_2s_device_and_exports_it__after_the_take_over(self):
        """the block names slot 2's device and `session-abc`; the environment file's last line exports that device — otherwise the new session does not know which device it holds (T1 "the granted block … and the `ROBOLEASE_DEVICE_ID` export")"""
        self.given_slot_2_held(pid_evidence(self.claude_pid, STARTED))

        context = self.context_of(self.switch_start())

        self.assertIn(device_id(2), context)
        self.assertIn(OWNER, context)
        self.assertEqual(DEVICE_PREFIX + device_id(2), self.env_file_lines()[-1])

    def test_runs_no_acquire_and_returns_s1s_block__when_the_only_lease_has_time_limit_evidence(self):
        """slot 2 held by `session-old` with time-limit evidence: no `acquire`, S1's object, slot 2 still `session-old`'s — `--inherit` would grant a fresh device instead (T2 "it held only a time-limit lease")"""
        self.given_slot_2_held()

        result = self.switch_start()

        self.assertEqual([], self.acquire_calls())
        self.assertS1Block(result)
        self.assertEqual([(2, OLD_OWNER)], [(entry["slot"], entry["owner"]) for entry in self.stored_leases()])


# MARK: - T1 · the take-over's `acquire` line and answer

class TakeOverLine(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid))
        self.given_acquire_grants()

    def test_runs_one_acquire_with_owner_cwd_owner_pid_and_inherit_and_no_runtime__for_clear_or_resume(self):
        """`clear` and `resume`: exactly `--owner session-abc --cwd <Empty> --owner-pid 4101 --inherit` — without `--owner-pid` or `--inherit` nothing is taken over (T1; D8)"""
        for source in ("clear", "resume"):
            with self.subTest(source=source):
                before = len(self.acquire_calls())

                self.switch_start(source)

                self.assertTakeOverLine(self.the_one_acquire(before))

    def test_adds_runtime_only__when_robolease_runtime_is_set_and_not_empty(self):
        """`ROBOLEASE_RUNTIME` `iOS 27.2` adds `--runtime iOS 27.2`; empty adds nothing (T1 "with `--runtime` as D8"; D8 "set and not empty")"""
        for runtime, expected in (("iOS 27.2", "iOS 27.2"), ("", None)):
            with self.subTest(runtime=runtime):
                before = len(self.acquire_calls())

                self.switch_start(**{RUNTIME_VARIABLE: runtime})

                self.assertTakeOverLine(self.the_one_acquire(before), runtime=expected)

    def test_returns_the_bases_granted_answer__for_the_lease_acquire_printed(self):
        """the printed object is what a `force` start prints for the same lease line, naming slot 2's device, and the device is exported — the agent is told the device it now holds (T1; S2)"""
        result = self.switch_start()
        exported = self.env_file_lines()[-1]

        self.assertIn(device_id(2), self.context_of(result))
        self.assertEqual(DEVICE_PREFIX + device_id(2), exported)
        self.assertEqual(self.forced_start_object(), self.printed_object(result))


# MARK: - T1 with K8 · the edges of "a slot to take over"

class SlotsToTakeOver(CannedPool):

    def test_runs_one_acquire_with_inherit__for_each_boundary_of_a_slot_to_take_over(self):
        """no `kind`; `on_request` false; evidence with no `started`, or another `started`; a 64-character device id; a 128-character owner: each is taken over — the hook compares the pid only (K8; the forms)"""
        pid = self.claude_pid
        cases = (
            ("no kind", {"kind": ABSENT}, None),
            ("on_request false", {"on_request": False}, None),
            ("evidence with no started", {"evidence": {"type": "pid", "pid": pid}}, None),
            ("evidence started at another time", {"evidence": pid_evidence(pid, RESTARTED)}, None),
            ("device id of 64 characters", {"device_id": "A" * 64}, "A" * 64),
            ("owner of 128 characters", {"owner": "s" * 128}, None),
        )
        for label, changes, device in cases:
            with self.subTest(label):
                self.given_status_shows(free_entry(), take_over_entry(pid, **changes))
                self.given_acquire_grants(device=device)
                before = len(self.acquire_calls())

                self.switch_start()

                self.assertIn(INHERIT, self.the_one_acquire(before))


# MARK: - T2 · nothing to take over: no `acquire`, S1's block

class NothingToTakeOver(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_acquire_grants()

    def assertTakesNothing(self, *entries):
        self.given_status_shows(free_entry(), *entries)

        result = self.switch_start()

        self.assertEqual([], self.acquire_calls())
        self.assertS1Block(result)

    def test_runs_no_acquire_and_returns_s1s_block__when_the_only_pid_entry_is_a_physical_device(self):
        """the only entry with P's evidence is `ios-device`: no `acquire` — the session asked for hardware, not a simulator (T2 "a physical device"; K8)"""
        self.assertTakesNothing(take_over_entry(self.claude_pid, slot=5, kind="ios-device",
                                                device_id=PHONE_UDID))

    def test_runs_no_acquire_and_returns_s1s_block__when_the_only_pid_entry_is_on_request(self):
        """the only entry with P's evidence carries `"on_request": true`: no `acquire` — `--inherit` would lease a second device (T2 "an on-request slot"; K8; Landmines)"""
        self.assertTakesNothing(take_over_entry(self.claude_pid, on_request=True))

    def test_runs_no_acquire_and_returns_s1s_block__when_the_only_pid_entry_is_an_android_emulator(self):
        """the only entry with P's evidence is `android-emulator`: no `acquire` (K8 "`kind` `ios-simulator` or no `kind`")"""
        self.assertTakesNothing(take_over_entry(self.claude_pid, slot=11, kind="android-emulator",
                                                device_id="emulator-5600"))

    def test_runs_no_acquire_and_returns_s1s_block__when_the_pid_evidence_names_another_process(self):
        """a slot like T1's but with pid 4102: no `acquire` — another session's device is not this one's (K8 "`"pid": P`")"""
        self.assertTakesNothing(take_over_entry(self.claude_pid + 1))

    def test_runs_no_acquire_and_returns_s1s_block__when_the_pid_entry_is_starting_or_releasing(self):
        """P's evidence on a `starting` or `releasing` slot: no `acquire` (K8 "`state` `leased`"; K3)"""
        for state in ("starting", "releasing"):
            with self.subTest(state=state):
                self.assertTakesNothing(take_over_entry(self.claude_pid, state=state))


# MARK: - T3 · no session process: neither `status` nor `acquire`

class NoSessionProcess(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid))
        self.given_acquire_grants()

    def test_runs_no_robolease_command_and_returns_s1s_block__when_no_ancestor_is_the_session(self):
        """ancestors `zsh`, `bash`: no `robolease` call at all, S1's object — there is no pid to take a lease over by (T3)"""
        self.given_ancestors(ZSH, "bash")

        result = self.switch_start()

        self.assertEqual([], self.robolease_calls())
        self.assertS1Block(result)

    def test_runs_no_robolease_command_and_returns_s1s_block__when_ps_fails(self):
        """`ps` fails for the hook script's parent: as T3 (T3; G4 "or `ps` fails")"""
        self.ps.set_failing(self.given_ancestors(ZSH, "claude")[0])

        result = self.switch_start()

        self.assertEqual([], self.robolease_calls())
        self.assertS1Block(result)


# MARK: - T4 and the limit · a `status` that cannot be used: no `acquire`, S1's block

class StatusUnusable(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_acquire_grants()

    def test_returns_s1s_block__when_robolease_is_not_on_path(self):
        """no `robolease` on PATH: S1's object, not a "not found" message (T4 "`status` cannot run")"""
        env = self.hook_env_without_robolease(**{AUTO_VARIABLE: None, RUNTIME_VARIABLE: None, GUARD_VARIABLE: None})

        result = self.switch_start(env=env)

        self.assertS1Block(result, env=env)

    def test_runs_no_acquire_and_returns_s1s_block__when_status_exits_1_or_4(self):
        """`status` exits 1 or 4, its report showing a slot to take over: no `acquire`, S1's object (T4 "exits other than 0")"""
        for exit_code in (1, 4):
            with self.subTest(exit_code=exit_code):
                self.given_status_shows(free_entry(), take_over_entry(self.claude_pid), exit_code=exit_code)
                before = len(self.acquire_calls())

                result = self.switch_start()

                self.assertEqual([], self.acquire_calls()[before:])
                self.assertS1Block(result)

    def test_runs_no_acquire_and_returns_s1s_block__when_status_outlasts_its_limit(self):
        """limit 0.5 s by the seam, `status` answering after 3 s: no `acquire`, S1's object — a hung `robolease` must not hold the session start (T4 "outlasts 10 seconds"; "a 10-second limit behind a test seam")"""
        self.given_hook_status_limit(0.5)
        self.given_answer_for("status", json.dumps(status_report(free_entry(), take_over_entry(self.claude_pid))) + "\n",
                              delay=3)

        result = self.switch_start()

        self.assertEqual([], self.acquire_calls())
        self.assertS1Block(result)

    def test_runs_no_acquire_and_returns_s1s_block__when_the_report_cannot_be_read(self):
        """exit 0 with text that is not JSON, nothing, `[]`, an object with no `slots`, or `slots` not a list: no `acquire`, S1's object (T4 "a report that cannot be read")"""
        for printed in ("not json\n", "", "[]\n", '{"schema": 1}\n', '{"schema": 1, "slots": {}}\n'):
            with self.subTest(printed=printed):
                self.given_answer_for("status", printed)
                before = len(self.acquire_calls())

                result = self.switch_start()

                self.assertEqual([], self.acquire_calls()[before:])
                self.assertS1Block(result)

    def test_takes_the_slot_over__when_status_answers_after_2_seconds_under_the_default_limit(self):
        """no seam, `status` answering after 2 s with a slot to take over: one `acquire --inherit` — a limit shorter than 10 s would drop a slow but good report ("a 10-second limit")"""
        self.given_answer_for("status", json.dumps(status_report(free_entry(), take_over_entry(self.claude_pid))) + "\n",
                              delay=2)

        self.switch_start()

        self.assertIn(INHERIT, self.the_one_acquire())


# MARK: - T5 · each `acquire` outcome gets its answer

class AcquireOutcomes(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid))

    def test_returns_the_bases_exhausted_answer__when_acquire_exits_3(self):
        """`acquire` exits 3: the object a `force` start prints for exit 3, holding the block and a `systemMessage` (T5; `respond`; S2)"""
        self.given_answer_for("acquire", "", exit_code=3)

        document = self.printed_object(self.switch_start())

        self.the_one_acquire()
        self.assertEqual({"hookSpecificOutput", "systemMessage"}, set(document))
        self.assertEqual(self.forced_start_object(), document)

    def test_returns_the_bases_failed_answer__when_acquire_exits_7(self):
        """`acquire` exits 7: the `force` start's `systemMessage` alone (T5; S2)"""
        self.given_answer_for("acquire", "", exit_code=7)

        document = self.printed_object(self.switch_start())

        self.the_one_acquire()
        self.assertEqual({"systemMessage"}, set(document))
        self.assertEqual(self.forced_start_object(), document)

    def test_returns_the_bases_unreadable_lease_answer_and_exports_no_device__when_the_lease_line_is_unusable(self):
        """exit 0 with `not a lease`: the `force` start's `systemMessage` alone, and no device line — an unread lease must not name a device (T5; S2)"""
        self.given_answer_for("acquire", "not a lease\n")

        document = self.printed_object(self.switch_start())
        lines = self.env_file_lines()

        self.the_one_acquire()
        self.assertEqual([], [line for line in lines if line.startswith(DEVICE_PREFIX)])
        self.assertEqual({"systemMessage"}, set(document))
        self.assertEqual(self.forced_start_object(), document)

    def test_returns_the_bases_not_found_answer__when_acquire_cannot_run(self):
        """`robolease` gone after answering `status`: the object a `force` start prints with no `robolease` (T5 "cannot run"; S2)"""
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid), gone_after=True)
        env = self.hook_env_without_checkout_robolease(**{AUTO_VARIABLE: None, RUNTIME_VARIABLE: None,
                                                          GUARD_VARIABLE: None})

        document = self.printed_object(self.switch_start(env=env))

        self.assertEqual({"systemMessage"}, set(document))
        self.assertEqual(self.forced_start_object(env=self.hook_env_without_robolease(**{AUTO_VARIABLE: "force"})),
                         document)


# MARK: - T8 · an entry outside its forms is not a slot, and none of it is printed

class EntriesOutsideTheirForms(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_acquire_grants()

    def assertTakesNothingAndPrintsNothingOf(self, field, values):
        """For each value: the only entry with P's evidence carries it as `field`; no `acquire`, S1's
        object, and no `INJECTED` on standard output (assumed Q3)."""
        for value in values:
            with self.subTest(value=value):
                self.given_status_shows(free_entry(), take_over_entry(self.claude_pid, **{field: value}))
                before = len(self.acquire_calls())

                result = self.switch_start()

                self.assertEqual([], self.acquire_calls()[before:])
                self.assertNotIn(MARK, result.stdout)
                self.assertS1Block(result)

    def test_takes_nothing_and_prints_nothing_of_it__for_an_owner_outside_its_form(self):
        """`owner` with a space, or of 129 characters: not taken, not printed — the report holds text other sessions supplied (T8; owner form; assumed Q3)"""
        self.assertTakesNothingAndPrintsNothingOf("owner", ("session old " + MARK, MARK + "x" * 121))

    def test_takes_nothing_and_prints_nothing_of_it__for_a_device_id_outside_its_form(self):
        """`device_id` with a space, of 65 characters, or null: not taken, not printed (T8; K8 "a `device_id` in the device-id form"; assumed Q3)"""
        self.assertTakesNothingAndPrintsNothingOf("device_id", (MARK + " device", MARK + "0" * 57, None))

    def test_takes_nothing_and_prints_nothing_of_it__for_evidence_text_outside_its_form(self):
        """evidence `type` not `pid`, or `pid` as text — `"4101"` included: not taken, not printed (T8; K8; assumed Q2, Q3)"""
        pid = self.claude_pid
        self.assertTakesNothingAndPrintsNothingOf("evidence", (
            {"type": "pid " + MARK, "pid": pid, "started": STARTED},
            {"type": "pid", "pid": MARK, "started": STARTED},
            {"type": "pid", "pid": str(pid), "started": STARTED},
        ))

    def test_takes_nothing_and_prints_nothing_of_it__for_evidence_that_is_not_an_object(self):
        """evidence a string, a list, a number or null: not taken, not printed (T8 "`evidence` is not an object"; assumed Q3)"""
        pid = self.claude_pid
        self.assertTakesNothingAndPrintsNothingOf("evidence", ("pid " + MARK, ["pid", pid, MARK], pid, None))

    def test_takes_the_good_slot_over_and_prints_nothing_of_the_other__when_both_are_shown(self):
        """a slot to take over on slot 2 beside an entry on slot 3 whose every text carries `INJECTED`: one `acquire`, the granted answer for slot 2, no `INJECTED` printed (T8; T1 "at least one"; assumed Q3)"""
        bad = take_over_entry(self.claude_pid, slot=3, n=3, name=MARK + " name", owner=MARK + " owner",
                              device_id=MARK + " device", evidence="pid " + MARK)
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid), bad)

        result = self.switch_start()

        self.the_one_acquire()
        self.assertNotIn(MARK, result.stdout)
        self.assertEqual(self.forced_start_object(), self.printed_object(result))


# MARK: - S2, S3 · `force` and `off` at a switch

class ForceAndOff(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid))
        self.given_acquire_grants()

    def test_runs_only_acquire_with_inherit_and_reads_no_status__for_force_at_a_switch(self):
        """`force`, `clear`: the only `robolease` call is the `acquire --inherit` line — no `status` first ("`force` … stay S2"; S2)"""
        self.switch_start(**{AUTO_VARIABLE: "force"})

        calls = self.robolease_calls()
        self.assertEqual(1, len(calls), calls)
        self.assertTakeOverLine(calls[0])

    def test_prints_nothing_runs_nothing_and_exports_only_the_owner__for_off_at_a_switch(self):
        """`off` and `OFF`, `clear`, with a slot to take over shown: exit 0, nothing printed, no `robolease` call, the owner line alone (S3)"""
        for auto in ("off", "OFF"):
            with self.subTest(auto=auto):
                self.given_env_file_text(EARLIER_ENV_LINE + "\n")

                result = self.switch_start(**{AUTO_VARIABLE: auto})

                self.assertEqual((0, "", [], [EARLIER_ENV_LINE, OWNER_LINE]),
                                 (result.returncode, result.stdout, self.robolease_calls(), self.env_file_lines()),
                                 result.stderr)


# MARK: - Q1 · with the guard off, a switch still takes over, and C1 is not printed

class GuardOff(CannedPool):

    def setUp(self):
        super().setUp()
        self.given_acquire_grants()

    def test_prints_nothing_and_runs_no_acquire__when_there_is_nothing_to_take_over(self):
        """`ROBOLEASE_GUARD=off`, nothing to take over: exit 0, nothing printed, no `acquire` — C1 would promise a first-need lease the guard will not take (K5's reason at a switch; assumed Q1)"""
        self.given_status_shows(free_entry())

        result = self.switch_start(**{GUARD_VARIABLE: "off"})

        self.assertEqual((0, "", []), (result.returncode, result.stdout, self.acquire_calls()), result.stderr)

    def test_still_takes_the_slot_over__when_the_guard_is_off(self):
        """`ROBOLEASE_GUARD=off` with a slot to take over: one `acquire --inherit` and the granted answer — the take-over does not need the guard, and skipping it strands the kept device (assumed Q1)"""
        self.given_status_shows(free_entry(), take_over_entry(self.claude_pid))

        result = self.switch_start(**{GUARD_VARIABLE: "off"})

        self.assertIn(INHERIT, self.the_one_acquire())
        self.assertEqual(self.forced_start_object(), self.printed_object(result))


if __name__ == "__main__":
    unittest.main()
