"""The `sh` fences of the pages a user reads: `README.md`, every page under `docs/`, the security
page and the two agent skills. Each fence
is run by a test here or named in FENCES with the reason it is not, and a fence in neither fails the
suite. A run fence runs as the page has it, with `/bin/bash -e`, in a scratch `HOME`, against the
fake `xcrun` and the fake `ps`; the test checks its exit status and the output the page states.

A page's fences run in order in one scratch folder, so a fence meets what the ones above it made.
The spec page's `json` examples each load, and the two reference pages name every verb, option,
kind, exit code and variable the code has. Every relative link in a page names a file that exists,
and the README links every page under `docs/`."""
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

from robolease import admin, cli, exits, files, spec
from tests.fake_xcrun import physical_device, runtime
from tests.lease_harness import TIMEOUT, LeaseTestCase, json_objects_in, row, sim

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
README = "README.md"
INSTALL = "docs/install.md"
AGENTS = "docs/agents.md"
SPEC = "docs/spec.md"
CLI = "docs/cli.md"
PHYSICAL = "docs/physical-devices.md"
ORCHESTRATORS = "docs/orchestrators.md"
ADAPTER = "docs/writing-an-adapter.md"
ADAPTER_README = "adapters/claude-code/README.md"
SECURITY = "SECURITY.md"
USAGE_SKILL = "skills/robolease/SKILL.md"
SETUP_SKILL = "skills/robolease-setup/SKILL.md"
VERSION = "0.1.2"

FENCE_OPEN = re.compile(r"^```sh\s*$")
JSON_FENCE_OPEN = re.compile(r"^```json\s*$")
FENCE_CLOSE = "```"


class Run:
    """A fence run by this suite, which must end with `exit_status`."""

    def __init__(self, exit_status=0):
        self.exit_status = exit_status


class Skip:
    """A fence this suite does not run, and why."""

    def __init__(self, reason):
        self.reason = reason


NETWORK = "it fetches from the network, and this suite installs nothing"

# Every `sh` fence of every page, in page order.
FENCES = {
    README: (
        Skip(NETWORK),  # brew install
        Run(),  # writes the spec
        Run(),  # converge, status, then run
    ),
    INSTALL: (
        Skip(NETWORK),  # brew tap, brew install
        Skip(NETWORK),  # pipx install
        Skip(NETWORK),  # git clone
        Run(),  # the checkout's commands on PATH, and their version
        Skip("a `claude plugin` command needs Claude Code and the network; this suite runs neither"),
    ),
    AGENTS: (
        Run(),  # robolease-admin skills --to ~/.claude/skills; tests/test_agent_skills.py runs it (robolease-035 D14, D15)
    ),
    SPEC: (
        Run(exits.UNREADABLE_STATE),  # a spec with two rows of one name
    ),
    CLI: (
        Run(9),  # run exits with its command's status
    ),
    PHYSICAL: (
        Run(),  # an iPhone row, leased by kind, then released
    ),
    ORCHESTRATORS: (
        Run(),  # one owner named by ROBOLEASE_OWNER asks twice
        Run(),  # a lease kept by --keep-pid-evidence and taken over by --inherit
    ),
    ADAPTER: (
        Run(),  # an adapter's acquire, status --json and release
    ),
    SECURITY: (
        Skip("it checks this repository's own signed history; the change that wrote it records the run"),
    ),
    USAGE_SKILL: (
        Run(),  # robolease rules
    ),
    SETUP_SKILL: (
        Run(),  # robolease --version
        Skip("it prints the Mac's own models and runtimes for the person to choose from; the fake lists only as JSON"),
        Run(),  # writes the spec where none is
        Run(),  # status and run, after the person's converge --apply; tests/test_agent_skills.py runs it
    ),
}

# The pool the README's spec declares, as the fake lists what it needs to create it.
README_RUNTIME = "iOS 27.2"
README_MODEL = "iPhone 17 Pro"
README_DEVICE = "Pool Sim 1"

