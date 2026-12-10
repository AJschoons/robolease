#!/usr/bin/python3
"""Refuse personal details in tracked files or in commit messages.

usage: check_personal_details.py [--commits <range> | --added <range>] [path ...]

`--commits` scans the range's commit messages and emails; `--added` scans the lines and paths each
commit of the range added, a merge's being those new against every parent. Exit 0 clean, 1 with hits, 2 on a usage error or an unknown range. This file is scanned like any
other, so every pattern below that could match itself is assembled from parts.
"""
import os
import re
import subprocess
import sys

EXIT_CLEAN = 0
EXIT_HITS = 1
EXIT_USAGE = 2

USAGE = "usage: check_personal_details.py [--commits <range> | --added <range>] [path ...]"
DENYLIST_VARIABLE = "ROBOLEASE_DENYLIST"
DEFAULT_DENYLIST = os.path.join("info", "personal-denylist")

HOME_PATH = re.compile(r"/(?:" + "Us" + "ers|" + "ho" + r"me)/([A-Za-z0-9._-]+)/")
PLACEHOLDER_NAMES = frozenset(("you", "me", "example", "USER"))

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAINS = frozenset(("example.com", "example.org"))
ALLOWED_EMAILS = frozenset(("noreply" + "@" + "anthropic.com",))
GITHUB_NOREPLY_DOMAIN = "users.noreply.github.com"
# The one tracked file that may name a GitHub noreply address: it publishes the signing key under it.
SIGNERS_PATH = ".github/allowed_signers"

HEX = "[0-9A-Fa-f]"
DEVICE_ID = re.compile(
    r"(?<![0-9A-Fa-f])" + "-".join(HEX + "{%d}" % n for n in (8, 4, 4, 4, 12)) + r"(?![0-9A-Fa-f])"
)
# A physical iPhone's or iPad's UDID: 8 hex digits, a hyphen, 16 hex digits.
PHYSICAL_DEVICE_ID = re.compile(
    r"(?<![0-9A-Fa-f])" + "-".join(HEX + "{%d}" % n for n in (8, 16)) + r"(?![0-9A-Fa-f])"
)
# A device's ECID as devicectl's JSON writes it: a decimal integer of 15 or 16 digits, not a fraction.
ECID = re.compile(r"(?<![0-9A-Za-z.])[0-9]{15,16}(?![0-9A-Za-z])")
# A recent device's serial number: ten capital letters and digits, both present.
SERIAL = re.compile(r"(?<![0-9A-Za-z])(?=[A-Z0-9]{0,9}[0-9])(?=[A-Z0-9]{0,9}[A-Z])[A-Z0-9]{10}(?![0-9A-Za-z])")
DEVICE_ID_PATTERNS = (DEVICE_ID, PHYSICAL_DEVICE_ID, ECID, SERIAL)

LICENSE_PATH = "LICENSE"
LICENSE_EXEMPT_PREFIX = "Copyright (c)"

# git log record: fields split by 0x1f, records by NUL (-z).
FIELD_SEPARATOR = "\x1f"
COMMIT_FORMAT = "%H%x1f%ae%x1f%ce%x1f%s%x1f%b"

# git diff-tree modes: a submodule's commit pointer, and the side of a change that has no file.
GITLINK_MODE = "160000"
DELETED_MODE = "000000"
HUNK_HEADER = re.compile(rb"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@")


class UsageError(Exception):
    pass


def scan_environment():
    """The caller's environment, read the way `git push` reads history: replace refs off, and no
    GIT_DIFF_OPTS, which overrides `-U0` with context lines that would shift the line count."""
    env = {name: value for name, value in os.environ.items() if name != "GIT_DIFF_OPTS"}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return env


def git(*args):
    result = subprocess.run(["git"] + list(args), capture_output=True, env=scan_environment())
    if result.returncode != 0:
        raise UsageError("git %s: %s" % (args[0], result.stderr.decode("utf-8", "replace").strip()))
    return result.stdout


def range_argument(argv, index, given):
    """The range after the option at argv[index]; `given` is that option's earlier range, if any."""
    if index + 1 >= len(argv) or given is not None:
        raise UsageError(USAGE)
    value = argv[index + 1]
    if value.startswith("-"):
        raise UsageError("not a range: %s" % value)
    return value


