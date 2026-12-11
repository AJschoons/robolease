"""The two skills under `skills/`, in the open Agent Skills format, and the agents page that hands
them out with the onboarding prompt.

The usage skill, `skills/robolease/SKILL.md`, is for an agent on a Mac that has a pool; the setup
skill, `skills/robolease-setup/SKILL.md`, is for an agent asked to set RoboLease up. Each names only
verbs and options the commands have, read from their parsers. The setup skill's `sh` fences run in
order against the fakes, with the person's `robolease-admin converge --apply` run between the spec
and the check, as the skill has the person do.

For robolease-035 U3: both skills stay byte for byte as at `96b468a` (D10). The agents page names the
four routes the skills take, with D14's tokens, and no longer says they are in no release; its one
`sh` fence, the skills verb into `~/.claude/skills`, runs against the fakes. The install page points
to that section once and copies none of its lines. The pages' words are the Owner's copy: those
tests pin what a page must name, not how it is put.
"""
import hashlib
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

from robolease import admin, cli
from tests.fake_xcrun import runtime
from tests.lease_harness import TIMEOUT
from tests.test_docs import FENCES, LINK, PageFences, fences_of, relative_links, sections, sh_fences

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "bin"
USAGE_SKILL = "skills/robolease/SKILL.md"
SETUP_SKILL = "skills/robolease-setup/SKILL.md"
AGENTS_PAGE = "docs/agents.md"
SKILLS = {USAGE_SKILL: 80, SETUP_SKILL: 120}

# The open format: https://agentskills.io/specification
NAME_FORM = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_LIMIT = 64
DESCRIPTION_LIMIT = 1024

ANY_FENCE_OPEN = re.compile(r"^```(\S*)\s*$")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
TOP_LEVEL_OPTIONS = ("--version", "--help")
COMMAND_ENDS = (";", "|", "&&", "||", "--")

AGENTS_PAGE_LIMIT = 60
PROMPT_LIMIT = 15

# The pool the setup skill's spec declares, as the fake lists what it needs to create it.
SETUP_RUNTIME = "iOS 27.2"
SETUP_MODEL = "iPhone 17 Pro"
SETUP_DEVICE = "Pool Sim 1"

INSTALL_PAGE = "docs/install.md"
# sha256 of each root skill at `96b468a` (`git show 96b468a:<path> | shasum -a 256`).
SKILLS_AT_BASE = {
    USAGE_SKILL: "3aa6e3d957766d31558b0ea1c587448d293b0a9b6b03b1edebfc714e2c8c5ee3",
    SETUP_SKILL: "9bd2811ab78168bdb427d871b35d78e17f5f61977dedc17dc5244fe1ce50a81d",
}
# The four routes (robolease-035 D14).
VERB_LINE = "robolease-admin skills --to"
NPX_LINE = "npx skills add AJschoons/robolease@v0.1.1"
NPX_PROJECT = "https://github.com/vercel-labs/skills"
FORMULA_FOLDER = "opt/robolease/share/robolease/skills"
ADAPTER_LINK = "../adapters/claude-code/README.md"
# The agents page's one `sh` fence, and the folder it copies the skills into, under the scratch HOME.
AGENTS_FENCE_LINE = "robolease-admin skills --to ~/.claude/skills"
AGENTS_FENCE_FOLDER = ".claude/skills"
SKILL_NAMES = ("robolease", "robolease-setup")
# A folder a harness reads skills from, as a page would spell it.
SKILLS_FOLDER = re.compile(r"\.claude/skills|\.agents/skills|~/")


def read(relpath):
    return (ROOT / relpath).read_text(encoding="utf-8")


def front_matter(relpath):
    """The `key: value` lines between the file's opening `---` and the next, as a dict."""
    lines = read(relpath).splitlines()
    if not lines or lines[0] != "---":
        return {}
    fields = {}
    for line in lines[1:]:
        if line == "---":
            return fields
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return {}


