"""A verb's `--help` (D5 to D7; rows 11 to 21): every verb of `robolease` and `robolease-admin`
answers `--help` at exit 0 with its help on standard output and nothing on standard error, reading
no spec, store or listing and calling no `xcrun`. The help is a usage line naming every option the
verb takes, `--help` among them, the words that follow the verb's name in its command's `--help`,
and one line per option. A `--help` among the verb's own arguments wins over everything else on the
line; for `run`, a `--help` after `--` is the wrapped command's. `-h` and an abbreviation of
`--help` are usage errors, and the two commands' own `--help` is unchanged.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`, with the fake `xcrun` first on PATH."""
import re
import unittest

from tests.lease_harness import LeaseTestCase, row, sim

HELP = "--help"
# A summary line indented under a verb's, as `converge`'s second line is.
CONTINUATION = "   "
USAGE_EXIT = 2

ROBOLEASE_OPTIONS = {
    "acquire": ("--spec", "--listing", "--owner", "--runtime", "--wait", "--cwd", "--owner-pid", "--ttl", "--inherit",
                "--kind", "--slot"),
    "status": ("--spec", "--listing", "--json"),
    "release": ("--spec", "--listing", "--owner", "--slot", "--no-shutdown", "--keep-pid-evidence"),
    "run": ("--spec", "--listing", "--devices", "--runtime", "--wait", "--ttl", "--no-shutdown", "--kind", "--slot"),
    "rules": (),
}
ADMIN_OPTIONS = {
    "converge": ("--spec", "--apply", "--check"),
    "init": ("--spec", "--prefix"),
    "release": ("--spec", "--listing", "--force", "--slot", "--no-shutdown"),
    "reap": ("--spec", "--listing"),
    # R11: `repair` takes `--apply` and no other option, no `--spec`, no `--listing`.
    "repair": ("--apply",),
    "reserve": ("--spec", "--slot", "--note", "--listing"),
    # robolease-035 D12: `skills` takes `--to DIR` and `--replace`, and no `--spec` (S9).
    "skills": ("--to", "--replace"),
    "unreserve": ("--slot",),
}

# The two commands' `--help`, pinned byte for byte (D5).
ROBOLEASE_SUMMARY_HELP = """usage: robolease [--version | --help]

Lease simulators and devices to agents, scripts, and people.

verbs:
  acquire  Lease a pool device to an owner and print the lease as one line of JSON
  status   Show every slot in the pool and who holds it
  release  Give the owner's leases back and shut their devices down
  run      Run a command with pool devices leased to it, given back when it ends
  rules    Print the rules for using a leased device

options:
  --version  Print the version and exit
  --help     Print this help and exit
"""
ADMIN_SUMMARY_HELP = """usage: robolease-admin [--version | --help]

Manage the device pool RoboLease leases from.

verbs:
  converge  Create and delete simulators until they match the spec; a dry run without --apply,
            and with --check only whether they do
  init      Write a starter spec where none is; --prefix TEXT adopts devices named TEXT <n>
  release   With --force --slot N, take slot N's lease back from whoever holds it
  reap      Drop the leases whose holders are gone, finish the releases cut short, and say which
  repair    Set aside the store's broken entries after copying it; a dry run without --apply
  reserve   With --slot N [--note TEXT], keep slot N from every request until it is unreserved
  skills    With --to DIR, copy the agent skills this install holds into DIR
  unreserve With --slot N, end slot N's reservation

options:
  --version  Print the version and exit
  --help     Print this help and exit
"""

