"""Behavior of tools/check_personal_details.py, the personal-details tripwire.

Every fixture the check would flag is assembled from parts at run time, so this file passes the
check when the check scans the repository. Names, domains and ids here are invented.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support import CLEARED, scratch_env

ROOT = Path(__file__).resolve().parent.parent
PYTHON = "/usr/bin/python3"
CHECK = ROOT / "tools" / "check_personal_details.py"

# Fixtures, assembled from parts.
MAC_HOMES = "/Us" + "ers/"
LINUX_HOMES = "/ho" + "me/"
NAME = "zor" + "bin"
AT = "@"
OUTSIDE_EMAIL = NAME + AT + "fernhollow" + ".test"
GITHUB_NOREPLY = "12345+" + NAME + AT + "users.noreply" + ".github.com"
RANDOM_ID = "3f2a9c1e" + "-" + "7b4d" + "-" + "4e8a" + "-" + "9c3f" + "-" + "a1b2c3d4e5f6"
RANDOM_PHYSICAL_ID = "3f2a9c1e" + "-" + "7b4d4e8a" + "9c3fa1b2"
RANDOM_ECID = "48613" + "92075" + "314628"
RANDOM_SERIAL = "F4KQ7" + "XWZ2M"
ZEBRA = "Zeb" + "ra Corp"
QUOKKA = "Quo" + "kka Labs"

AUTHOR = ("Test Author", "author" + AT + "example.com")
COMMITTER = ("Test Committer", "committer" + AT + "example.com")


class ScratchRepo:
    """A git repository in a scratch directory: branch main, a local example.com identity, no signing."""

    def __init__(self, path, home, init=True):
        self.path = Path(path)
        self.home = home
        if init:
            self.path.mkdir(parents=True)
            self.git("init", "-q", "-b", "main")
            self.git("config", "user.name", AUTHOR[0])
            self.git("config", "user.email", AUTHOR[1])
            self.git("config", "commit.gpgsign", "false")

    def git(self, *args, **kwargs):
        env = scratch_env(self.home, CLEARED)
        env.update(kwargs.get("extra_env") or {})
        result = subprocess.run(
            ["git"] + list(args),
            cwd=str(self.path),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), result.stderr))
        return result.stdout

    def write(self, relpath, content):
        target = self.path / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")

    def track(self, relpath, content):
        """Write a file and `git add` it, so `git ls-files` lists it."""
        self.write(relpath, content)
        self.git("add", "--", relpath)

    def write_default_denylist(self, *entries):
        info = self.path / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        (info / "personal-denylist").write_text("\n".join(entries) + "\n", encoding="utf-8")

    def commit(self, subject, body=None, author=AUTHOR, committer=COMMITTER):
        """Commit whatever is staged (or nothing) and return the full commit id."""
        args = ["-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", subject]
        if body is not None:
            args += ["-m", body]
        self.git(*args, extra_env={
            "GIT_AUTHOR_NAME": author[0],
            "GIT_AUTHOR_EMAIL": author[1],
            "GIT_COMMITTER_NAME": committer[0],
            "GIT_COMMITTER_EMAIL": committer[1],
        })
        return self.git("rev-parse", "HEAD").strip()


class CheckTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scratch = Path(tempfile.mkdtemp(prefix="check-"))
        cls.home = cls.scratch / "home"
        cls.home.mkdir()
        cls.addClassCleanup(shutil.rmtree, str(cls.scratch), True)

    def given_repo(self):
        return ScratchRepo(Path(tempfile.mkdtemp(dir=str(self.scratch))) / "repo", self.home)

    def given_topic_branch(self):
        """A repo whose main has one clean commit, with HEAD on a new branch `topic`."""
        repo = self.given_repo()
        repo.commit("base: start")
        repo.git("checkout", "-q", "-b", "topic")
        return repo

    def given_denylist(self, *lines):
        path = Path(tempfile.mkdtemp(dir=str(self.scratch))) / "denylist"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def run_check(self, cwd, *args, **kwargs):
        """Run the check from `cwd`; `denylist` is required: a path, or CLEARED."""
        denylist = kwargs["denylist"]
        return subprocess.run(
            [PYTHON, str(CHECK)] + list(args),
            cwd=str(cwd),
            env=scratch_env(self.home, denylist),
            capture_output=True,
            text=True,
            timeout=60,
        )

    def lines_starting(self, result, prefix):
        return [line for line in result.stdout.splitlines() if line.startswith(prefix)]

    def assertReports(self, result, prefix, fragment):
        """Exit 1, and exactly one stdout line starts `prefix` and goes on to mention `fragment`."""
        shown = "\n--- stdout\n%s--- stderr\n%s" % (result.stdout, result.stderr)
        lines = self.lines_starting(result, prefix)
        self.assertEqual(1, len(lines), "expected one line starting %r%s" % (prefix, shown))
        self.assertIn(fragment.lower(), lines[0][len(prefix):].lower(), shown)
        self.assertEqual(1, result.returncode, shown)

    def assertNotReported(self, result, prefix):
        self.assertEqual([], self.lines_starting(result, prefix), result.stdout + result.stderr)

    def assertClean(self, result, prefix):
        """Exit 0, and no stdout line starts `prefix`."""
        self.assertNotReported(result, prefix)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


# MARK: - the tree scan: tracked text files only, one `<file>:<line>: <rule>: <text>` line per hit

class TreeScan(CheckTestCase):

    def test_reports_file_line_rule_and_text__for_a_home_path_on_line_three(self):
        """a hit names its file, 1-based line and rule, and exits 1 — without them nobody can find what to remove"""
        repo = self.given_repo()
        repo.track("notes.txt", "first\nsecond\nsee " + MAC_HOMES + NAME + "/notes\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:3: home-path: ", NAME)

    def test_reports_each_hit_on_its_own_line__for_two_hits_in_one_file(self):
        """every hit gets its own line — stopping at the first hides the rest until the next run"""
        repo = self.given_repo()
        repo.track("notes.txt", "one\n" + MAC_HOMES + NAME + "/\nthree\nmail " + OUTSIDE_EMAIL + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:2: home-path: ", NAME)
        self.assertReports(result, "notes.txt:4: email: ", OUTSIDE_EMAIL)

    def test_exits_0__for_tracked_files_with_no_hits(self):
        """a clean tree exits 0 — a check that always fails gets switched off"""
        repo = self.given_repo()
        repo.track("notes.txt", "nothing personal here\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_does_not_report_an_untracked_file__even_with_a_hit(self):
        """only tracked files are scanned — scratch notes beside the tree would otherwise fail every run"""
        repo = self.given_repo()
        repo.track("kept.txt", "nothing personal\n")
        repo.write("loose.txt", MAC_HOMES + NAME + "/\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "loose.txt:")

    def test_skips_a_binary_file__even_with_a_hit_in_its_bytes(self):
        """binary files are skipped — byte noise would otherwise raise hits nobody can read"""
        repo = self.given_repo()
        repo.track("blob.bin", b"\x00\x01\x02" + (MAC_HOMES + NAME + "/").encode("ascii") + b"\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "blob.bin:")

    def test_reports_a_home_path__in_the_target_of_a_tracked_symlink(self):
        """git publishes a symlink as its target path — a link into a home directory leaks the name like a file would"""
        repo = self.given_repo()
        os.symlink(MAC_HOMES + NAME + "/sdk", str(repo.path / "link"))
        repo.git("add", "--", "link")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "link:1: home-path: ", NAME)

    def test_scans_only_tracked_files_under_the_given_path__when_a_path_is_given(self):
        """path arguments narrow the scan to tracked files beneath them — a scoped run reporting the whole tree is noise"""
        repo = self.given_repo()
        repo.track("alpha/one.txt", MAC_HOMES + NAME + "/\n")
        repo.track("beta/two.txt", MAC_HOMES + NAME + "/\n")

        result = self.run_check(repo.path, "alpha", denylist=CLEARED)

        self.assertReports(result, "alpha/one.txt:1: home-path: ", NAME)
        self.assertNotReported(result, "beta/two.txt:")

    def test_exits_2__for_an_unknown_flag(self):
        """an unknown flag is a usage error, exit 2 — a typo must not read as a clean pass"""
        repo = self.given_repo()
        repo.track("notes.txt", "nothing personal here\n")

        result = self.run_check(repo.path, "--frobnicate", denylist=CLEARED)

        self.assertEqual(2, result.returncode, result.stdout + result.stderr)


# MARK: - home-path: /Users/<name>/ or /home/<name>/, except you, me, example, USER

class HomePathRule(CheckTestCase):

    def test_reports_a_mac_home_path_with_a_user_name(self):
        """a macOS home path with a user name is a hit — it names the person and their machine"""
        repo = self.given_repo()
        repo.track("notes.txt", "see " + MAC_HOMES + NAME + "/notes\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: home-path: ", NAME)

    def test_reports_a_linux_home_path_with_a_user_name(self):
        """a Linux home path with a user name is a hit — the rule covers both home prefixes"""
        repo = self.given_repo()
        repo.track("notes.txt", "see " + LINUX_HOMES + NAME + "/notes\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: home-path: ", NAME)

    def test_reports_a_home_path__when_the_name_has_digits_dots_underscores_and_dashes(self):
        """a name of letters, digits, dots, underscores and dashes is still a name — `first.last` is the common form"""
        dotted = "zor.bin" + "_q-2"
        repo = self.given_repo()
        repo.track("notes.txt", "see " + MAC_HOMES + dotted + "/notes\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: home-path: ", dotted)

    def test_reports_a_home_path__when_the_name_only_begins_with_a_placeholder(self):
        """the placeholder names are exact — a prefix match would wave through real names that start with one"""
        for name in ("example" + "co", "you" + "th", "USER" + "S"):
            with self.subTest(name):
                repo = self.given_repo()
                repo.track("notes.txt", "see " + MAC_HOMES + name + "/notes\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: home-path: ", name)

    def test_allows_a_placeholder_name__under_either_home_prefix(self):
        """example, you, me and USER are placeholders — instructions need them to show a path at all"""
        for prefix in (MAC_HOMES, LINUX_HOMES):
            for name in ("example", "you", "me", "USER"):
                with self.subTest(prefix=prefix, name=name):
                    repo = self.given_repo()
                    repo.track("notes.txt", "see " + prefix + name + "/notes\n")

                    result = self.run_check(repo.path, denylist=CLEARED)

                    self.assertClean(result, "notes.txt:")


# MARK: - email: any address, except example.com, example.org and noreply@anthropic.com

class EmailRule(CheckTestCase):

    def test_reports_an_address_at_another_domain(self):
        """an address at any other domain is a hit — it reaches a real inbox"""
        repo = self.given_repo()
        repo.track("notes.txt", "write to " + OUTSIDE_EMAIL + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: email: ", OUTSIDE_EMAIL)

    def test_allows_example_domains_and_the_assistant_noreply_address(self):
        """example.com, example.org and noreply@anthropic.com are allowed — docs and commit trailers use them"""
        for address in ("someone" + AT + "example.com",
                        "someone" + AT + "example.org",
                        "noreply" + AT + "anthropic.com"):
            with self.subTest(address):
                repo = self.given_repo()
                repo.track("notes.txt", "write to " + address + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertClean(result, "notes.txt:")

    def test_reports_an_address__when_its_domain_only_begins_with_example_com(self):
        """the allowed domain is matched whole — a prefix match would pass a real domain under example.com.<tld>"""
        address = NAME + AT + "example.com" + ".fernhollow.test"
        repo = self.given_repo()
        repo.track("notes.txt", "write to " + address + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: email: ", NAME + AT)

    def test_reports_another_address__at_the_assistant_noreply_domain(self):
        """only the noreply address is allowed at that domain — a real person's address there is still personal"""
        address = NAME + AT + "anthropic.com"
        repo = self.given_repo()
        repo.track("notes.txt", "write to " + address + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: email: ", address)

    def test_reports_a_github_noreply_address__in_a_tracked_file(self):
        """the GitHub noreply allowance is for commit emails only — in a file it still names an account"""
        repo = self.given_repo()
        repo.track("notes.txt", "write to " + GITHUB_NOREPLY + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: email: ", GITHUB_NOREPLY)


# MARK: - D10 · the signers file may name the GitHub noreply address; no other file may

SIGNERS_PATH = ".github/allowed_signers"
INVENTED_KEY = "AAAAC3NzaC1lZDI1NTE5AAAAIExampleKeyExampleKeyExampleKeyExampleKey0"


def signers_line(address):
    """One allowed-signers line: principal, namespace option, key type, key."""
    return address + ' namespaces="git" ssh-ed25519 ' + INVENTED_KEY + "\n"


class SignersFile(CheckTestCase):

    def test_allows_a_github_noreply_address__in_the_signers_file(self):
        """R1: `.github/allowed_signers` names the signing key under the noreply address the tag's tagger line shows — the one tracked file that publishes it (D2, D10 R1)"""
        repo = self.given_repo()
        repo.track(SIGNERS_PATH, signers_line(GITHUB_NOREPLY))

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, SIGNERS_PATH + ":")

    def test_reports_a_github_noreply_address__in_a_file_of_the_same_name_elsewhere(self):
        """R2: the allowance is for that one path — a copy under `docs/` still names an account (D10 R2)"""
        repo = self.given_repo()
        repo.track("docs/allowed_signers", signers_line(GITHUB_NOREPLY))

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "docs/allowed_signers:1: email: ", GITHUB_NOREPLY)

    def test_reports_an_address_at_another_domain__in_the_signers_file(self):
        """R3: only the noreply domain is allowed there — a private address in the signers file is still a leak (D10 R3)"""
        repo = self.given_repo()
        repo.track(SIGNERS_PATH, signers_line(OUTSIDE_EMAIL))

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, SIGNERS_PATH + ":1: email: ", OUTSIDE_EMAIL)


