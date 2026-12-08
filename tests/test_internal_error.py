"""An error no handler names (U1; D3, D4): every verb of either command prints one line on standard
error, naming the command, `internal error` and the exception's type but never its message, and
exits 7, `exits.INTERNAL_ERROR`; with `ROBOLEASE_DEBUG` set and not empty it prints the traceback
instead. For `run`, such an error while giving the leases back after the command ended is one line,
the status stays the command's, and no lease the run was granted is left held. A usage error, an
unusable file and a signal keep their exits 2, 5 and 128 + N. The pages say so, and `robolease
rules` and `AGENTS.md` do not name the variable.

The error is raised the way R4 makes one: a `_ROBOLEASE_*` test seam holding text that is not a
number. Every command runs as `bin/robolease` or `bin/robolease-admin` under
`tests.support.scratch_env`, set up by `tests/lease_harness.py`, on the real clock."""
import re
import signal
import unittest

from robolease import cli, exits
from tests.lease_harness import (
    CLOCK_SEAM, LIST_LIMIT_SEAM, OWNER, RETRY_WAIT_SEAM, ROOT, SHUTDOWN_LIMIT_SEAM, LeaseTestCase, contents_of,
    row, sim,
)

DEBUG_VARIABLE = "ROBOLEASE_DEBUG"
NOT_A_NUMBER = "x"
NOT_JSON = b"this is not JSON\n"
SIGNAL_WAIT = 30
EXITS_HEADING = "When acquire or run exits non-zero"


def section_of(relpath, heading):
    """The lines under the page's `## ` heading `heading`, up to the next `## ` heading, joined."""
    lines = (ROOT / relpath).read_text(encoding="utf-8").splitlines()
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def rules_entry(code):
    """The entry of `cli.RULES`'s "When acquire or run exits non-zero" section that begins
    `  Exit <code>`, to the next `  Exit` entry or the section's end; "" when there is none."""
    if EXITS_HEADING + "\n" not in cli.RULES:
        return ""
    section = cli.RULES.split(EXITS_HEADING + "\n", 1)[1].split("\n\n", 1)[0]
    entries = re.split(r"\n(?=  Exit \d)", section)
    return next((entry for entry in entries if entry.startswith("  Exit %d" % code)), "")


class InternalErrorPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `Example Sim 1` and `Example Sim 2`, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def with_seam(self, name, value=NOT_A_NUMBER, **variables):
        """`env()` with the test seam `name` holding `value`, and `variables` as `env` takes them."""
        variables[name] = value
        return self.env(**variables)

    def assertInternalErrorLine(self, result, command, error_type):
        """D4's line: exit 7, and standard error exactly one line naming `command`, `internal error`
        and `error_type`, with no traceback and no word of the debug variable."""
        self.assertEqual(7, result.returncode, result.stderr)
        self.assertEqual(1, result.stderr.count("\n"), result.stderr)
        self.assertTrue(result.stderr.endswith("\n"), result.stderr)
        self.assertIn(command, result.stderr)
        self.assertIn("internal error", result.stderr)
        self.assertIn(error_type, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn(DEBUG_VARIABLE, result.stderr)

    def assertTracebackInPlaceOfTheLine(self, result, status, error_type):
        """R1a: exit `status`, the traceback on standard error, and not the line."""
        self.assertEqual(status, result.returncode, result.stderr)
        self.assertIn("Traceback (most recent call last)", result.stderr)
        self.assertIn(error_type, result.stderr)
        self.assertNotIn("internal error", result.stderr)

    def run_states(self):
        """The state of each stored lease a run holds, in slot order."""
        return [entry["state"] for entry in self.stored_run_leases()]


# MARK: - R1 · an error no handler names is one line and exit 7 (D4)

class TheLine(InternalErrorPool):

    def test_exits_7_with_one_line_naming_robolease_status_internal_error_and_valueerror__when_now_is_x(self):
        """`_ROBOLEASE_NOW=x robolease status` is one line naming the command, `internal error` and `ValueError`, exit 7 — a traceback or exit 1 leaves an agent reading Python and taking it for converge's code (U1 Example; R1; D3, D4)"""
        result = self.status(env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease status", "ValueError")

    def test_exits_7_with_one_line_naming_robolease_admin_reap_internal_error_and_valueerror__when_now_is_x(self):
        """`robolease-admin` has its own catch-all: the same line under its own name, exit 7 (R1 "either command"; D4)"""
        result = self.reap(env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease-admin reap", "ValueError")

    def test_leaves_out_the_errors_message__for_status_when_now_is_not_a_number(self):
        """the line never carries the exception's message, which can quote text from outside — `half-past-ten` and Python's `invalid literal` stay off standard error (R1; D4 "never its message")"""
        result = self.status(env=self.with_seam(CLOCK_SEAM, "half-past-ten"))

        self.assertEqual(7, result.returncode, result.stderr)
        self.assertNotIn("half-past-ten", result.stderr)
        self.assertNotIn("invalid literal", result.stderr)

    def test_leaves_out_the_errors_message__for_admin_reap_when_now_is_not_a_number(self):
        """`robolease-admin`'s line leaves the message out too (R1 "either command"; D4 "never its message")"""
        result = self.reap(env=self.with_seam(CLOCK_SEAM, "half-past-ten"))

        self.assertEqual(7, result.returncode, result.stderr)
        self.assertNotIn("half-past-ten", result.stderr)
        self.assertNotIn("invalid literal", result.stderr)


# MARK: - R1 · for any verb of either command

class EveryVerb(InternalErrorPool):

    def test_exits_7_with_one_line__for_acquire_when_now_is_x(self):
        """acquire's unnamed error is D4's line and exit 7 (R1 "for any verb")"""
        result = self.acquire(OWNER, env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease acquire", "ValueError")

    def test_exits_7_with_one_line__for_release_when_now_is_x(self):
        """release's unnamed error is D4's line and exit 7 (R1 "for any verb")"""
        result = self.release(OWNER, env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease release", "ValueError")

    def test_exits_7_with_one_line__for_run_when_now_is_x(self):
        """before the command starts, run's unnamed error is the wrapper's own 7 (R1 "for any verb"; U1 Pages (1) "7 is the wrapper's own before the command starts")"""
        result = self.robolease_run("--", "sh", "-c", "exit 0", env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease run", "ValueError")

    def test_exits_7_with_one_line__for_admin_converge_when_now_is_x(self):
        """converge's unnamed error is 7, not its own 1 — exit 1 means something is left to converge (R1; D3 "Exit 1 stays converge's")"""
        result = self.converge(env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease-admin converge", "ValueError")

    def test_exits_7_with_one_line__for_admin_init_when_now_is_x(self):
        """init's unnamed error is D4's line and exit 7 (R1 "for any verb")"""
        result = self.admin("init", "--spec", str(self.scratch / "new-pool.json"), env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease-admin init", "ValueError")

    def test_exits_7_with_one_line__for_admin_release_force_when_now_is_x(self):
        """`release --force`'s unnamed error is D4's line and exit 7 (R1 "for any verb")"""
        result = self.force_release(1, env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease-admin release", "ValueError")

    def test_exits_7_with_one_line__for_admin_reserve_when_now_is_x(self):
        """reserve's unnamed error is D4's line and exit 7 (R1 "for any verb")"""
        result = self.reserve(1, env=self.with_seam(CLOCK_SEAM))

        self.assertInternalErrorLine(result, "robolease-admin reserve", "ValueError")


# MARK: - R1a · ROBOLEASE_DEBUG set and not empty prints the traceback in place of the line (D4)

class DebugVariable(InternalErrorPool):

    def test_prints_the_traceback_in_place_of_the_line__for_status_when_robolease_debug_is_0(self):
        """`0` turns the traceback on, as any non-empty value does; exit 7 still — reading `0` as off would hide the traceback from the one asking for it (R1a; D4 "any non-empty value, `0` included")"""
        result = self.status(env=self.with_seam(CLOCK_SEAM, ROBOLEASE_DEBUG="0"))

        self.assertTracebackInPlaceOfTheLine(result, 7, "ValueError")

    def test_prints_the_traceback_in_place_of_the_line__for_admin_reap_when_robolease_debug_is_1(self):
        """`robolease-admin` reads the variable too (R1a; R1 "either command"; D4)"""
        result = self.reap(env=self.with_seam(CLOCK_SEAM, ROBOLEASE_DEBUG="1"))

        self.assertTracebackInPlaceOfTheLine(result, 7, "ValueError")

    def test_prints_the_one_line__when_robolease_debug_is_empty(self):
        """an empty `ROBOLEASE_DEBUG` is as unset: the one line, no traceback (R1a "set and not empty"; D4 "any non-empty value")"""
        result = self.status(env=self.with_seam(CLOCK_SEAM, ROBOLEASE_DEBUG=""))

        self.assertInternalErrorLine(result, "robolease status", "ValueError")


# MARK: - R2 · an error while run gives its leases back: one line, the command's status, nothing held

class GiveBackError(InternalErrorPool):

    def test_exits_9_with_its_lease_left_releasing__when_the_shutdown_limit_is_x_and_the_command_exits_9(self):
        """`_ROBOLEASE_SHUTDOWN_TIMEOUT=x robolease run -- sh -c 'exit 9'` exits 9 and the store shows the lease releasing — 7 would hide the test run's own result, and a held lease would keep the device from everyone (U1 Example; R2)"""
        result = self.robolease_run("--", "sh", "-c", "exit 9", env=self.with_seam(SHUTDOWN_LIMIT_SEAM))

        self.assertEqual((9, ["releasing"]), (result.returncode, self.run_states()), result.stderr)

    def test_leaves_neither_of_two_granted_leases_held__when_the_give_back_fails(self):
        """both of a two-device run's leases are marked releasing before the error, so neither is left held (R2 "no lease the run was granted is left `held`")"""
        result = self.robolease_run("--devices", "2", "--", "sh", "-c", "exit 9", env=self.with_seam(SHUTDOWN_LIMIT_SEAM))

        self.assertEqual((9, ["releasing", "releasing"]), (result.returncode, self.run_states()), result.stderr)

    def test_exits_0__when_the_command_exits_0_and_the_give_back_fails(self):
        """a command that passed keeps its 0 though the give-back failed — a 7 would report a passing run as failed (R2 "the exit status is the command's own")"""
        result = self.robolease_run("--", "sh", "-c", "exit 0", env=self.with_seam(SHUTDOWN_LIMIT_SEAM))

        self.assertEqual(0, result.returncode, result.stderr)

    def test_prints_one_line_and_no_traceback__when_the_give_back_fails(self):
        """the give-back's error is one line on standard error, not a traceback (R2 "prints one line")"""
        result = self.robolease_run("--", "sh", "-c", "exit 9", env=self.with_seam(SHUTDOWN_LIMIT_SEAM))

        self.assertEqual(1, result.stderr.count("\n"), result.stderr)
        self.assertTrue(result.stderr.endswith("\n"), result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_names_robolease_run_internal_error_and_valueerror_and_not_the_message__in_the_give_back_line(self):
        """the give-back's line is D4's: the command, `internal error` and the type, never the message (R2 "such an error"; D4) (assumed Q2)"""
        result = self.robolease_run("--", "sh", "-c", "exit 9", env=self.with_seam(SHUTDOWN_LIMIT_SEAM))

        self.assertIn("robolease run", result.stderr)
        self.assertIn("internal error", result.stderr)
        self.assertIn("ValueError", result.stderr)
        self.assertNotIn("could not convert", result.stderr)

    def test_prints_the_traceback_and_exits_9__when_the_give_back_fails_with_robolease_debug_set(self):
        """`ROBOLEASE_DEBUG` prints the give-back error's traceback in place of its line, and the status is still the command's (R1a; R2) (assumed Q3)"""
        result = self.robolease_run("--", "sh", "-c", "exit 9",
                                    env=self.with_seam(SHUTDOWN_LIMIT_SEAM, ROBOLEASE_DEBUG="1"))

        self.assertTracebackInPlaceOfTheLine(result, 9, "ValueError")


# MARK: - R3 · a usage error, an unusable file and a signal keep 2, 5 and 128 + N

class KeptExits(InternalErrorPool):

    def held_in_its_listing_fetch(self, start):
        """`start()`'s process, returned once its `simctl list` is waiting on the block."""
        self.fake.block("list")
        self.addCleanup(self.fake.release_block, "list")
        process = start()
        self.assertTrue(self.fake.wait_until_blocked("list", SIGNAL_WAIT))
        return process

    def test_exits_2__for_acquire_with_an_option_it_does_not_take(self):
        """a usage error is still 2 — a catch-all ahead of it would turn a mistyped option into 7 (R3 "a usage error … exit 2 … as at the base")"""
        result = self.acquire(OWNER, "--no-such-option")

        self.assertEqual(2, result.returncode, result.stderr)

    def test_exits_2__for_admin_reap_with_an_option_it_does_not_take(self):
        """`robolease-admin`'s usage error is still 2 (R3, as at the base)"""
        result = self.reap("--no-such-option")

        self.assertEqual(2, result.returncode, result.stderr)

    def test_exits_5_naming_the_store__for_status_when_the_store_is_not_json(self):
        """an unusable store is still 5 naming it, left as it was (R3 "an unusable file … 5 … as at the base")"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_5_naming_the_store__for_admin_reap_when_the_store_is_not_json(self):
        """`robolease-admin`'s unusable store is still 5 naming it (R3, as at the base)"""
        self.given_bytes(self.store_path, NOT_JSON)
        before = contents_of(self.store_path)

        result = self.reap()

        self.assertUnreadableStateError(result, self.store_path, before)

    def test_exits_143_leasing_nothing__for_sigterm_to_run_during_its_listing_fetch(self):
        """`SIGTERM` before the command starts is still 128 + 15 with nothing leased and no command — `runner.Interrupted` is an `Exception`, so a catch-all that took it would make it 7 (R3)"""
        command, marker = self.given_never_started_command()
        process = self.held_in_its_listing_fetch(lambda: self.start_robolease_run("--", *command))

        self.send(process, signal.SIGTERM)

        self.assertEqual((143, [], False), (self.wait_for_exit(process), self.stored_leases(), marker.exists()))

    def test_dies_of_sigint__for_status_interrupted_during_its_listing_fetch(self):
        """`SIGINT` to status still ends it by that signal, the shell's 128 + 2 (return code -2) — a catch-all wide enough to take `KeyboardInterrupt` would make Ctrl-C an internal error (R3 "a signal … 128 + N as at the base")"""
        process = self.held_in_its_listing_fetch(lambda: self.start_robolease("status", "--spec", str(self.spec_path)))

        self.send(process, signal.SIGINT)

        self.assertEqual(-2, self.wait_for_exit(process))

    def test_dies_of_sigint__for_admin_reap_interrupted_during_its_listing_fetch(self):
        """`SIGINT` to `robolease-admin reap` still ends it by that signal (R3, as at the base)"""
        process = self.held_in_its_listing_fetch(lambda: self.start_admin("reap", "--spec", str(self.spec_path)))

        self.send(process, signal.SIGINT)

        self.assertEqual(-2, self.wait_for_exit(process))


# MARK: - R4 · a `_ROBOLEASE_*` seam holding text that is not a number is R1, with no per-variable handling

class SeamsHoldingText(InternalErrorPool):

    def test_exits_7_with_one_line__for_status_when_the_list_timeout_is_soon(self):
        """a list timeout that is not a number is R1's line and exit 7 (R4)"""
        result = self.status(env=self.with_seam(LIST_LIMIT_SEAM, "soon"))

        self.assertInternalErrorLine(result, "robolease status", "ValueError")

    def test_exits_7_with_one_line__for_status_when_the_retry_wait_is_soon(self):
        """a retry wait that is not a number is R1's line and exit 7 (R4)"""
        result = self.status(env=self.with_seam(RETRY_WAIT_SEAM, "soon"))

        self.assertInternalErrorLine(result, "robolease status", "ValueError")

    def test_exits_7_with_one_line__for_admin_converge_when_the_list_timeout_is_soon(self):
        """converge's bad seam is R1's 7, not its own 1 (R4; D3)"""
        result = self.converge(env=self.with_seam(LIST_LIMIT_SEAM, "soon"))

        self.assertInternalErrorLine(result, "robolease-admin converge", "ValueError")

    def test_does_not_name_the_variable__for_status_when_the_list_timeout_is_soon(self):
        """the line is the same whichever seam held the text: it names no variable (R4 "no per-variable handling") (assumed Q4)"""
        result = self.status(env=self.with_seam(LIST_LIMIT_SEAM, "soon"))

        self.assertEqual(7, result.returncode, result.stderr)
        self.assertNotIn("LIST_TIMEOUT", result.stderr)


# MARK: - D3 · exit 7 is `exits.INTERNAL_ERROR`

class ExitCode(unittest.TestCase):

    def test_names_exit_7_internal_error__in_exits(self):
        """the code every command shares for an unnamed error is `exits.INTERNAL_ERROR`, 7 (D3)"""
        self.assertEqual(7, getattr(exits, "INTERNAL_ERROR", None))


# MARK: - Pages · docs/cli.md says what 7 and ROBOLEASE_DEBUG are (U1 Pages (1); D4)

class Pages(unittest.TestCase):

    def test_has_a_row_for_exit_7__in_the_exit_codes_table(self):
        """`docs/cli.md`'s exit table has a row 7 — an agent acts on the code it reads there (U1 Pages (1) "the exit table's row 7")"""
        text = section_of("docs/cli.md", "## Exit codes")

        self.assertIn("| `7` |", text)

    def test_has_a_robolease_debug_row_saying_any_non_empty_value_turns_it_on__in_the_environment_table(self):
        """the Environment table names `ROBOLEASE_DEBUG` and says any non-empty value turns it on — the line itself never names it (D4 "`docs/cli.md`'s Environment table does, and says any non-empty value turns it on")"""
        text = section_of("docs/cli.md", "## Environment")
        rows = [line for line in text.splitlines() if line.startswith("| `%s`" % DEBUG_VARIABLE)]

        self.assertEqual(1, len(rows), text)
        self.assertRegex(rows[0], r"non-empty|not empty")


# MARK: - Pages · robolease rules has an exit 7 entry; neither it nor AGENTS.md names the variable (U1 Pages (3); D4)

class RulesText(unittest.TestCase):

    def test_has_an_exit_7_entry__under_when_acquire_or_run_exits_non_zero(self):
        """`robolease rules` tells an agent what exit 7 from acquire or run means (U1 Pages (3) "an exit-7 line under "When acquire or run exits non-zero"")"""
        self.assertNotEqual("", rules_entry(7), cli.RULES)

    def test_tells_the_agent_to_use_no_device_it_does_not_hold_and_to_tell_the_person__in_the_exit_7_entry(self):
        """after exit 7 an agent uses no device it does not hold and tells the person — guessing at a device after an internal error takes another agent's (U1 Pages (3) "use no device not held, and tell the person") (assumed Q5)"""
        entry = rules_entry(7)

        self.assertRegex(entry, r"no device (you do not hold|not held)")
        self.assertIn("tell the person", entry)

    def test_does_not_name_robolease_debug__in_the_rules(self):
        """the rules do not name the debug variable — it is for a person reading a traceback, not an agent (D4 "`robolease rules` … do not name it")"""
        self.assertNotIn(DEBUG_VARIABLE, cli.RULES)

    def test_does_not_name_robolease_debug__in_agents_md(self):
        """`AGENTS.md` does not name the debug variable (D4 "… and `AGENTS.md` do not name it")"""
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

        self.assertNotIn(DEBUG_VARIABLE, text)


if __name__ == "__main__":
    unittest.main()