# The iPhone the physical-devices page declares.
PHYSICAL_UDID = "00000000-0000-0000-0000-000000000001"
PHYSICAL_SLOT = 20

LINK = re.compile(r"\]\(([^)\s]+)\)")


def pages():
    """`README.md` and every Markdown page under `docs/`, as paths relative to the root."""
    return [README] + sorted(str(path.relative_to(ROOT)) for path in (ROOT / "docs").glob("*.md"))


def other_pages():
    """The security page and the two agent skills: read from the repository, never linked as a
    `docs/` page is, so `pages()` and the README's link check leave them out."""
    return [SECURITY, USAGE_SKILL, SETUP_SKILL]


def sh_fences(relpath):
    """The text of each `sh` fence in the page, in order."""
    return fences_of(relpath, FENCE_OPEN)


def fences_of(relpath, opening):
    """The text of each fence in the page whose opening line matches `opening`, in order."""
    fences = []
    body = None
    for line in (ROOT / relpath).read_text(encoding="utf-8").splitlines():
        if body is None:
            if opening.match(line):
                body = []
        elif line.strip() == FENCE_CLOSE:
            fences.append("\n".join(body) + "\n")
            body = None
        else:
            body.append(line)
    return fences


# MARK: - every fence is run or skipped with a reason

class EveryFenceIsAccountedFor(unittest.TestCase):

    def test_names_every_page_with_an_sh_fence(self):
        """each page holding an `sh` fence has an entry in FENCES — a new page's commands would go untested"""
        with_fences = {page for page in pages() + other_pages() if sh_fences(page)}

        self.assertEqual(set(), with_fences - set(FENCES))

    def test_has_one_entry_per_fence__on_each_page(self):
        """each page's entries match its fences one for one — an added or removed fence shifts which test checks which"""
        for page, entries in FENCES.items():
            with self.subTest(page):
                self.assertEqual(len(entries), len(sh_fences(page)))

    def test_gives_a_reason_for_every_skip(self):
        """a skipped fence says why — a fence skipped for convenience is an untested claim"""
        for page, entries in FENCES.items():
            for index, entry in enumerate(entries):
                with self.subTest(page=page, fence=index):
                    self.assertTrue(isinstance(entry, Run) or entry.reason.strip())


# MARK: - running a page's fences

class PageFences(LeaseTestCase):
    """Runs a page's fences in order in one scratch folder."""

    page = None

    def setUp(self):
        super().setUp()
        # The store at its default place under the scratch HOME, where the fences leave it.
        self.store_path = self.home / ".local/state/robolease/leases.json"

    def fence_env(self):
        """The scratch environment with the state directory left to its default under the scratch HOME."""
        return self.env(ROBOLEASE_STATE_DIR=None)

    def run_fences_through(self, last):
        """Runs the page's fences 0 to `last`, skipping the skipped ones; each must end with its exit
        status. Returns the run fences' results by index."""
        fences = sh_fences(self.page)
        entries = FENCES[self.page]
        results = {}
        for index in range(last + 1):
            if isinstance(entries[index], Skip):
                continue
            result = subprocess.run(
                ["/bin/bash", "-e", "-c", fences[index]],
                cwd=str(self.work),
                env=self.fence_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
            )
            self.assertEqual(entries[index].exit_status, result.returncode,
                             "%s fence %d\n%s%s" % (self.page, index, result.stdout, result.stderr))
            results[index] = result
        return results

    def run_fence(self, index):
        return self.run_fences_through(index)[index]


