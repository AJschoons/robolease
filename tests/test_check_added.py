"""Behavior of tools/check_personal_details.py --added <range>: every line a past commit added.

The repository goes public with its whole history, so a line a commit added and a later commit
deleted is still published. Every fixture the check would flag is assembled from parts at run
time, so this file passes the check when the check scans the repository. Names, domains and ids
here are invented.
"""
import os
import subprocess
import unittest

from tests.support import CLEARED, scratch_env
from tests.test_check_personal_details import (
    AT,
    CHECK,
    GITHUB_NOREPLY,
    MAC_HOMES,
    NAME,
    OUTSIDE_EMAIL,
    PYTHON,
    QUOKKA,
    RANDOM_ID,
    ZEBRA,
    SIGNERS_PATH,
    CheckTestCase,
    signers_line,
)

HOME_LINE = "see " + MAC_HOMES + NAME + "/notes"
INVENTED_ID = "0000" + "0000-0000-0000-0000-" + "000000000001"
PLACEHOLDER_HOME_LINE = "see " + MAC_HOMES + "you" + "/notes"
EXAMPLE_EMAIL = "someone" + AT + "example.com"


def license_text(copyright_holder):
    """A root licence whose line 3 is the `Copyright (c)` line."""
    return ("MIT License\n\nCopyright (c) 2026 " + copyright_holder
            + "\n\nPermission is hereby granted, free of charge.\n")