def fences_with_language(relpath):
    """(language, text) for every fence in the page, in order; a bare fence's language is ""."""
    found = []
    language = None
    body = []
    for line in read(relpath).splitlines():
        if language is None:
            opening = ANY_FENCE_OPEN.match(line)
            if opening:
                language, body = opening.group(1), []
        elif line.strip() == "```":
            found.append((language, "\n".join(body) + "\n"))
            language = None
        else:
            body.append(line)
    return found


def code_items(relpath):
    """Each line of every fence, and each inline code span outside the fences."""
    items = []
    in_fence = False
    for line in read(relpath).splitlines():
        if ANY_FENCE_OPEN.match(line) or (in_fence and line.strip() == "```"):
            in_fence = not in_fence
            continue
        if in_fence:
            items.append(line)
        else:
            items.extend(CODE_SPAN.findall(line))
    return items


def commands_in(item):
    """(program, verb or None, [options]) for each `robolease` or `robolease-admin` in one code item;
    the options are the words starting `--` up to the end of that command."""
    words = item.replace('"', " ").replace("'", " ").replace("`", " ").split()
    found = []
    for index, word in enumerate(words):
        if word not in (cli.PROG, admin.PROG):
            continue
        rest = []
        for following in words[index + 1:]:
            if following in COMMAND_ENDS or following in (cli.PROG, admin.PROG):
                break
            rest.append(following)
        verb = rest[0] if rest and not rest[0].startswith("-") else None
        options = [one.split("=")[0] for one in rest if one.startswith("--")]
        found.append((word, verb, options))
    return found


def options_of(parser):
    return {option for action in parser._actions for option in action.option_strings}


def paragraphs_of(relpath):
    """The page's paragraphs, each joined into one line: split at blank lines, a list item starting a
    new one, and each fence's body a paragraph of its own."""
    found, current, in_fence = [], [], False
    for line in read(relpath).splitlines():
        closes_fence = in_fence and line.strip() == "```"
        opens_fence = not in_fence and ANY_FENCE_OPEN.match(line)
        if (closes_fence or opens_fence or not line.strip() or (not in_fence and line.startswith("- "))) and current:
            found.append(" ".join(current))
            current = []
        if closes_fence or opens_fence:
            in_fence = not in_fence
        elif line.strip():
            current.append(line.strip())
    if current:
        found.append(" ".join(current))
    return found


def github_anchor(heading):
    """The anchor GitHub gives a heading line: its text lowercased, every character but a letter, a
    digit, a space or a hyphen dropped, and each space a hyphen."""
    return re.sub(r"[^a-z0-9 -]", "", heading.lstrip("#").strip().lower()).replace(" ", "-")


class CommandsTheParsersHave(unittest.TestCase):
    """Every `robolease` and `robolease-admin` verb and option a skill or the agents page names is
    one the commands take, so an agent that copies a line never meets a usage error."""

    def assertEveryCommandParses(self, relpath):
        commands = [command for item in code_items(relpath) for command in commands_in(item)]
        self.assertNotEqual([], commands, "%s names no command" % relpath)
        unknown = []
        for program, verb, options in commands:
            verbs, parser_of = (cli.VERBS, cli._parser) if program == cli.PROG else (admin.VERBS, admin._parser)
            if verb is None:
                known = set(TOP_LEVEL_OPTIONS)
            elif verb in verbs:
                known = options_of(parser_of(verb))
            else:
                unknown.append("%s %s" % (program, verb))
                continue
            unknown.extend("%s %s %s" % (program, verb or "", option) for option in options if option not in known)
        self.assertEqual([], unknown)

    def test_the_usage_skill_names_only_verbs_and_options_the_commands_have(self):
        """D12: a verb or option the parser lacks is a usage error an agent meets on its first try"""
        self.assertEveryCommandParses(USAGE_SKILL)

    def test_the_setup_skill_names_only_verbs_and_options_the_commands_have(self):
        """D13: as for the usage skill"""
        self.assertEveryCommandParses(SETUP_SKILL)

    def test_the_agents_page_names_only_verbs_and_options_the_commands_have(self):
        """D15: the onboarding prompt's commands are ones the parsers take"""
        self.assertEveryCommandParses(AGENTS_PAGE)


