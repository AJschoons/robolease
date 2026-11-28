"""A guard command with its script missing (D1 to D3; rows 1 to 8): each `PreToolUse` command the
two install forms carry exits 0 and prints nothing when no file is at its script's path, so the
tool call goes ahead; with the script there, the command's output and exit status are the
script's.

Each test takes the command string out of the install-form file, replaces what its row says, and
runs it as `/bin/sh -c <string>` with a guard payload on standard input, under
`tests.support.scratch_env` set up by `tests/lease_harness.py`. The recording `robolease` answers
`status --json`: slot 1's device `H` leased to this session, slot 2's `X` to another."""
import json
import shutil
import subprocess
import unittest

from tests.lease_harness import (
    GUARD_SCRIPT, OTHER_OWNER, OWNER, ROOT, TIMEOUT, HookTestCase, device_id, status_slot,
)

SHELL = "/bin/sh"
PLUGIN = ROOT / "adapters" / "claude-code"
HOOKS = PLUGIN / "hooks" / "hooks.json"
SNIPPET = PLUGIN / "settings-snippet.json"
CHECKOUT_PLACEHOLDER = "/path/to/robolease"
PLUGIN_ROOT_TEXT = "${CLAUDE_PLUGIN_ROOT}"
PLUGIN_ROOT_VARIABLE = "CLAUDE_PLUGIN_ROOT"
BASH_MATCHER = "Bash"
SIMULATOR_MATCHER = "mcp__Claude_Code_iOS_Simulator__.*"
SIMULATOR_TOOL = "mcp__Claude_Code_iOS_Simulator__control"

H = device_id(1)
X = device_id(2)


def guard_command_of(path, matcher):
    """The command of the one hook in `path`'s `PreToolUse` group for `matcher`."""
    groups = json.loads(path.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    [group] = [group for group in groups if group.get("matcher") == matcher]
    [hook] = group["hooks"]
    return hook["command"]


class GuardCommandCase(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))

    def run_command(self, command, payload, env=None):
        """`/bin/sh -c <command>` with `payload` as JSON on standard input, in the work folder."""
        return subprocess.run(
            [SHELL, "-c", command],
            cwd=str(self.work),
            env=self.hook_env() if env is None else env,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )

    def missing_folder(self):
        return self.scratch / "no-checkout-here"

    def empty_folder(self):
        return self.given_folder("empty-plugin-root")

    def denied_payload(self):
        """Row 6's payload: `xcrun simctl boot` of slot 2's device, which another session holds."""
        return self.bash_payload("xcrun simctl boot %s" % X)

    def assertSilentAllow(self, result):
        """Exit 0 and nothing on standard output: Claude Code lets the call go ahead."""
        self.assertEqual((0, ""), (result.returncode, result.stdout), result.stderr)


# MARK: - D1 · the script missing: exit 0, nothing printed (rows 1 to 4)