class AddedTestCase(CheckTestCase):

    def given_main_with(self, relpath, content):
        """A repo whose main has one commit tracking `relpath`, with HEAD on a new branch `topic`."""
        repo = self.given_repo()
        repo.track(relpath, content)
        repo.commit("base: start")
        repo.git("checkout", "-q", "-b", "topic")
        return repo

    def commit_file(self, repo, relpath, content, subject="notes: update"):
        """Track `relpath` with `content`, commit it, and return the full commit id."""
        repo.track(relpath, content)
        return repo.commit(subject)

    def merge_expecting_conflict(self, repo, branch):
        """Start merging `branch` into HEAD and leave the conflict for the test to resolve."""
        subprocess.run(
            ["git", "merge", "-q", "--no-ff", branch],
            cwd=str(repo.path),
            env=scratch_env(repo.home, CLEARED),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertTrue((repo.path / ".git" / "MERGE_HEAD").exists(), "the merge did not stop on a conflict")

    def commit_raw_tree(self, repo, files):
        """Commit on HEAD a tree holding exactly `files`, raw path bytes to content bytes, built with
        `git mktree` so a path need not be UTF-8; return the full commit id."""
        listing = b"".join(b"100644 blob " + self.git_bytes(repo, "hash-object", "-w", "--stdin", stdin=content)
                           + b"\t" + path + b"\0" for path, content in sorted(files.items()))
        tree = self.git_bytes(repo, "mktree", "-z", stdin=listing).decode("ascii")
        commit_id = repo.git("commit-tree", tree, "-p", "HEAD", "-m", "notes: raw paths").strip()
        repo.git("update-ref", "HEAD", commit_id)
        return commit_id

    def git_bytes(self, repo, *args, stdin):
        result = subprocess.run(["git"] + list(args), cwd=str(repo.path), env=scratch_env(repo.home, CLEARED),
                                input=stdin, capture_output=True, timeout=60)
        self.assertEqual(0, result.returncode, result.stderr)
        return result.stdout.strip()


# MARK: - R1 · --added reports each line a commit in the range added that holds a hit

class AddedLines(AddedTestCase):

    def test_reports_commit_path_line_and_rule__for_a_line_the_commit_added(self):
        """a hit prints `commit <12-char id>: <path>:<line>: <rule>:` and exits 1 — the id, path and line say what to rewrite (assumed Q1, Q2)"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", "first\nsecond\n" + HOME_LINE + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:3: home-path: ", NAME)

    def test_reports_a_line__when_a_later_commit_deleted_it(self):
        """a line deleted later is still reported at the commit that added it — history keeps it after the tree drops it"""
        repo = self.given_topic_branch()
        adding_id = self.commit_file(repo, "notes.txt", "keep\n" + HOME_LINE + "\n", "notes: add")
        self.commit_file(repo, "notes.txt", "keep\n", "notes: remove the path")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + adding_id[:12] + ": notes.txt:2: home-path: ", NAME)

    def test_reports_each_hit_on_its_own_line__for_two_hits_in_one_commit(self):
        """every added hit gets its own line — stopping at the first hides the rest until the next sweep"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", HOME_LINE + "\ntwo\nmail " + OUTSIDE_EMAIL + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:1: home-path: ", NAME)
        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:3: email: ", OUTSIDE_EMAIL)

    def test_reports_a_line_the_commit_changed_into_a_hit(self):
        """a changed line is an added line — editing an existing line is how most leaks get in"""
        repo = self.given_main_with("notes.txt", "alpha\nbeta\ngamma\n")
        commit_id = self.commit_file(repo, "notes.txt", "alpha\nwrite to " + OUTSIDE_EMAIL + "\ngamma\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:2: email: ", OUTSIDE_EMAIL)

    def test_does_not_report_an_unchanged_line__in_a_file_the_commit_changed(self):
        """only added lines count — a hit already on main would otherwise fail every change that touches its file"""
        repo = self.given_main_with("notes.txt", HOME_LINE + "\n")
        self.commit_file(repo, "notes.txt", HOME_LINE + "\na clean line\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_does_not_report_a_file_the_commit_deleted(self):
        """a deletion adds no line — removing a leak must not be reported as one"""
        repo = self.given_main_with("notes.txt", "keep\n" + HOME_LINE + "\n")
        repo.git("rm", "-q", "--", "notes.txt")
        repo.commit("notes: remove")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_reports_a_listed_name__in_an_added_line(self):
        """the deny-list applies to added lines — the sweep runs with it present to find names the built-in rules cannot"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", "we met " + ZEBRA.lower() + " today\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:1: deny-list: ", ZEBRA)

    def test_reports_the_last_line__when_the_file_has_no_final_newline(self):
        """a last line without a newline is still a line — a parser tripping on the no-newline marker would drop it"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", "first\n" + HOME_LINE)

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:2: home-path: ", NAME)

    def test_reports_the_whole_path__when_it_holds_spaces(self):
        """a path with spaces is printed whole — a cut path sends the reader to a file that does not exist"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "my notes/plan one.txt", HOME_LINE + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": my notes/plan one.txt:1: home-path: ", NAME)

    def test_reports_a_listed_name__in_the_path_of_an_added_file(self):
        """a path is published with the history — a client's name as a folder leaks it however clean the content (assumed Q5)"""
        repo = self.given_topic_branch()
        relpath = "clients/" + QUOKKA + "/plan.txt"
        commit_id = self.commit_file(repo, relpath, "nothing personal here\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(QUOKKA))

        self.assertReports(result, "commit " + commit_id[:12] + ": " + relpath + ": path: deny-list: ", QUOKKA)

    def test_allows_the_tree_scans_exemptions__in_added_lines(self):
        """example addresses, invented ids and placeholder homes pass as in the tree scan — the docs are full of them (assumed Q7)"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "notes.txt", "write to " + EXAMPLE_EMAIL + "\nid " + INVENTED_ID + "\n"
                         + PLACEHOLDER_HOME_LINE + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_reports_a_github_noreply_address__in_an_added_line(self):
        """the GitHub noreply allowance is for commit emails — in a file's line it names an account, as in the tree scan (assumed Q7)"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", "write to " + GITHUB_NOREPLY + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:1: email: ", GITHUB_NOREPLY)

    def test_allows_a_github_noreply_address__in_a_line_added_to_the_signers_file(self):
        """R4: a commit adding the signing key's line to `.github/allowed_signers` is clean, as the tree scan of it is (D10 R4)"""
        repo = self.given_topic_branch()
        self.commit_file(repo, SIGNERS_PATH, signers_line(GITHUB_NOREPLY))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_reports_a_github_noreply_address__in_a_signers_line_added_to_another_path(self):
        """R4: the same line added at any other path is a hit — the allowance follows the path, not the line's shape (D10 R4)"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, ".github/allowed_signers.old", signers_line(GITHUB_NOREPLY))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": .github/allowed_signers.old:1: email: ",
                           GITHUB_NOREPLY)

    def test_reports_a_random_device_id__in_an_added_line(self):
        """a random-looking device id in an added line is a hit — a real UDID in history identifies a device (assumed Q7)"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "notes.txt", "device " + RANDOM_ID + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:1: device-id: ", RANDOM_ID)

    def test_reports_a_home_path__in_the_target_of_an_added_symlink(self):
        """git publishes a symlink as its target, scanned as line 1 as the tree scan does (assumed Q6)"""
        repo = self.given_topic_branch()
        os.symlink(MAC_HOMES + NAME + "/sdk", str(repo.path / "link"))
        repo.git("add", "--", "link")
        commit_id = repo.commit("tools: link the sdk")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": link:1: home-path: ", NAME)