class SkillFormat(unittest.TestCase):
    """The open format's front matter, and each skill's line bound."""

    def test_front_matter_is_name_and_description_only(self):
        """D11: `name` and `description`, nothing else — a harness-specific key would tie the skill to one harness"""
        for relpath in SKILLS:
            with self.subTest(relpath):
                self.assertEqual(["description", "name"], sorted(front_matter(relpath)))

    def test_name_is_the_folders_name__in_the_formats_form(self):
        """the format requires the name to match the folder, lowercase letters, digits and single hyphens, at most 64 characters"""
        for relpath in SKILLS:
            with self.subTest(relpath):
                name = front_matter(relpath).get("name", "")
                self.assertEqual(Path(relpath).parent.name, name)
                self.assertRegex(name, NAME_FORM)
                self.assertLessEqual(len(name), NAME_LIMIT)

    def test_description_is_1_to_1024_characters(self):
        """the format bounds the description, the pointer a harness keeps loaded"""
        for relpath in SKILLS:
            with self.subTest(relpath):
                description = front_matter(relpath).get("description", "")
                self.assertTrue(1 <= len(description) <= DESCRIPTION_LIMIT, len(description))

    def test_description_is_a_plain_yaml_scalar(self):
        """no `: ` and no leading quote — a strict YAML reader would refuse the front matter, and the harness the skill"""
        for relpath in SKILLS:
            with self.subTest(relpath):
                description = front_matter(relpath).get("description", "")
                self.assertNotIn(": ", description)
                self.assertFalse(description[:1] in ("'", '"'), description)

    def test_each_skill_is_within_its_line_bound(self):
        """D12 and D13: the usage skill at most 80 lines, the setup skill at most 120"""
        for relpath, limit in SKILLS.items():
            with self.subTest(relpath):
                self.assertLessEqual(len(read(relpath).splitlines()), limit)


class UsageSkill(unittest.TestCase):
    """D12: the usage skill defers to `robolease rules` and never has the agent run `robolease-admin`."""

    def test_names_robolease_rules(self):
        """the skill sends the agent to `robolease rules`, the contract it restates none of"""
        self.assertIn("robolease rules", code_items(USAGE_SKILL))

    def test_never_gives_a_robolease_admin_verb(self):
        """`robolease-admin` is the maintainer's command (`robolease rules`' last line); no line of the skill gives one of its verbs"""
        self.assertEqual([], [item for item in code_items(USAGE_SKILL)
                              if any(program == admin.PROG and verb for program, verb, _ in commands_in(item))])


class SetupSkill(unittest.TestCase):
    """D13: the person runs every `robolease-admin` line; the skill never uses `init`."""

    def test_names_no_robolease_admin_init(self):
        """D21: `init` with no simulator named `<prefix> <n>` writes a spec with no rows, so the skill writes the spec itself"""
        self.assertNotIn("robolease-admin init", read(SETUP_SKILL))

    def test_no_sh_fence_holds_a_robolease_admin_line(self):
        """an `sh` fence is a line the agent runs as its own; the person's `robolease-admin` lines sit in another fence"""
        self.assertEqual([], [fence for fence in sh_fences(SETUP_SKILL) if admin.PROG in fence])

    def test_hands_the_person_the_dry_run_then_apply(self):
        """step 4: `converge`, then `converge --apply`, each in a fence of the person's, the dry run first"""
        person = [line for language, text in fences_with_language(SETUP_SKILL) if language != "sh"
                  for line in text.splitlines() if line.startswith(admin.PROG)]

        self.assertEqual(["robolease-admin converge", "robolease-admin converge --apply"], person)


