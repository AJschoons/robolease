"""A verb's `--help` (D5 to D7; rows 11 to 21): every verb of `robolease` and `robolease-admin`
answers `--help` at exit 0 with its help on standard output and nothing on standard error, reading
no spec, store or listing and calling no `xcrun`. The help is a usage line naming every option the
verb takes, `--help` among them, the words that follow the verb's name in its command's `--help`,
and one line per option. A `--help` among the verb's own arguments wins over everything else on the
line; for `run`, a `--help` after `--` is the wrapped command's. `-h` and an abbreviation of
`--help` are usage errors, and the two commands' own `--help` is unchanged.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`,
set up by `tests/lease_harness.py`, with the fake `xcrun` first on PATH."""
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
    "unreserve": ("--slot",),
}

# The two commands' `--help`, pinned byte for byte (D5).
ROBOLEASE_SUMMARY_HELP = """usage: robolease [--version | --help]

Lease simulators and devices to agents, scripts, and people.

verbs:
  acquire  lease a pool device to an owner and print the lease as one line of JSON
  status   show every slot in the pool and who holds it
  release  give the owner's leases back and shut their devices down
  run      run a command with pool devices leased to it, given back when it ends
  rules    print the rules for using a leased device

options:
  --version  print the version and exit
  --help     print this help and exit
"""
ADMIN_SUMMARY_HELP = """usage: robolease-admin [--version | --help]

Manage the device pool RoboLease leases from.

verbs:
  converge  create and delete simulators until they match the spec; a dry run without --apply,
            and with --check only whether they do
  init      write a starter spec where none is; --prefix TEXT adopts devices named TEXT <n>
  release   with --force --slot N, take slot N's lease back from whoever holds it
  reap      drop the leases whose holders are gone, finish the releases cut short, and say which
  repair    set aside the store's broken entries after copying it; a dry run without --apply
  reserve   with --slot N [--note TEXT], keep slot N from every request until it is unreserved
  unreserve with --slot N, end slot N's reservation

options:
  --version  print the version and exit
  --help     print this help and exit
"""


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
        """row 12: the six admin verbs the same, each with its own options (D5, D7)"""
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


if __name__ == "__main__":
    unittest.main()