# MARK: - R1 · renamed, copied and merged lines are not missed

class AddedRenamesAndMerges(AddedTestCase):

    def test_reports_a_line_added_to_a_renamed_file__under_its_new_path(self):
        """a line added in a rename is reported at the new path — a parser that skips renames reports a clean history that is not"""
        clean = "line one\nline two\nline three\nline four\nline five\nline six\n"
        repo = self.given_main_with("notes.txt", clean)
        repo.git("mv", "notes.txt", "guide.txt")
        commit_id = self.commit_file(repo, "guide.txt", clean + HOME_LINE + "\n", "notes: rename and extend")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": guide.txt:7: home-path: ", NAME)

    def test_reports_every_line_of_a_renamed_file__at_the_renaming_commit(self):
        """a rename publishes its lines under a new path, so they count as added — the tripwire reads more, not less (assumed Q3)"""
        repo = self.given_main_with("notes.txt", "keep\n" + HOME_LINE + "\n")
        repo.git("mv", "notes.txt", "moved.txt")
        commit_id = repo.commit("notes: rename")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": moved.txt:2: home-path: ", NAME)

    def test_reports_every_line_of_a_copied_file__at_the_copying_commit(self):
        """a copy is a new file, so every line it holds counts as added — copy detection must not hide it (assumed Q3)"""
        repo = self.given_main_with("notes.txt", "keep\n" + HOME_LINE + "\n")
        commit_id = self.commit_file(repo, "copy.txt", "keep\n" + HOME_LINE + "\n", "notes: copy")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": copy.txt:2: home-path: ", NAME)

    def test_reports_a_line_a_conflict_resolution_added__at_the_merge(self):
        """a conflict resolution can add a line no parent has — skipping merges would miss it (assumed Q4)"""
        repo = self.given_main_with("notes.txt", "one\ntwo\nthree\n")
        self.commit_file(repo, "notes.txt", "one\ntwo from topic\nthree\n", "notes: topic's two")
        repo.git("checkout", "-q", "-b", "side", "main")
        self.commit_file(repo, "notes.txt", "one\ntwo from side\nthree\n", "notes: side's two")
        repo.git("checkout", "-q", "topic")
        self.merge_expecting_conflict(repo, "side")
        repo.track("notes.txt", "one\n" + HOME_LINE + "\nthree\n")
        merge_id = repo.commit("merge side")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + merge_id[:12] + ": notes.txt:2: home-path: ", NAME)

    def test_reports_a_side_branch_commits_line__when_the_range_ends_in_a_merge(self):
        """a merged side branch's commits are in the range — walking first parents only would miss their lines"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "a.txt", "nothing personal here\n", "notes: topic's file")
        repo.git("checkout", "-q", "-b", "side", "main")
        side_id = self.commit_file(repo, "b.txt", HOME_LINE + "\n", "notes: side's file")
        repo.git("checkout", "-q", "topic")
        repo.git("merge", "-q", "--no-ff", "-m", "merge side", "side")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + side_id[:12] + ": b.txt:1: home-path: ", NAME)


# MARK: - R1 · a caller's diff settings and replace refs hide no hit (end-of-stack F2, F3, F4)

class AddedUnderTheCallersDiffSettings(AddedTestCase):

    def run_with(self, cwd, env):
        return subprocess.run([PYTHON, str(CHECK), "--added", "main..HEAD"], cwd=str(cwd), env=env,
                              capture_output=True, text=True, timeout=60)

    def test_reports_a_line_after_a_blank_one__with_context_forced_and_blank_context_suppressed(self):
        """`GIT_DIFF_OPTS=-u3` and `diff.suppressBlankEmpty=true` print a blank context line as an empty line; the hit after it is still reported on its own line (end-of-stack F2)"""
        repo = self.given_main_with("notes.txt", "first\n\nlast\n")
        commit_id = self.commit_file(repo, "notes.txt", "first\n\n" + HOME_LINE + "\nlast\n")
        repo.git("config", "diff.suppressBlankEmpty", "true")
        env = scratch_env(self.home, CLEARED)
        env["GIT_DIFF_OPTS"] = "-u3"

        result = self.run_with(repo.path, env)

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:3: home-path: ", NAME)

    def test_reports_a_changed_files_line__run_from_a_subdirectory_with_relative_diffs(self):
        """`diff.relative=true` run from a subdirectory makes a blob-to-blob diff print nothing; the hit in a file the commit changed is still reported (end-of-stack F3)"""
        repo = self.given_main_with("notes.txt", "first\nlast\n")
        repo.track("sub/keep.txt", "keep\n")
        commit_id = self.commit_file(repo, "notes.txt", "first\n" + HOME_LINE + "\nlast\n")
        repo.git("config", "diff.relative", "true")

        result = self.run_with(repo.path / "sub", scratch_env(self.home, CLEARED))

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:2: home-path: ", NAME)

    def test_reports_a_line_in_a_blob_a_replace_ref_hides(self):
        """a local `git replace` of the added blob by a clean one changes nothing `git push` sends; the hit in the original is still reported (end-of-stack F4)"""
        repo = self.given_main_with("notes.txt", "first\nlast\n")
        commit_id = self.commit_file(repo, "notes.txt", "first\n" + HOME_LINE + "\nlast\n")
        dirty_blob = repo.git("rev-parse", commit_id + ":notes.txt").strip()
        clean_blob = repo.git("rev-parse", "main:notes.txt").strip()
        repo.git("replace", dirty_blob, clean_blob)

        result = self.run_with(repo.path, scratch_env(self.home, CLEARED))

        self.assertReports(result, "commit " + commit_id[:12] + ": notes.txt:2: home-path: ", NAME)


# MARK: - R1 · paths that are not UTF-8 are each their own file (gate F2)



class AddedRawPaths(AddedTestCase):

    def test_reports_a_listed_name__in_one_of_two_added_paths_that_decode_alike(self):
        """two paths differing only in bytes that are not UTF-8 are two files — keyed by a decoded name, one file's lines are never read"""
        repo = self.given_topic_branch()
        commit_id = self.commit_raw_tree(repo, {b"n\xfe": ZEBRA.encode("ascii") + b"\n", b"n\xff": b"nothing\n"})

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": n�:1: deny-list: ", ZEBRA)

    def test_reports_a_listed_name__in_an_added_path_that_decodes_like_a_path_the_commit_deleted(self):
        """an added file is read even when the commit deletes a path that decodes alike — the deletion must not stand in for the add"""
        repo = self.given_topic_branch()
        self.commit_raw_tree(repo, {b"n\xff": b"nothing\n"})
        commit_id = self.commit_raw_tree(repo, {b"n\xfe": ZEBRA.encode("ascii") + b"\n"})

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": n�:1: deny-list: ", ZEBRA)