class SetupSkillFences(PageFences):
    """The setup skill's fences on a Mac whose fake lists the spec's runtime and model and no device:
    the version check, the spec, then, after the person's `converge --apply`, `status` and `run`."""

    page = SETUP_SKILL

    def setUp(self):
        super().setUp()
        self.given_devices(runtimes=[runtime(SETUP_RUNTIME)], device_types=[SETUP_MODEL])

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def run_alone(self, index):
        """Runs fence `index` by itself, after whatever the test has already run in the folder."""
        return subprocess.run(["/bin/bash", "-e", "-c", sh_fences(self.page)[index]], cwd=str(self.work),
                              env=self.fence_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=TIMEOUT)

    def spec_fence_index(self):
        return next(index for index, fence in enumerate(sh_fences(self.page)) if "pool.json" in fence)

    def test_writes_a_spec__at_the_default_path(self):
        """the spec fence leaves a spec at `~/.config/robolease/pool.json` that names the runtime and model the Mac lists"""
        self.run_fences_through(self.spec_fence_index())

        document = json.loads((self.home / ".config/robolease/pool.json").read_text(encoding="utf-8"))
        self.assertEqual([(SETUP_MODEL, SETUP_RUNTIME)], [(row["model"], row["runtime"]) for row in document["devices"]])

    def test_leaves_a_spec_that_is_already_there(self):
        """D13 step 3: never over a spec that exists — the fence fails and the file is as it was"""
        existing = self.home / ".config/robolease/pool.json"
        existing.parent.mkdir(parents=True)
        existing.write_text("{}\n", encoding="utf-8")

        with self.assertRaisesRegex(AssertionError, "%s fence %d\n" % (SETUP_SKILL, self.spec_fence_index())):
            self.run_fences_through(self.spec_fence_index())
        self.assertEqual("{}\n", existing.read_text(encoding="utf-8"))

    def test_status_and_run_lease_the_simulator__after_the_persons_converge(self):
        """after the person's `converge --apply`, the check fence's `run` prints the leased id and leaves no lease"""
        spec_index = self.spec_fence_index()
        self.run_fences_through(spec_index)
        applied = self.admin("converge", "--apply", env=self.fence_env())
        self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)

        result = self.run_alone(len(FENCES[self.page]) - 1)

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertEqual("leased %s" % self.fake.ids_named(SETUP_DEVICE)[0], result.stdout.splitlines()[-1])
        self.assertEqual([], self.stored()["leases"])


class UsageSkillFences(PageFences):
    """The usage skill's one fence, `robolease rules`, which reads nothing."""

    page = USAGE_SKILL

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_prints_the_rules(self):
        """the fence prints the rules `robolease rules` holds — the contract the skill defers to"""
        result = self.run_fence(0)

        self.assertEqual(cli.RULES + "\n", result.stdout)


class AgentsPage(unittest.TestCase):
    """D14 and D15: the page links both skills and the adapter guide, and holds the prompt."""

    def setUp(self):
        self.text = read(AGENTS_PAGE)

    def prompts(self):
        return [text for language, text in fences_with_language(AGENTS_PAGE)
                if language != "sh" and "skills/robolease-setup/SKILL.md" in text]

    def test_links_both_skills_and_the_adapter_guide(self):
        """a reader reaches each skill's file and the page on wiring another harness"""
        linked = {os.path.normpath(os.path.join("docs", target)) for target in relative_links(AGENTS_PAGE)}

        self.assertEqual(set(), {USAGE_SKILL, SETUP_SKILL, "docs/writing-an-adapter.md"} - linked)

    def test_holds_the_prompt_in_one_fence_that_is_not_sh(self):
        """the prompt is pasted into an agent, not run in a shell, and names the setup skill's path"""
        self.assertEqual(1, len(self.prompts()))

    def test_the_prompt_is_at_most_15_lines(self):
        """D15: short enough to paste and read before sending"""
        self.assertLessEqual(len(self.prompts()[0].splitlines()), PROMPT_LIMIT)

    def test_fits_in_60_lines(self):
        """D14: the page is at most 60 lines"""
        self.assertLessEqual(len(self.text.splitlines()), AGENTS_PAGE_LIMIT)


# MARK: - robolease-035 D10 · the root's skills are as at the base