# MARK: - device-id: 8-4-4-4-12 hex, either case, except repeated-digit groups or four zero groups

class DeviceIdRule(CheckTestCase):

    def test_reports_a_random_looking_id__in_either_case(self):
        """a random-looking 8-4-4-4-12 id is a hit in either case — it can be a real device's identifier"""
        for device_id in (RANDOM_ID, RANDOM_ID.upper()):
            with self.subTest(device_id):
                repo = self.given_repo()
                repo.track("notes.txt", "device " + device_id + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: device-id: ", device_id)

    def test_reports_a_random_looking_id__when_a_hyphen_joins_it_to_a_word(self):
        """an id inside a hyphenated name is still the id — simulator and log names are written `sim-<id>` and `<id>-crash.log`"""
        for text in ("boot sim-" + RANDOM_ID, RANDOM_ID + "-crash.log"):
            with self.subTest(text):
                repo = self.given_repo()
                repo.track("notes.txt", text + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: device-id: ", RANDOM_ID)

    def test_allows_an_id__when_every_group_is_one_repeated_hex_digit(self):
        """ids whose groups each repeat one hex digit are invented — tests need fake devices that look like ids"""
        for device_id in ("11111111" + "-2222-3333-4444-" + "555555555555",
                          "aaaaaaaa" + "-bbbb-cccc-dddd-" + "eeeeeeeeeeee"):
            with self.subTest(device_id):
                repo = self.given_repo()
                repo.track("notes.txt", "device " + device_id + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertClean(result, "notes.txt:")

    def test_allows_an_id__when_its_first_four_groups_are_zeros(self):
        """ids with four leading zero groups are invented — the other form tests use for fake devices"""
        device_id = "00000000" + "-0000-0000-0000-" + "3f2a9c1e7b4d"
        repo = self.given_repo()
        repo.track("notes.txt", "device " + device_id + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_reports_an_id__when_one_group_is_not_a_repeated_digit(self):
        """the repeated-digit allowance needs every group — a wider allowance would pass a real id"""
        device_id = "11111111" + "-2222-3333-4444-" + "5555555555a5"
        repo = self.given_repo()
        repo.track("notes.txt", "device " + device_id + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: device-id: ", device_id)

    def test_reports_an_id__when_only_three_leading_groups_are_zeros(self):
        """the zero allowance needs all four leading groups — three would pass ids that are mostly real"""
        device_id = "00000000" + "-0000-0000-" + "0001-" + "3f2a9c1e7b4d"
        repo = self.given_repo()
        repo.track("notes.txt", "device " + device_id + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: device-id: ", device_id)

    def test_reports_a_random_looking_8_16_id__in_either_case(self):
        """a random-looking 8-16 id is a hit in either case — it is the shape of a physical iPhone's UDID"""
        for device_id in (RANDOM_PHYSICAL_ID, RANDOM_PHYSICAL_ID.upper()):
            with self.subTest(device_id):
                repo = self.given_repo()
                repo.track("notes.txt", "device " + device_id + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: device-id: ", device_id)

    def test_reports_a_random_looking_8_16_id__when_a_hyphen_joins_it_to_a_word(self):
        """an 8-16 id inside a hyphenated name is still the id — log and folder names carry it as `<word>-<id>`"""
        repo = self.given_repo()
        repo.track("notes.txt", "open device-" + RANDOM_PHYSICAL_ID + "-crash.log\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: device-id: ", RANDOM_PHYSICAL_ID)

    def test_allows_an_8_16_shape__inside_a_longer_run_of_hex_digits(self):
        """hex on either side makes it some other value, not a device id — hashes and digests run longer"""
        for text in ("5" + RANDOM_PHYSICAL_ID, RANDOM_PHYSICAL_ID + "c"):
            with self.subTest(text):
                repo = self.given_repo()
                repo.track("notes.txt", "digest " + text + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertClean(result, "notes.txt:")

    def test_allows_an_8_16_id__when_both_groups_are_one_repeated_hex_digit(self):
        """8-16 ids whose two groups each repeat one hex digit are invented — docs and tests need a fake physical device"""
        for device_id in ("11111111" + "-" + "2222222222222222",
                          "00000000" + "-" + "0000000000000000",
                          "AAAAAAAA" + "-" + "bbbbbbbbbbbbbbbb"):
            with self.subTest(device_id):
                repo = self.given_repo()
                repo.track("notes.txt", "device " + device_id + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertClean(result, "notes.txt:")

    def test_reports_an_8_16_id__when_only_one_group_is_a_repeated_digit(self):
        """the repeated-digit allowance needs both groups — real UDIDs begin with a run like 0000"""
        for device_id in ("00000000" + "-" + "7b4d4e8a9c3fa1b2",
                          "3f2a9c1e" + "-" + "2222222222222222"):
            with self.subTest(device_id):
                repo = self.given_repo()
                repo.track("notes.txt", "device " + device_id + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: device-id: ", device_id)

    def test_reports_a_16_digit_number_standing_alone(self):
        """a 16-digit decimal standing alone is a hit — it is the shape of a device's ECID in devicectl's JSON"""
        for text in ("ecid " + RANDOM_ECID, '"ecid" : ' + RANDOM_ECID + ","):
            with self.subTest(text):
                repo = self.given_repo()
                repo.track("notes.txt", text + "\n")

                result = self.run_check(repo.path, denylist=CLEARED)

                self.assertReports(result, "notes.txt:1: device-id: ", RANDOM_ECID)

    def test_allows_a_16_digit_number__when_it_repeats_one_digit(self):
        """a run of one repeated digit is invented — docs and tests need a fake ECID"""
        repo = self.given_repo()
        repo.track("notes.txt", "ecid " + "1" * 16 + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_reports_a_15_digit_number_standing_alone(self):
        """15 digits is a hit too — an ECID below 10^15 is written with one digit fewer"""
        repo = self.given_repo()
        repo.track("notes.txt", "ecid " + RANDOM_ECID[1:] + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: device-id: ", RANDOM_ECID[1:])

    def test_allows_a_17_digit_number(self):
        """17 digits or more is no ECID — an ECID fits in 53 bits, and longer runs are nanosecond times and Int64.max"""
        repo = self.given_repo()
        repo.track("notes.txt", "at " + RANDOM_ECID + "7" + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_allows_16_digits__after_a_decimal_point(self):
        """digits after a decimal point are a fraction, not an ECID — a float's repr runs to 16 and more"""
        repo = self.given_repo()
        repo.track("notes.txt", "ratio 0." + RANDOM_ECID + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_allows_16_digits__joined_to_a_letter(self):
        """digits glued to a letter are part of a longer token, not an ECID standing alone"""
        repo = self.given_repo()
        repo.track("notes.txt", "token x" + RANDOM_ECID + " " + RANDOM_ECID + "q\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_allows_a_13_digit_number(self):
        """13 digits is a millisecond timestamp, not an ECID — reporting it would flood test fixtures"""
        repo = self.given_repo()
        repo.track("notes.txt", "at " + "1732912" + "345678" + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_reports_ten_capitals_and_digits_mixed(self):
        """ten capital letters and digits, mixed, standing alone are a hit — the shape of a recent device serial"""
        repo = self.given_repo()
        repo.track("notes.txt", "serial " + RANDOM_SERIAL + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: device-id: ", RANDOM_SERIAL)

    def test_allows_ten_capitals__with_no_digit(self):
        """a ten-letter capitalised word is not a serial — every serial seen mixes letters and digits"""
        repo = self.given_repo()
        repo.track("notes.txt", "state " + "UNRE" + "SERVED" + "\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")


# MARK: - deny-list: literals from ROBOLEASE_DENYLIST, else <git common dir>/info/personal-denylist

class DenyListRule(CheckTestCase):

    def given_padded_denylist(self):
        """A list of one name, a blank line, and a padded name."""
        return self.given_denylist(ZEBRA, "", "   " + QUOKKA + "  ")

    def test_reports_a_listed_name__in_a_different_case(self):
        """deny-list literals match case-insensitively — a lower-cased name is the same name"""
        repo = self.given_repo()
        repo.track("notes.txt", "we met " + ZEBRA.lower() + " today\n")

        result = self.run_check(repo.path, denylist=self.given_padded_denylist())

        self.assertReports(result, "notes.txt:1: deny-list: ", ZEBRA)

    def test_first_line_counts_the_non_blank_entries(self):
        """the first line says how many entries were read — a run against an empty list must not look like a real one"""
        repo = self.given_repo()
        repo.track("notes.txt", "we met " + ZEBRA.lower() + " today\n")

        result = self.run_check(repo.path, denylist=self.given_padded_denylist())

        self.assertEqual("deny-list: 2 entries", (result.stdout.splitlines() or [""])[0], result.stdout)

    def test_reports_a_padded_entry__after_trimming_it(self):
        """each entry is trimmed — stray spaces in the list must not stop a match"""
        repo = self.given_repo()
        repo.track("notes.txt", "built at " + QUOKKA + ".\n")

        result = self.run_check(repo.path, denylist=self.given_padded_denylist())

        self.assertReports(result, "notes.txt:1: deny-list: ", QUOKKA)

    def test_reports_a_listed_name__inside_a_longer_word(self):
        """entries match as substrings — a name inside a longer word is still published"""
        repo = self.given_repo()
        repo.track("notes.txt", "the " + ZEBRA.lower() + "oration\n")

        result = self.run_check(repo.path, denylist=self.given_padded_denylist())

        self.assertReports(result, "notes.txt:1: deny-list: ", ZEBRA)

    def test_first_line_says_none__when_no_list_exists(self):
        """with no list the first line says `deny-list: none` — rule 4 running against nothing must be visible"""
        repo = self.given_repo()
        repo.track("notes.txt", "nothing personal here\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertEqual("deny-list: none", (result.stdout.splitlines() or [""])[0], result.stdout)

    def test_exits_2__when_the_variable_names_a_missing_file(self):
        """a deny-list variable naming no file is a usage error — a typo in it must not silently disable rule 4"""
        repo = self.given_repo()
        repo.track("notes.txt", "nothing personal here\n")
        missing = Path(tempfile.mkdtemp(dir=str(self.scratch))) / "no-such-denylist"

        result = self.run_check(repo.path, denylist=missing)

        self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_reads_the_default_file_in_the_git_directory__when_the_variable_is_cleared(self):
        """with the variable cleared the list is <git common dir>/info/personal-denylist — the maintainer's standing list"""
        repo = self.given_repo()
        repo.write_default_denylist(ZEBRA, QUOKKA)
        repo.track("notes.txt", "we met " + ZEBRA.lower() + " today\n")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: deny-list: ", ZEBRA)

    def test_uses_the_variable_list_over_the_default_file__when_both_exist(self):
        """ROBOLEASE_DENYLIST wins over the default file — the variable is how a run points at another list"""
        repo = self.given_repo()
        repo.write_default_denylist(QUOKKA)
        repo.track("notes.txt", "we met " + ZEBRA.lower() + "\nbuilt at " + QUOKKA + "\n")

        result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "notes.txt:1: deny-list: ", ZEBRA)
        self.assertNotReported(result, "notes.txt:2:")

    def test_reads_the_main_repository_list__when_run_in_a_linked_worktree(self):
        """the default list lives in the git common dir — every session runs in a worktree, whose own git dir has none"""
        main_repo = self.given_repo()
        main_repo.commit("base: start")
        main_repo.write_default_denylist(ZEBRA, QUOKKA)
        linked_path = main_repo.path.parent / "linked"
        main_repo.git("worktree", "add", "-q", str(linked_path), "-b", "side")
        linked = ScratchRepo(linked_path, self.home, init=False)
        linked.track("notes.txt", "we met " + ZEBRA.lower() + " today\n")

        result = self.run_check(linked.path, denylist=CLEARED)

        self.assertReports(result, "notes.txt:1: deny-list: ", ZEBRA)


# MARK: - the root LICENSE's `Copyright (c)` line is exempt from rule 4 only

class LicenseExemption(CheckTestCase):

    def license_text(self, copyright_holder):
        return ("MIT License\n\nCopyright (c) 2026 " + copyright_holder
                + "\n\nPermission is hereby granted, free of charge.\n")

    def test_allows_a_listed_name__on_the_root_license_copyright_line(self):
        """the root LICENSE copyright line may hold a listed name — the licence must name its holder"""
        repo = self.given_repo()
        repo.track("LICENSE", self.license_text(ZEBRA))

        result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

        self.assertClean(result, "LICENSE:")

    def test_reports_a_listed_name__on_another_line_of_the_root_license(self):
        """the exemption is one line, not the file — the name anywhere else in LICENSE is a hit"""
        repo = self.given_repo()
        repo.track("LICENSE", "MIT License\n\nCopyright (c) 2026 " + ZEBRA
                   + "\n\nMaintained by " + ZEBRA + ".\n")

        result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "LICENSE:5: deny-list: ", ZEBRA)
        self.assertNotReported(result, "LICENSE:3:")

    def test_reports_a_listed_name__on_the_copyright_line_of_a_license_in_a_subdirectory(self):
        """only the root LICENSE is exempt — a vendored licence naming a listed person is a leak"""
        repo = self.given_repo()
        repo.track("vendor/LICENSE", self.license_text(ZEBRA))

        result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "vendor/LICENSE:3: deny-list: ", ZEBRA)

    def test_reports_a_listed_name__on_a_copyright_line_in_any_other_file(self):
        """the exemption is by exact file name — any other file with the same line is a hit"""
        for filename in ("NOTICE", "LICENSE.txt"):
            with self.subTest(filename):
                repo = self.given_repo()
                repo.track(filename, self.license_text(ZEBRA))

                result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

                self.assertReports(result, filename + ":3: deny-list: ", ZEBRA)

    def test_reports_an_email__on_the_root_license_copyright_line(self):
        """the copyright line is exempt from rule 4 alone — an address on it is still an email hit"""
        repo = self.given_repo()
        repo.track("LICENSE", self.license_text(ZEBRA + " <" + OUTSIDE_EMAIL + ">"))

        result = self.run_check(repo.path, denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "LICENSE:3: email: ", OUTSIDE_EMAIL)
        self.assertNotReported(result, "LICENSE:3: deny-list:")


# MARK: - --commits <range> scans the range's messages and emails instead of the tree

class CommitScan(CheckTestCase):

    def test_reports_a_home_path__in_a_commit_subject(self):
        """a subject hit prints `commit <12-char id>: subject: <rule>:` — messages are published with the history"""
        repo = self.given_topic_branch()
        commit_id = repo.commit("notes: moved from " + MAC_HOMES + NAME + "/notes")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": subject: home-path: ", NAME)

    def test_reports_an_email__in_a_commit_body(self):
        """a body hit prints `commit <12-char id>: body: <rule>:` — the body is published as much as the subject"""
        repo = self.given_topic_branch()
        commit_id = repo.commit("notes: add a contact", "Ask " + OUTSIDE_EMAIL + " first.")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": body: email: ", OUTSIDE_EMAIL)

    def test_reports_a_listed_name__in_a_commit_subject(self):
        """rule 4 applies to subjects — a name typed into a message is not protected by the names exemption"""
        repo = self.given_topic_branch()
        commit_id = repo.commit("notes: thank " + ZEBRA)

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": subject: deny-list: ", ZEBRA)

    def test_reports_an_author_email_at_another_domain(self):
        """an author email at another domain is a hit — commit metadata is published too"""
        repo = self.given_topic_branch()
        commit_id = repo.commit("notes: tidy", author=("Test Author", OUTSIDE_EMAIL))

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": author-email: email: ", OUTSIDE_EMAIL)

    def test_reports_a_committer_email_at_another_domain(self):
        """a committer email at another domain is a hit — it is published like the author's"""
        repo = self.given_topic_branch()
        commit_id = repo.commit("notes: tidy", committer=("Test Committer", OUTSIDE_EMAIL))

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": committer-email: email: ", OUTSIDE_EMAIL)

    def test_allows_github_noreply_author_and_committer_emails(self):
        """a users.noreply.github.com commit email is allowed — it is the private form GitHub offers"""
        repo = self.given_topic_branch()
        repo.commit("notes: tidy", author=("Test Author", GITHUB_NOREPLY),
                    committer=("Test Committer", GITHUB_NOREPLY))

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_does_not_scan_author_or_committer_names(self):
        """author and committer names are not scanned — every commit carries the author's listed name"""
        repo = self.given_topic_branch()
        repo.commit("notes: tidy", author=(ZEBRA, AUTHOR[1]), committer=(ZEBRA, COMMITTER[1]))

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertClean(result, "commit ")

    def test_allows_the_assistant_co_author_trailer__in_a_commit_body(self):
        """the Co-Authored-By trailer's noreply address is allowed — every commit here carries one"""
        repo = self.given_topic_branch()
        repo.commit("notes: tidy", "Co-Authored-By: Test Model <noreply" + AT + "anthropic.com>")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_does_not_report_a_tracked_file__when_scanning_commits(self):
        """--commits scans commits instead of the tree — the tree has its own run, and reporting it twice is noise"""
        repo = self.given_topic_branch()
        repo.track("notes.txt", "see " + MAC_HOMES + NAME + "/notes\n")
        repo.commit("notes: add notes")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "notes.txt:")

    def test_does_not_report_a_commit_outside_the_range(self):
        """only commits in the range are scanned — history already on main is not this change's to answer for"""
        repo = self.given_repo()
        repo.commit("notes: moved from " + MAC_HOMES + NAME + "/notes")
        repo.git("checkout", "-q", "-b", "topic")
        repo.commit("notes: tidy")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_exits_0__for_an_empty_range(self):
        """an empty range is clean — the runner on main itself scans main..main"""
        repo = self.given_topic_branch()

        result = self.run_check(repo.path, "--commits", "main..main", denylist=CLEARED)

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_first_line_names_the_deny_list__when_scanning_commits(self):
        """the deny-list line comes first in commit mode too — a commit run against no list must be visible"""
        repo = self.given_topic_branch()

        result = self.run_check(repo.path, "--commits", "main..main", denylist=CLEARED)

        self.assertEqual("deny-list: none", (result.stdout.splitlines() or [""])[0], result.stdout)

    def test_exits_2__for_an_unknown_range(self):
        """an unknown range is a usage error, exit 2 — a mistyped range must not read as clean"""
        repo = self.given_topic_branch()

        result = self.run_check(repo.path, "--commits", "nosuchbranch..HEAD", denylist=CLEARED)

        self.assertEqual(2, result.returncode, result.stdout + result.stderr)


# MARK: - the check passes on this repository

class ThisRepository(CheckTestCase):

    def test_exits_0__over_this_repositorys_tracked_files(self):
        """this repository's tree is clean, the check and its tests included — the tripwire must not trip on itself"""
        result = self.run_check(ROOT, denylist=CLEARED)

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