# MARK: - R2 · a clean range exits 0, after the deny-list line

class AddedCleanRange(AddedTestCase):

    def test_exits_0_after_the_deny_list_line__for_a_range_with_no_hit(self):
        """a clean range prints the deny-list line and exits 0 — the sweep's report quotes that line and status"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "notes.txt", "nothing personal here\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA, QUOKKA))

        self.assertEqual("deny-list: 2 entries", (result.stdout.splitlines() or [""])[0], result.stdout)
        self.assertClean(result, "commit ")

    def test_exits_0_after_the_deny_list_line__for_an_empty_range(self):
        """an empty range is clean, as in --commits — the gate on main itself scans main..main (assumed Q10)"""
        repo = self.given_topic_branch()

        result = self.run_check(repo.path, "--added", "main..main", denylist=CLEARED)

        self.assertEqual("deny-list: none", (result.stdout.splitlines() or [""])[0], result.stdout)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


# MARK: - R3 · an unknown range, --added with --commits, or --added with a path, exits 2

class AddedUsage(AddedTestCase):

    def test_exits_2__for_an_unknown_range(self):
        """an unknown range is a usage error, exit 2 — a mistyped range must not read as a clean history"""
        repo = self.given_topic_branch()
        for commit_range in ("nosuchbranch..HEAD", "nosuchbranch"):
            with self.subTest(commit_range):
                result = self.run_check(repo.path, "--added", commit_range, denylist=CLEARED)

                self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_exits_2__when_added_is_given_with_commits(self):
        """--added and --commits are one mode each — a run that silently drops one reports half a sweep as whole"""
        repo = self.given_topic_branch()
        for args in (("--added", "main..HEAD", "--commits", "main..HEAD"),
                     ("--commits", "main..HEAD", "--added", "main..HEAD")):
            with self.subTest(args):
                result = self.run_check(repo.path, *args, denylist=CLEARED)

                self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_exits_2__when_added_is_given_with_a_path(self):
        """--added takes no path — a path the run ignores would make a whole-history result look scoped, or the reverse"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "notes.txt", "nothing personal here\n")
        for args in (("--added", "main..HEAD", "notes.txt"), ("notes.txt", "--added", "main..HEAD")):
            with self.subTest(args):
                result = self.run_check(repo.path, *args, denylist=CLEARED)

                self.assertEqual(2, result.returncode, result.stdout + result.stderr)

    def test_exits_2__for_a_missing_dashed_or_repeated_range(self):
        """a missing, dashed or repeated range is a usage error as in --commits — a dashed one would reach git as an option (assumed Q8)"""
        repo = self.given_topic_branch()
        for args in (("--added",),
                     ("--added", "--all"),
                     ("--added", "-p"),
                     ("--added", "main..HEAD", "--added", "main..HEAD")):
            with self.subTest(args):
                result = self.run_check(repo.path, *args, denylist=CLEARED)

                self.assertEqual(2, result.returncode, result.stdout + result.stderr)