class SkillsAsAtTheBase(unittest.TestCase):

    def test_each_root_skill_is_byte_for_byte_as_at_the_base(self):
        """`skills/robolease/SKILL.md` and `skills/robolease-setup/SKILL.md` are unchanged since `96b468a` — the one copy of each, read by `npx skills add`, the package and the plugin's copy (robolease-035 D10 "Those two files are not edited by this stack"; Invariants)"""
        for relpath, digest in SKILLS_AT_BASE.items():
            with self.subTest(relpath):
                self.assertEqual(digest, hashlib.sha256((ROOT / relpath).read_bytes()).hexdigest())


# MARK: - robolease-035 D14 · the agents page names the four routes

class AgentsPageRoutes(unittest.TestCase):
    """The words are the Owner's copy; each test pins a token D14's bound names."""

    def setUp(self):
        self.text = read(AGENTS_PAGE)
        self.flat = " ".join(self.text.split())
        self.items = code_items(AGENTS_PAGE)
        self.paragraphs = paragraphs_of(AGENTS_PAGE)

    def test_no_longer_says_the_skills_are_in_no_release(self):
        """the sentence that the skills are "in no release" is gone — 0.1.1 carries them (robolease-035 D14 "replacing the sentence that the skills are in no release")"""
        self.assertNotIn("in no release", self.flat)

    def test_names_no_0_1_0(self):
        """the page no longer names 0.1.0 — its one mention was the install that lacked the skills (robolease-035 "What is true at the base": `docs/agents.md:23`; D14)"""
        self.assertNotIn("0.1.0", self.text)

    def test_names_the_plugin_route__with_the_setup_skill_and_the_adapters_page(self):
        """a paragraph links the adapter's page and names the setup skill the plugin brings (robolease-035 D14 "(1) the plugin: which skills it brings (D16), with a link to the adapter's page") (assumed Q11)"""
        self.assertTrue([one for one in self.paragraphs
                         if "](%s)" % ADAPTER_LINK in one and re.search(r"(?i)robolease-setup|setup skill", one)],
                        self.paragraphs)

    def test_names_the_formulas_folder__through_the_opt_path(self):
        """the page names `…/opt/robolease/share/robolease/skills`, where the formula puts the skills, by the path that survives an upgrade (robolease-035 D14 "(2) Homebrew: the folder the formula installs them in"; D17) (assumed Q2)"""
        self.assertIn(FORMULA_FOLDER, self.text)

    def test_gives_a_link_line_from_the_formulas_folder(self):
        """a code line starts `ln -s` and links from the formula's folder (robolease-035 D14 "and the link line of D17") (assumed Q2)"""
        self.assertTrue([item for item in self.items if item.startswith("ln -s ") and FORMULA_FOLDER in item], self.items)

    def test_names_npx_skills_add_at_the_v0_1_1_tag(self):
        """a code line holds `npx skills add AJschoons/robolease@v0.1.1` — that tool pins a release as `owner/repo@tag` (robolease-035 D14 "(3) `npx skills add AJschoons/robolease@v0.1.1`")"""
        self.assertTrue([item for item in self.items if NPX_LINE in item], self.items)

    def test_gives_npx_its_g_and_a_options(self):
        """the page's code names `-g` and `-a` (robolease-035 D14 "with its `-g` and `-a` options"; outside facts: `-g` installs to the user directory, `-a` names the agent)"""
        words = {word for item in self.items for word in item.split()}

        self.assertEqual(set(), {"-g", "-a"} - words)

    def test_says_npx_collects_usage_data__and_names_disable_telemetry(self):
        """the page says the tool collects usage data and names `DISABLE_TELEMETRY`, the variable that turns it off (robolease-035 D14 "that it collects usage data and the variable that turns that off")"""
        self.assertEqual((True, True), ("usage data" in self.flat.lower(), "DISABLE_TELEMETRY" in self.text))

    def test_links_the_npx_tools_own_project(self):
        """the page links `github.com/vercel-labs/skills` — `npx skills add` is another project's tool, and its documentation is the source (robolease-035 D14 "said to be another project's tool … each from that tool's documentation") (assumed Q8)"""
        self.assertIn(NPX_PROJECT, self.text)

    def test_claims_no_folder_for_npx(self):
        """no paragraph or fence that names `npx` names a skills folder or a home path — where that tool writes is in no source read (robolease-035 D14 "and nothing about where it writes"; "Not found") (assumed Q9)"""
        about_npx = [one for one in self.paragraphs if "npx" in one]
        self.assertTrue(about_npx, "the page names no `npx`")

        self.assertEqual([], [one for one in about_npx if SKILLS_FOLDER.search(one)])

    def test_names_the_skills_verb_with_to(self):
        """a code line holds `robolease-admin skills --to` (robolease-035 D14 "(4) `robolease-admin skills --to <folder>`")"""
        self.assertTrue([item for item in self.items if VERB_LINE in item], self.items)

    def test_names_replace__beside_an_upgrade(self):
        """a paragraph names `--replace` and an upgrade — a copy goes stale when RoboLease is upgraded (robolease-035 D14 "with `--replace` after an upgrade") (assumed Q10)"""
        self.assertTrue([one for one in self.paragraphs if "--replace" in one and re.search(r"(?i)\bupgrad", one)],
                        self.paragraphs)