def parse_args(argv):
    """Returns (commits range or None, added range or None, paths)."""
    commit_range = None
    added_range = None
    paths = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--commits":
            commit_range = range_argument(argv, index, commit_range)
            index += 2
            continue
        if arg == "--added":
            added_range = range_argument(argv, index, added_range)
            index += 2
            continue
        if arg.startswith("-"):
            raise UsageError("unknown option: %s\n%s" % (arg, USAGE))
        paths.append(arg)
        index += 1
    if added_range is not None and (commit_range is not None or paths):
        raise UsageError("--added takes no --commits and no path\n%s" % USAGE)
    return commit_range, added_range, paths


def denylist_path():
    """The deny-list file to read, or None when the default file does not exist."""
    named = os.environ.get(DENYLIST_VARIABLE)
    if named is not None:
        if not os.path.isfile(named):
            raise UsageError("%s names no file: %r" % (DENYLIST_VARIABLE, named))
        return named
    common_dir = git("rev-parse", "--git-common-dir").decode("utf-8").strip()
    default = os.path.join(os.path.abspath(common_dir), DEFAULT_DENYLIST)
    if os.path.isfile(default):
        return default
    return None


def read_denylist(path):
    with open(path, encoding="utf-8") as handle:
        entries = [line.strip() for line in handle]
    return [entry.lower() for entry in entries if entry]


def is_allowed_email(address, allow_github_noreply):
    address = address.rstrip(".")
    domain = address.rsplit("@", 1)[1].lower()
    if address.lower() in ALLOWED_EMAILS or domain in ALLOWED_EMAIL_DOMAINS:
        return True
    return allow_github_noreply and domain == GITHUB_NOREPLY_DOMAIN


def is_invented_device_id(device_id):
    groups = device_id.lower().split("-")
    if all(len(set(group)) == 1 for group in groups):
        return True
    return all(set(group) == {"0"} for group in groups[:4])


def hits_in(text, denylist, scan_denylist=True, allow_github_noreply=False):
    """Yields (rule, matched text) for every hit in one line or field."""
    for match in HOME_PATH.finditer(text):
        if match.group(1) not in PLACEHOLDER_NAMES:
            yield "home-path", match.group(0)
    for match in EMAIL.finditer(text):
        if not is_allowed_email(match.group(0), allow_github_noreply):
            yield "email", match.group(0).rstrip(".")
    for pattern in DEVICE_ID_PATTERNS:
        for match in pattern.finditer(text):
            if not is_invented_device_id(match.group(0)):
                yield "device-id", match.group(0)
    if scan_denylist:
        lowered = text.lower()
        for entry in denylist:
            start = lowered.find(entry)
            if start >= 0:
                yield "deny-list", text[start:start + len(entry)]


def scan_tree(paths, denylist):
    root = git("rev-parse", "--show-toplevel").decode("utf-8").strip()
    listed = git("ls-files", "-z", "--full-name", "--", *paths).decode("utf-8").split("\0")
    found = 0
    for relpath in filter(None, listed):
        full = os.path.join(root, relpath)
        if os.path.islink(full):
            data = os.fsencode(os.readlink(full))
        elif os.path.isfile(full):
            with open(full, "rb") as handle:
                data = handle.read()
        else:
            continue
        if b"\0" in data:
            continue
        for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), start=1):
            exempt = relpath == LICENSE_PATH and line.startswith(LICENSE_EXEMPT_PREFIX)
            for rule, text in hits_in(line, denylist, scan_denylist=not exempt,
                                      allow_github_noreply=relpath == SIGNERS_PATH):
                print("%s:%d: %s: %s" % (relpath, number, rule, text))
                found += 1
    return found


def scan_commits(commit_range, denylist):
    log = git("log", "-z", "--format=" + COMMIT_FORMAT, "--end-of-options", commit_range, "--")
    found = 0
    for record in filter(None, log.decode("utf-8", "replace").split("\0")):
        sha, author_email, committer_email, subject, body = record.split(FIELD_SEPARATOR, 4)
        fields = (
            ("subject", subject, {}),
            ("body", body, {}),
            ("author-email", author_email, {"scan_denylist": False, "allow_github_noreply": True}),
            ("committer-email", committer_email, {"scan_denylist": False, "allow_github_noreply": True}),
        )
        for field, text, options in fields:
            for line in text.splitlines():
                for rule, hit in hits_in(line, denylist, **options):
                    if field.endswith("-email") and rule != "email":
                        continue
                    print("commit %s: %s: %s: %s" % (sha[:12], field, rule, hit))
                    found += 1
    return found