class ScriptMissing(GuardCommandCase):

    def test_exits_0_printing_nothing__for_the_snippets_bash_guard_naming_a_folder_that_does_not_exist(self):
        """row 1: a checkout that is gone does not block shell commands (D1; P0: exit 2 blocked `Bash`)"""
        command = guard_command_of(SNIPPET, BASH_MATCHER).replace(CHECKOUT_PLACEHOLDER, str(self.missing_folder()))

        self.assertSilentAllow(self.run_command(command, self.bash_payload("ls")))

    def test_exits_0_printing_nothing__for_the_snippets_simulator_guard_naming_a_folder_that_does_not_exist(self):
        """row 2: the simulator tool's guard command allows the same way (D1)"""
        command = guard_command_of(SNIPPET, SIMULATOR_MATCHER).replace(CHECKOUT_PLACEHOLDER, str(self.missing_folder()))

        self.assertSilentAllow(self.run_command(command, self.tool_payload({"udid": X})))

    def test_exits_0_printing_nothing__for_each_plugin_guard_with_the_plugin_root_variable_naming_an_empty_folder(self):
        """row 3: the plugin's two commands, `${CLAUDE_PLUGIN_ROOT}` left for the shell to expand from the environment (D1; Landmines: who expands it is not stated)"""
        env = self.hook_env(**{PLUGIN_ROOT_VARIABLE: str(self.empty_folder())})
        for matcher, payload in ((BASH_MATCHER, self.bash_payload("ls")),
                                 (SIMULATOR_MATCHER, self.tool_payload({"udid": X}))):
            with self.subTest(matcher=matcher):
                self.assertSilentAllow(self.run_command(guard_command_of(HOOKS, matcher), payload, env=env))

    def test_exits_0_printing_nothing__for_each_plugin_guard_with_the_plugin_root_replaced_in_its_text_and_the_variable_unset(self):
        """row 4: the plugin's two commands, `${CLAUDE_PLUGIN_ROOT}` expanded by Claude Code before the shell sees it (D1)"""
        env = self.hook_env(**{PLUGIN_ROOT_VARIABLE: None})
        folder = str(self.empty_folder())
        for matcher, payload in ((BASH_MATCHER, self.bash_payload("ls")),
                                 (SIMULATOR_MATCHER, self.tool_payload({"udid": X}))):
            with self.subTest(matcher=matcher):
                command = guard_command_of(HOOKS, matcher).replace(PLUGIN_ROOT_TEXT, folder)

                self.assertSilentAllow(self.run_command(command, payload, env=env))


# MARK: - D1, D2 · the script present: the command's result is the script's (rows 5 to 8)

class ScriptPresent(GuardCommandCase):

    def snippet_bash_command(self, checkout):
        return guard_command_of(SNIPPET, BASH_MATCHER).replace(CHECKOUT_PLACEHOLDER, str(checkout))

    def test_exits_0_printing_nothing__for_the_snippets_bash_guard_naming_this_checkout_and_a_command_it_allows(self):
        """row 5: a command the guard allows stays allowed, with nothing printed — a prefix that printed would be read as the hook's answer (D1 "the command's standard output … are the script's")"""
        self.assertSilentAllow(self.run_command(self.snippet_bash_command(ROOT), self.bash_payload("ls")))

    def test_prints_the_deny__for_the_snippets_bash_guard_naming_this_checkout_and_a_command_aimed_at_another_sessions_device(self):
        """row 6: the deny the script prints reaches standard output — a command that exits 0 without running the script would let it through (D1)"""
        reason = self.denial_reason(self.run_command(self.snippet_bash_command(ROOT), self.denied_payload()))

        self.assertIn(H, reason)

    def test_prints_the_deny__for_the_snippets_bash_guard_naming_a_checkout_whose_path_holds_a_space(self):
        """row 7: a checkout path with a space still runs the script — a command that drops the quotes would split it (D2 "quotes included")"""
        checkout = self.scratch / "a folder"
        scripts = checkout / "adapters" / "claude-code" / "scripts"
        scripts.mkdir(parents=True)
        shutil.copy(str(GUARD_SCRIPT), str(scripts / GUARD_SCRIPT.name))

        reason = self.denial_reason(self.run_command(self.snippet_bash_command(checkout), self.denied_payload()))

        self.assertIn(H, reason)

    def test_prints_the_deny__for_each_plugin_guard_with_the_plugin_root_variable_naming_this_checkouts_plugin(self):
        """row 8: the plugin's two commands run the script when the variable names the plugin — the simulator tool's with a `udid` it does not hold (D1)"""
        env = self.hook_env(**{PLUGIN_ROOT_VARIABLE: str(PLUGIN)})
        for matcher, payload in ((BASH_MATCHER, self.denied_payload()),
                                 (SIMULATOR_MATCHER, self.tool_payload({"udid": X}, tool=SIMULATOR_TOOL))):
            with self.subTest(matcher=matcher):
                reason = self.denial_reason(self.run_command(guard_command_of(HOOKS, matcher), payload, env=env))

                self.assertIn(H, reason)


if __name__ == "__main__":
    unittest.main()