class ReadmeFences(PageFences):
    """The README's quick start: a spec, converge, status and run, on a Mac whose simulators the
    fake lists, with the README's runtime and model installed and no device yet."""

    page = README

    def setUp(self):
        super().setUp()
        self.given_devices(runtimes=[runtime(README_RUNTIME)], device_types=[README_MODEL])

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_writes_the_spec__at_the_default_path(self):
        """the spec fence leaves a spec of one row at `~/.config/robolease/pool.json` — the path every command reads by default"""
        self.run_fence(1)

        spec = json.loads((self.home / ".config/robolease/pool.json").read_text(encoding="utf-8"))
        self.assertEqual([README_DEVICE], [device["name"] for device in spec["devices"]])

    def test_converge_creates_the_simulator__and_status_shows_it_free(self):
        """the dry run says what it would create, `--apply` creates the one simulator, and `status` reads `1 of 1 slots free`"""
        result = self.run_fence(2)

        self.assertEqual(1, len(self.fake.ids_named(README_DEVICE)))
        self.assertIn("would create slot 1, %s" % README_DEVICE, result.stdout)
        self.assertIn("created slot 1, %s" % README_DEVICE, result.stdout)
        self.assertIn("1 of 1 slots free", result.stdout)

    def test_run_gives_the_command_its_device_id__and_frees_the_slot_after(self):
        """the fence's last command, `run`, hands its command the leased id in ROBOLEASE_DEVICE_ID and leaves no lease behind"""
        result = self.run_fence(2)

        self.assertEqual("leased %s" % self.fake.ids_named(README_DEVICE)[0], result.stdout.splitlines()[-1])
        self.assertEqual([], self.stored()["leases"])


class InstallFences(PageFences):
    """The install page's pinned checkout, run from a folder holding this checkout as `robolease`."""

    page = INSTALL

    def setUp(self):
        super().setUp()
        (self.work / "robolease").symlink_to(ROOT)

    def test_the_checkouts_commands_print_the_version(self):
        """with the checkout's `bin` put on PATH as the page says, both commands print the version — the checkout path needs no install"""
        result = self.run_fence(3)

        self.assertEqual("robolease %s\nrobolease-admin %s\n" % (VERSION, VERSION), result.stdout)


class SpecFences(PageFences):
    """The spec page's example of a spec that does not load."""

    page = SPEC

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_a_spec_with_two_rows_of_one_name__is_exit_5_naming_both_slots(self):
        """`status` on the page's spec exits 5 and names the two slots that share a name — as the page says"""
        result = self.run_fence(0)

        self.assertIn("slots 1, 2", result.stderr)


class CliFences(PageFences):
    """The command page's `run` example, on a pool of one free simulator at the default spec path."""

    page = CLI

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Pool Sim 1")], path=self.home / ".config/robolease/pool.json")
        self.given_devices(sim("Pool Sim 1", 1))

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_run_exits_with_its_commands_status__after_printing_the_slot(self):
        """the command sees `ROBOLEASE_SLOTS` as `1` and its exit 9 is `run`'s — what the page says it prints and exits"""
        result = self.run_fence(0)

        self.assertEqual("slot 1\n", result.stdout)


class PhysicalDevicesFences(PageFences):
    """The physical-devices page's iPhone row, on a Mac whose device listing shows that iPhone
    paired, connected and in Developer Mode, and no simulator."""

    page = PHYSICAL

    def setUp(self):
        super().setUp()
        self.given_devices()
        self.given_device_listing(physical_device(PHYSICAL_UDID))

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_acquire_by_kind_leases_slot_20__printing_its_udid__and_release_frees_it(self):
        """`acquire --kind ios-device` prints slot 20 with the UDID as `device_id`, and `release` leaves no lease — as the page says"""
        result = self.run_fence(0)

        lease = json.loads(result.stdout.splitlines()[0])
        self.assertEqual((PHYSICAL_SLOT, "ios-device", PHYSICAL_UDID), (lease["slot"], lease["kind"], lease["device_id"]))
        self.assertEqual([], self.stored_leases())

    def test_a_bare_acquire_on_that_spec_exits_4(self):
        """the same `acquire` without `--kind ios-device` exits 4 — the page says the spec has no simulator for it"""
        self.run_fence(0)

        result = self.robolease("acquire", "--owner", "my-script", env=self.fence_env())

        self.assertEqual(exits.NO_POOL, result.returncode, result.stderr)