class AgentsPageFences(PageFences):
    """The agents page's one `sh` fence, the skills verb into `~/.claude/skills`, run from the
    checkout's `bin` in a scratch HOME (robolease-035 D15)."""

    page = AGENTS_PAGE

    def fence_env(self):
        env = super().fence_env()
        env["PATH"] = str(BIN) + os.pathsep + env["PATH"]
        return env

    def test_its_fence_is_the_skills_verb_into_the_home_skills_folder(self):
        """the page's `sh` fence holds `robolease-admin skills --to ~/.claude/skills` — the line a Claude Code user copies (robolease-035 D14 (4), D15; outside facts: Claude Code reads `~/.claude/skills/<name>/SKILL.md`) (assumed Q1)"""
        self.assertEqual([[AGENTS_FENCE_LINE]], [fence.splitlines() for fence in sh_fences(self.page)])

    def test_its_fence_copies_both_skills__byte_for_byte(self):
        """run in a scratch HOME, the fence exits 0 and leaves each root skill's bytes at `~/.claude/skills/<name>/SKILL.md` (robolease-035 D12 S1, D15 "run against the fakes where it is a `robolease` or `robolease-admin` line") (assumed Q1)"""
        self.assertTrue(sh_fences(self.page), "%s has no sh fence" % self.page)

        self.run_fence(0)

        for name in SKILL_NAMES:
            with self.subTest(name):
                written = self.home / AGENTS_FENCE_FOLDER / name / "SKILL.md"
                self.assertEqual((ROOT / "skills" / name / "SKILL.md").read_bytes(),
                                 written.read_bytes() if written.is_file() else None)


# MARK: - robolease-035 D14 · the install page points to the routes once

class InstallPagePointsToTheRoutes(unittest.TestCase):

    def setUp(self):
        self.text = read(INSTALL_PAGE)

    def test_links_the_agents_pages_routes_section_once(self):
        """the install page has one link to `agents.md`, to the section that names the skills verb — a reader of the install page finds the skills (robolease-035 D14 "`docs/install.md` gains one pointer to that section") (assumed Q14)"""
        heading = next((one for one, body in sections(AGENTS_PAGE).items() if VERB_LINE in body), None)
        self.assertIsNotNone(heading, "no `## ` section of %s names `%s`" % (AGENTS_PAGE, VERB_LINE))

        self.assertEqual(["agents.md#" + github_anchor(heading)],
                         [target for target in LINK.findall(self.text) if target.split("#")[0] == "agents.md"])

    def test_holds_no_copy_of_the_route_lines(self):
        """the install page holds none of the routes' lines — a second copy drifts from the first (robolease-035 D14 "no second copy of the lines")"""
        for line in ("npx skills add", "robolease-admin skills", "ln -s", "share/robolease/skills"):
            with self.subTest(line):
                self.assertNotIn(line, self.text)


if __name__ == "__main__":
    unittest.main()