# Each option's line in its verb's `--help`, in sentence case (robolease-031 example 4).
SPEC_LINE = "The pool spec; else ROBOLEASE_SPEC, else ~/.config/robolease/pool.json"
LISTING_LINE = "A saved xcrun simctl list -j document to read in place of a live listing"
HELP_LINE = "Print this help and exit"
KIND_LINE = "The kind of device to lease: ios-simulator, the default, ios-device, android-emulator or android-device"
SLOT_LINE = "Lease slot N alone, of whatever kind; a slot on request is leased only this way"
ROBOLEASE_OPTION_LINES = {
    "acquire": {
        "--spec": SPEC_LINE,
        "--listing": LISTING_LINE,
        "--owner": "Who holds the lease: 1 to 128 characters from A-Z a-z 0-9 . _ : -; else ROBOLEASE_OWNER",
        "--runtime": "Lease only a device on the runtime of this name",
        "--wait": "When no device is free, wait in the queue up to SECONDS instead of exiting 3",
        "--cwd": "The folder the lease records; else the current one",
        "--owner-pid": "The owner's process: the lease is reaped once it is gone; 0, the default, for none",
        "--ttl": "With no process to watch, the lease is reaped SECONDS after its last renewal; 43200 by default",
        "--inherit": "First take over the leases of other owners that record this --owner-pid",
        "--kind": KIND_LINE,
        "--slot": SLOT_LINE,
    },
    "status": {"--spec": SPEC_LINE, "--listing": LISTING_LINE, "--json": "Print the pool as one JSON object"},
    "release": {
        "--spec": SPEC_LINE,
        "--listing": LISTING_LINE,
        "--owner": "Whose leases to give back; else ROBOLEASE_OWNER",
        "--slot": "Give back slot N's lease only",
        "--no-shutdown": "Leave the devices running",
        "--keep-pid-evidence": "Give back only the leases that record no process",
    },
    "run": {
        "--spec": SPEC_LINE,
        "--listing": LISTING_LINE,
        "--devices": "How many devices to lease, 1 by default; 0 leases none",
        "--runtime": "Lease only devices on the runtime of this name",
        "--wait": "When too few devices are free, wait in the queue up to SECONDS instead of exiting 3",
        "--ttl": "If this wrapper's start time cannot be read, its leases are reaped SECONDS after its last renewal; "
                 "600 by default",
        "--no-shutdown": "Leave the devices running when the command ends",
        "--kind": KIND_LINE,
        "--slot": SLOT_LINE,
    },
    "rules": {},
}
ADMIN_OPTION_LINES = {
    "converge": {
        "--spec": SPEC_LINE,
        "--apply": "Create and delete the devices the plan names",
        "--check": "Change nothing; print nothing and exit 0 when the simulators match the spec, else a summary and "
                   "exit 1",
    },
    "init": {"--spec": SPEC_LINE, "--prefix": "Make each available device named TEXT <n> slot n's row"},
    "release": {
        "--spec": SPEC_LINE,
        "--listing": LISTING_LINE,
        "--force": "Required: take the lease back whoever holds it",
        "--slot": "The slot whose lease to take back",
        "--no-shutdown": "Leave the lease's device running",
    },
    "reap": {"--spec": SPEC_LINE, "--listing": LISTING_LINE},
    "repair": {"--apply": "Copy the store, then save it without what it cannot read"},
    "reserve": {
        "--spec": SPEC_LINE,
        "--slot": "The slot to reserve",
        # Starts with a numeral, so it keeps its case (robolease-031 D5).
        "--note": "1 to 80 characters, each from space to ~, that status shows beside the slot",
        "--listing": LISTING_LINE,
    },
    # robolease-035 D12, D20: the Owner's copy, drafted (U2 assumed Q2).
    "skills": {
        "--to": "The folder to copy the skills into; made when missing",
        "--replace": "Overwrite a skill's file there when it differs from this install's",
    },
    "unreserve": {"--slot": "The slot whose reservation to end"},
}


def blanks_as_one(text):
    return " ".join(text.split())


def usage_block(text):
    """The lines from the first through the one before the first blank line: argparse may wrap a
    long usage line."""
    lines = text.splitlines()
    end = next((index for index, line in enumerate(lines) if not line.strip()), len(lines))
    return "\n".join(lines[:end])


def verb_words(summary, verb):
    """The words after `verb`'s name on its line of a command's `--help`, and on the lines indented
    under it, runs of blanks read as one space."""
    lines = summary.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("  %s " % verb))
    words = [lines[start][len("  %s " % verb):]]
    for line in lines[start + 1:]:
        if not line.startswith(CONTINUATION):
            break
        words.append(line)
    return blanks_as_one(" ".join(words))


def usage_words(usage):
    """The words of a usage line, brackets and bars dropped: `[--apply | --check]` gives
    `--apply` and `--check`."""
    return {word.strip("[]|") for word in usage.split()}


def without_blanks(text):
    """`text` with every blank removed: argparse wraps a long option line, and may break it after a
    hyphen."""
    return "".join(text.split())


def option_line_pattern(option, line):
    """`option`, then its metavar or choices if it has any, then `line`, all with blanks removed."""
    return re.escape(option) + r"(?:[A-Z_]+|\{[^}]*\})?" + re.escape(without_blanks(line))


def begins_a_line(option, lines):
    """Some line begins, leading blanks aside, with `option` as a whole word."""
    return any(line.strip() == option or line.lstrip().startswith(option + " ") for line in lines)


class VerbHelpCase(LeaseTestCase):

    def help_of(self, command, verb, *args):
        run = self.robolease if command == "robolease" else self.admin
        return run(verb, *args)

    def assertHelp(self, result, command, verb, options):
        """D5, D7: exit 0, nothing on standard error, a usage line beginning `usage: <command> <verb>`
        that names every one of `options` and `--help`, and after it a line beginning, leading
        blanks aside, with each."""
        self.assertEqual((0, ""), (result.returncode, result.stderr), result.stdout)
        self.assertTrue(result.stdout.startswith("usage: %s %s" % (command, verb)), result.stdout)
        usage = usage_block(result.stdout)
        after = result.stdout.splitlines()[len(usage.splitlines()):]
        for option in options + (HELP,):
            with self.subTest(command=command, verb=verb, option=option):
                self.assertIn(option, usage_words(usage), usage)
                self.assertTrue(begins_a_line(option, after), result.stdout)