# MARK: - R4 · a root commit's lines are scanned

class AddedRootCommit(AddedTestCase):

    def test_reports_a_root_commits_line__over_the_whole_history(self):
        """the root commit has no parent to diff against, and its lines are still scanned — it holds the first copy of everything"""
        repo = self.given_repo()
        root_id = self.commit_file(repo, "notes.txt", HOME_LINE + "\n", "base: start")
        self.commit_file(repo, "later.txt", "nothing personal here\n", "notes: later")

        result = self.run_check(repo.path, "--added", "main", denylist=CLEARED)

        self.assertReports(result, "commit " + root_id[:12] + ": notes.txt:1: home-path: ", NAME)

    def test_reports_a_root_commits_line__when_it_is_the_only_commit(self):
        """a history of one root commit is scanned — a new repository's first commit is published like any other"""
        repo = self.given_repo()
        root_id = self.commit_file(repo, "notes.txt", HOME_LINE + "\n", "base: start")

        result = self.run_check(repo.path, "--added", "HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + root_id[:12] + ": notes.txt:1: home-path: ", NAME)


# MARK: - R5 · a file holding a NUL is skipped, and the root LICENSE's Copyright (c) line is exempt from the deny-list

class AddedSkipsAndExemptions(AddedTestCase):

    def test_skips_a_file__when_it_holds_a_nul_past_gits_binary_window(self):
        """a NUL anywhere makes the file skipped, as in the tree scan — not only within the first 8000 bytes git's diff looks at"""
        repo = self.given_topic_branch()
        content = b"clean line\n" * 1000 + b"\x00\n" + (HOME_LINE + "\n").encode("ascii")
        self.commit_file(repo, "data.txt", content)

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_skips_a_binary_file__even_with_a_hit_in_its_bytes(self):
        """binary files are skipped, as in the tree scan — byte noise would otherwise raise hits nobody can read"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "blob.bin", b"\x00\x01\x02" + (MAC_HOMES + NAME + "/").encode("ascii") + b"\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_reports_a_line__when_the_file_held_a_nul_before_the_commit_and_none_after(self):
        """the commit's own version decides — git calls the pair binary, and following it would hide every added line (assumed Q9)"""
        repo = self.given_main_with("data.txt", b"\x00\x01 header\n")
        commit_id = self.commit_file(repo, "data.txt", HOME_LINE + "\n")

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=CLEARED)

        self.assertReports(result, "commit " + commit_id[:12] + ": data.txt:1: home-path: ", NAME)

    def test_allows_a_listed_name__on_the_root_license_copyright_line(self):
        """the root LICENSE copyright line may hold a listed name — the licence must name its holder"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "LICENSE", license_text(ZEBRA))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertClean(result, "commit ")

    def test_reports_an_email__on_the_root_license_copyright_line(self):
        """the copyright line is exempt from the deny-list alone — an address on it is still an email hit"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "LICENSE", license_text(ZEBRA + " <" + OUTSIDE_EMAIL + ">"))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": LICENSE:3: email: ", OUTSIDE_EMAIL)
        self.assertNotReported(result, "commit " + commit_id[:12] + ": LICENSE:3: deny-list:")

    def test_reports_a_listed_name__after_a_carriage_return_on_the_root_license_copyright_line(self):
        """the exemption covers what the tree scan reads as the copyright line, and a `\\r` ends that line there — text after it is not exempt"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "LICENSE", license_text("Example Holder\r" + ZEBRA))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": LICENSE:3: deny-list: ", ZEBRA)

    def test_reports_a_listed_name__on_the_copyright_line_of_a_license_in_a_subdirectory(self):
        """only the root LICENSE is exempt, as in the tree scan — a vendored licence naming a listed person is a leak"""
        repo = self.given_topic_branch()
        commit_id = self.commit_file(repo, "vendor/LICENSE", license_text(ZEBRA))

        result = self.run_check(repo.path, "--added", "main..HEAD", denylist=self.given_denylist(ZEBRA))

        self.assertReports(result, "commit " + commit_id[:12] + ": vendor/LICENSE:3: deny-list: ", ZEBRA)


# MARK: - R6 · the tree scan and --commits do not report added lines

class ExistingModesUnchanged(AddedTestCase):

    def test_commits_mode_does_not_report_an_added_line(self):
        """--commits still scans messages and emails only — added lines are --added's, and reporting them twice is noise"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "notes.txt", HOME_LINE + "\n", "notes: add notes")

        result = self.run_check(repo.path, "--commits", "main..HEAD", denylist=CLEARED)

        self.assertClean(result, "commit ")

    def test_tree_scan_does_not_report_a_line_a_past_commit_deleted(self):
        """the tree scan still reads the tracked files only — history is --added's, and a clean tree must still pass"""
        repo = self.given_topic_branch()
        self.commit_file(repo, "notes.txt", "keep\n" + HOME_LINE + "\n", "notes: add")
        self.commit_file(repo, "notes.txt", "keep\n", "notes: remove the path")

        result = self.run_check(repo.path, denylist=CLEARED)

        self.assertClean(result, "notes.txt:")


if __name__ == "__main__":
    unittest.main()