class OrchestratorsFences(PageFences):
    """The orchestrators page's owner examples, on a pool of two free simulators at the default
    spec path, with the test process's start time readable."""

    page = ORCHESTRATORS

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Pool Sim 1"), row(2, "Pool Sim 2")], path=self.home / ".config/robolease/pool.json")
        self.given_devices(sim("Pool Sim 1", 1), sim("Pool Sim 2", 2))
        self.given_live_owner()

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_one_owner_asking_twice__holds_one_slot__and_release_gives_it_back(self):
        """both `acquire` lines print slot 1 for `job-41`, `status` names `job-41` once, and the closing `release` frees it — as the page says"""
        result = self.run_fence(0)

        leases = json_objects_in(result.stdout)
        self.assertEqual([(1, "job-41"), (1, "job-41")], [(lease["slot"], lease["owner"]) for lease in leases])
        self.assertEqual(1, result.stdout.count("job-41 "), result.stdout)
        self.assertEqual([], self.stored_leases())

    def test_inherit_carries_the_kept_lease_to_the_new_owner(self):
        """the lease `--keep-pid-evidence` kept is held by `session-b` on the same slot after `--inherit`, its simulator never shut down — as the page says"""
        result = self.run_fence(1)

        first, last = json_objects_in(result.stdout)
        self.assertEqual((first["slot"], "session-b"), (last["slot"], last["owner"]))
        self.assertEqual([("session-b", first["slot"])], [(lease["owner"], lease["slot"]) for lease in self.stored_leases()])
        # The first fence's release is the one shutdown: a lease given back and leased again would add a second.
        self.assertEqual(1, len(self.shutdowns()), self.shutdowns())


class WritingAnAdapterFences(PageFences):
    """The adapter page's three calls, on a pool of one free simulator at the default spec path."""

    page = ADAPTER

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Pool Sim 1")], path=self.home / ".config/robolease/pool.json")
        self.given_devices(sim("Pool Sim 1", 1))

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_writes_the_lease_and_the_status__then_gives_the_device_back(self):
        """`lease.json` holds a lease owned by `example-session`, `status.json` shows its slot with that owner, and `release` leaves no lease — as the page says"""
        self.run_fence(0)

        lease = json.loads((self.work / "lease.json").read_text(encoding="utf-8"))
        status = json.loads((self.work / "status.json").read_text(encoding="utf-8"))
        self.assertEqual("example-session", lease["owner"])
        self.assertEqual(["example-session"], [slot["owner"] for slot in status["slots"] if slot["slot"] == lease["slot"]])
        self.assertEqual([], self.stored_leases())


# MARK: - links

def relative_links(relpath):
    """Each link target in the page that is not a web address or an anchor in the page itself, without its anchor."""
    targets = LINK.findall((ROOT / relpath).read_text(encoding="utf-8"))
    return [target.split("#")[0] for target in targets
            if not re.match(r"[a-z]+:", target) and not target.startswith("#")]


class LinksResolve(unittest.TestCase):

    def test_every_relative_link_names_a_file_that_exists(self):
        """each relative link in the README, the adapter's page, every page under `docs/`, the security page and the skills names an existing file — a broken link strands a reader"""
        for page in pages() + other_pages() + [ADAPTER_README]:
            with self.subTest(page):
                folder = (ROOT / page).parent
                self.assertEqual([], [target for target in relative_links(page) if not (folder / target).exists()])

    def test_the_readme_links_every_page_under_docs(self):
        """the README links each `docs/*.md` — a page no link reaches is one a reader never finds"""
        linked = {os.path.normpath(target) for target in relative_links(README)}

        self.assertEqual([], [page for page in pages()[1:] if page not in linked])


# MARK: - the spec page's JSON examples load