# MARK: - D5, D7 · each verb's help: its usage, its options (rows 11, 12)

class EachVerbAnswersHelp(VerbHelpCase):

    def test_prints_the_usage_and_one_line_per_option__for_robolease_acquire_help(self):
        """row 11: `acquire --help` names its eleven options, `--kind` and `--slot` included, and `--help` in its usage, each on a line of its own after it (D5, D7; robolease-013 "All units": "`acquire --help` and `run --help` list the two new flags")"""
        self.assertHelp(self.robolease("acquire", HELP), "robolease", "acquire", ROBOLEASE_OPTIONS["acquire"])

    def test_prints_the_usage_and_one_line_per_option__for_each_other_robolease_verbs_help(self):
        """row 12: `status`, `release`, `run` and `rules` the same, each with its own options, `run`'s `--kind` and `--slot` included (D5, D7; robolease-013 "All units")"""
        for verb in ("status", "release", "run", "rules"):
            self.assertHelp(self.robolease(verb, HELP), "robolease", verb, ROBOLEASE_OPTIONS[verb])

    def test_prints_the_usage_and_one_line_per_option__for_each_robolease_admin_verbs_help(self):
        """row 12: the eight admin verbs the same, each with its own options, `skills`'s `--to` and `--replace` included (D5, D7; robolease-035 D13, U2 row "`skills --help` lists `--to`, `--replace` and `--help`")"""
        for verb, options in ADMIN_OPTIONS.items():
            self.assertHelp(self.admin(verb, HELP), "robolease-admin", verb, options)

    def test_shows_where_the_command_goes__for_robolease_run_help(self):
        """`run`'s usage line also shows the `--` the command follows (D7 "`run`'s usage line also shows where the command goes")"""
        result = self.robolease("run", HELP)

        self.assertIn(" -- ", usage_block(result.stdout) + " ", result.stdout)


# MARK: - D7 · the verb's words come from its command's `--help` (row 13)

class VerbWords(VerbHelpCase):

    def test_holds_the_words_after_the_verbs_name_in_its_commands_help__for_each_of_the_eleven_verbs(self):
        """row 13: a verb help says what its command's `--help` says of the verb — `converge`'s two lines included — so the two cannot drift (D7)"""
        for command, verbs, summary in (("robolease", ROBOLEASE_OPTIONS, ROBOLEASE_SUMMARY_HELP),
                                        ("robolease-admin", ADMIN_OPTIONS, ADMIN_SUMMARY_HELP)):
            for verb in verbs:
                with self.subTest(command=command, verb=verb):
                    result = self.help_of(command, verb, HELP)

                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertIn(verb_words(summary, verb), blanks_as_one(result.stdout))


# MARK: - D5 · a help reads nothing, writes nothing, calls no `xcrun` (rows 14, 15)