def changed_files(sha, parent):
    """{raw path bytes: (old mode, old blob, new mode, new blob, status)} for what `sha` changed
    against `parent`, or against the empty tree when `parent` is None; renames count as a delete and
    an add. Paths stay bytes: two that are not UTF-8 can decode to one name."""
    against = ["--root", sha] if parent is None else [parent, sha]
    raw = git("diff-tree", "-r", "-z", "--no-renames", "--no-commit-id", *against)
    fields = raw.split(b"\0")
    changes = {}
    for meta, path in zip(fields[0::2], fields[1::2]):
        old_mode, new_mode, old_blob, new_blob, status = meta.decode("ascii").lstrip(":").split(" ")
        changes[path] = (old_mode, old_blob, new_mode, new_blob, status[0])
    return changes


def line_count(data):
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def lines_added(change, data):
    """The 1-based numbers of the new blob's lines that are not in the old one."""
    old_mode, old_blob, _, new_blob, status = change
    if status == "A" or old_mode == GITLINK_MODE:
        return set(range(1, line_count(data) + 1))
    # A caller's diff.relative, run from a subdirectory, would make this blob-to-blob diff print nothing.
    patch = git("diff", "--no-relative", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "-U0",
                "--inter-hunk-context=0", old_blob, new_blob)
    added = set()
    number = 0
    for line in patch.split(b"\n"):
        hunk = HUNK_HEADER.match(line)
        if hunk:
            number = int(hunk.group(1))
        elif line.startswith(b"+") and number:
            added.add(number)
            number += 1
        elif line.startswith(b" ") and number:
            number += 1
    return added


def scan_commit(sha, parents, denylist):
    """Prints each hit in the lines and paths `sha` added against every parent; returns the count."""
    per_parent = [changed_files(sha, parent) for parent in parents or [None]]
    found = 0
    for raw_path in sorted(set.intersection(*(set(changes) for changes in per_parent))):
        new_mode, new_blob = per_parent[0][raw_path][2:4]
        if new_mode == GITLINK_MODE or new_mode == DELETED_MODE:
            continue
        path = raw_path.decode("utf-8", "replace")
        if all(changes[raw_path][4] == "A" for changes in per_parent):
            for rule, text in hits_in(path, denylist):
                print("commit %s: %s: path: %s: %s" % (sha[:12], path, rule, text))
                found += 1
        data = git("cat-file", "blob", new_blob)
        if b"\0" in data:
            continue
        added = set.intersection(*(lines_added(changes[raw_path], data) for changes in per_parent))
        lines = data.split(b"\n")
        for number in sorted(added):
            found += scan_added_line(sha, path, number, lines[number - 1], denylist)
    return found


def scan_added_line(sha, path, number, line, denylist):
    """Prints each hit in git's line `number`; the LICENSE exemption is decided for each piece the
    tree scan's `splitlines` makes of it."""
    found = 0
    for piece in line.decode("utf-8", "replace").splitlines():
        exempt = path == LICENSE_PATH and piece.startswith(LICENSE_EXEMPT_PREFIX)
        for rule, text in hits_in(piece, denylist, scan_denylist=not exempt,
                                  allow_github_noreply=path == SIGNERS_PATH):
            print("commit %s: %s:%d: %s: %s" % (sha[:12], path, number, rule, text))
            found += 1
    return found


def scan_added(added_range, denylist):
    listing = git("rev-list", "--reverse", "--parents", "--end-of-options", added_range, "--")
    found = 0
    for line in listing.decode("ascii").splitlines():
        sha, *parents = line.split(" ")
        found += scan_commit(sha, parents, denylist)
    return found


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    try:
        commit_range, added_range, paths = parse_args(args)
        path = denylist_path()
        denylist = read_denylist(path) if path else []
        print("deny-list: %d entries" % len(denylist) if path else "deny-list: none")
        if added_range is not None:
            found = scan_added(added_range, denylist)
        elif commit_range is None:
            found = scan_tree(paths, denylist)
        else:
            found = scan_commits(commit_range, denylist)
    except UsageError as error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    return EXIT_HITS if found else EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main())