class SpecExamplesLoad(LeaseTestCase):
    """Each `json` fence of the spec page is a whole spec, or one row, which loads as a spec's only row."""

    def load(self, document):
        if "schema" not in document:
            document = {"schema": 1, "default_runtime": "iOS 27.2", "devices": [document]}
        path = self.scratch / "example.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return spec.load(str(path))

    def test_every_example_loads(self):
        """each example spec or row on the page loads — an example a reader copies must not be exit 5"""
        for index, text in enumerate(fences_of(SPEC, JSON_FENCE_OPEN)):
            with self.subTest(fence=index):
                try:
                    self.load(json.loads(text))
                except files.Unreadable as error:
                    self.fail("%s json fence %d: %s" % (SPEC, index, error))

    def test_shows_a_row_of_every_kind(self):
        """the examples hold a row of each kind `spec.KINDS` names — a kind with no example is one a reader must guess"""
        kinds = set()
        for text in fences_of(SPEC, JSON_FENCE_OPEN):
            kinds.update(one.kind for one in self.load(json.loads(text)).rows)

        self.assertEqual(set(spec.KINDS), kinds)


# MARK: - the reference names everything the commands take

def sections(relpath):
    """The page's `## ` sections, by heading line."""
    found = {}
    heading = None
    for line in (ROOT / relpath).read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = line
            found[heading] = []
        elif heading is not None:
            found[heading].append(line)
    return {heading: "\n".join(lines) for heading, lines in found.items()}


def options_of(parser):
    return [option for action in parser._actions for option in action.option_strings]


class ReferenceIsComplete(unittest.TestCase):
    """`docs/cli.md` has a section per verb naming each option its `--help` lists, the exit codes,
    and the variables a user sets; `docs/spec.md` names every kind."""

    def verb_section(self, prog, verb):
        heading = next((line for line in sections(CLI) if "`%s %s`" % (prog, verb) in line), None)
        self.assertIsNotNone(heading, "%s has no section for %s %s" % (CLI, prog, verb))
        return sections(CLI)[heading]

    def assertNamesEveryOption(self, prog, verbs, parser_of):
        for verb in verbs:
            with self.subTest(command=prog, verb=verb):
                text = self.verb_section(prog, verb)
                self.assertEqual([], [option for option in options_of(parser_of(verb))
                                      if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(option), text)])

    def test_names_every_robolease_verb_and_its_options__in_its_section(self):
        """each `robolease` verb has a section naming every option of its `--help` — an option a reader cannot find is one an agent guesses"""
        self.assertNamesEveryOption(cli.PROG, cli.VERBS, cli._parser)

    def test_names_every_robolease_admin_verb_and_its_options__in_its_section(self):
        """each `robolease-admin` verb has a section naming every option of its `--help`"""
        self.assertNamesEveryOption(admin.PROG, admin.VERBS, admin._parser)

    def test_names_every_kind__on_the_spec_page(self):
        """`docs/spec.md` names each kind `spec.KINDS` holds — a row of an unnamed kind cannot be written from the page"""
        text = (ROOT / SPEC).read_text(encoding="utf-8")

        self.assertEqual([], [kind for kind in spec.KINDS if "`%s`" % kind not in text])

    def test_has_a_row_for_every_exit_code(self):
        """the exit-code table has a row for every integer `robolease/exits.py` defines and for converge's 1, so a code added without a row fails here — an agent acts on the code (U1 Pages (2); D3)"""
        text = sections(CLI)["## Exit codes"]
        codes = sorted({value for value in vars(exits).values() if type(value) is int} | {admin.NOT_CONVERGED})

        self.assertIn(exits.UNREADABLE_STATE, codes)
        self.assertEqual([], [code for code in codes if "| `%d` |" % code not in text])

    def test_names_every_variable_the_commands_read_or_set(self):
        """each `ROBOLEASE_` variable in `robolease/cli.py`, the test seams beginning `_ROBOLEASE_` left out, is named on the page"""
        source = (ROOT / "robolease/cli.py").read_text(encoding="utf-8")
        names = set(re.findall(r'"(ROBOLEASE_[A-Z_]+)"', source))
        text = (ROOT / CLI).read_text(encoding="utf-8")

        self.assertIn("ROBOLEASE_OWNER", names)
        self.assertEqual([], sorted(name for name in names if "`%s`" % name not in text))


if __name__ == "__main__":
    unittest.main()