class HelpReadsNothing(VerbHelpCase):

    def test_leaves_no_spec_no_state_folder_and_no_xcrun_call__for_status_help_and_converge_apply_help(self):
        """row 14: help on a machine with no pool is still help, and creates nothing — not even the state folder (D5 "reads no spec, store or listing, makes no `xcrun` call, writes nothing")"""
        results = [self.robolease("status", HELP), self.admin("converge", "--apply", HELP)]

        self.assertEqual([0, 0], [result.returncode for result in results], [result.stderr for result in results])
        self.assertEqual((False, False, False, []),
                         (self.spec_path.exists(), self.state_dir.exists(),
                          (self.home / ".config").exists(), self.fake.calls()))

    def test_prints_the_help_and_writes_no_store__for_acquire_with_an_owner_and_help_beside_two_free_slots(self):
        """row 15: `--help` beside a line that would lease leases nothing (D5 "writes nothing"; D6)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

        result = self.robolease("acquire", "--owner", "session-abc", HELP, env=self.env(ROBOLEASE_SPEC=str(self.spec_path)))

        self.assertHelp(result, "robolease", "acquire", ROBOLEASE_OPTIONS["acquire"])
        self.assertFalse(self.store_path.exists())


# MARK: - D6 · `--help` wins over everything else among the verb's own arguments (rows 16 to 19)

class HelpWins(VerbHelpCase):

    def test_prints_the_help__for_reserve_help_and_unreserve_help_with_no_slot(self):
        """row 16: a required `--slot` does not stop the help (D6 "a missing required option")"""
        for verb in ("reserve", "unreserve"):
            self.assertHelp(self.admin(verb, HELP), "robolease-admin", verb, ADMIN_OPTIONS[verb])

    def test_prints_the_help_and_runs_nothing__for_run_help_with_and_without_a_command(self):
        """row 17: `run --help` needs no command, and a command after `--` is not run (D6)"""
        for args in ((HELP,), (HELP, "--", "/bin/echo", "ran")):
            with self.subTest(args=args):
                result = self.robolease("run", *args)

                self.assertHelp(result, "robolease", "run", ROBOLEASE_OPTIONS["run"])
                self.assertNotIn("ran", result.stdout.splitlines())

    def test_runs_the_command_with_help_as_its_argument__for_run_devices_0_with_help_after_the_double_dash(self):
        """row 18: a `--help` after `--` is the wrapped command's, passed on untouched (D6 "a `--help` after it is the wrapped command's")"""
        result = self.robolease("run", "--devices", "0", "--", "/bin/echo", HELP)

        self.assertEqual((0, "--help\n"), (result.returncode, result.stdout), result.stderr)

    def test_prints_the_help__for_an_unknown_option_an_extra_word_a_bad_value_and_help_as_a_value(self):
        """row 19: every usage error on the line gives way to the help (D6)"""
        for command, verb, args in (("robolease", "acquire", ("--bogus", HELP)),
                                    ("robolease", "rules", ("extra", HELP)),
                                    ("robolease-admin", "release", ("--slot", "0", HELP)),
                                    ("robolease", "acquire", ("--owner", HELP))):
            options = (ROBOLEASE_OPTIONS if command == "robolease" else ADMIN_OPTIONS)[verb]
            self.assertHelp(self.help_of(command, verb, *args), command, verb, options)


# MARK: - D5, D6 · `-h`, an abbreviation, and an unknown verb stay usage errors (row 20)

class NotHelp(VerbHelpCase):

    def test_exits_2_printing_nothing_on_stdout__for_h_an_abbreviation_an_extra_word_and_an_unknown_verb(self):
        """row 20: only the whole word `--help` asks for help — `-h` is refused on the two commands themselves, and an abbreviation could be another option's (D5 "`-h` stays a usage error"; D6 "No abbreviation")"""
        for args in (("acquire", "-h"), ("acquire", "--hel"), ("rules", "extra"), ("bogus", HELP)):
            with self.subTest(args=args):
                result = self.robolease(*args)

                self.assertEqual((USAGE_EXIT, ""), (result.returncode, result.stdout), result.stderr)


# MARK: - D5 · the two commands' own `--help` is unchanged (row 21)

class Summaries(VerbHelpCase):

    def test_prints_the_bases_text_byte_for_byte__for_robolease_help_and_robolease_admin_help(self):
        """row 21: the summaries the verb words are built from print the pinned text (D5 "byte for byte")"""
        self.assertEqual((ROBOLEASE_SUMMARY_HELP, ADMIN_SUMMARY_HELP),
                         (self.robolease(HELP).stdout, self.admin(HELP).stdout))


# MARK: - robolease-031 · each option's line is in sentence case (example 4)

class OptionLines(VerbHelpCase):

    def assertOptionLines(self, command, verb, options, lines):
        """Each of `options` and `--help` is followed in the verb's `--help` by its expected line,
        exactly as cased; an option with no expected line fails."""
        result = self.help_of(command, verb, HELP)
        after = without_blanks("\n".join(result.stdout.splitlines()[len(usage_block(result.stdout).splitlines()):]))
        for option in options + (HELP,):
            with self.subTest(command=command, verb=verb, option=option):
                line = HELP_LINE if option == HELP else lines[option]
                self.assertRegex(after, option_line_pattern(option, line), result.stdout)

    def test_follows_each_option_with_its_line_in_sentence_case__for_each_robolease_verbs_help(self):
        """example 4: every option of `acquire`, `status`, `release`, `run` and `rules`, `--help` included, carries its line with its first letter capitalised (robolease-031 D1, D3)"""
        for verb, options in ROBOLEASE_OPTIONS.items():
            self.assertOptionLines("robolease", verb, options, ROBOLEASE_OPTION_LINES[verb])

    def test_follows_each_option_with_its_line_in_sentence_case__for_each_robolease_admin_verbs_help(self):
        """example 4: every option of the eight admin verbs, `--help` included, the same; `reserve --note`'s line starts with a numeral and keeps it (robolease-031 D1, D3, D5; robolease-035 D13, D20)"""
        for verb, options in ADMIN_OPTIONS.items():
            self.assertOptionLines("robolease-admin", verb, options, ADMIN_OPTION_LINES[verb])


if __name__ == "__main__":
    unittest.main()
