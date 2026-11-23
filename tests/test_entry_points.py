"""Behavior of the two entry points, robolease and robolease-admin, in shim and -m form."""
import contextlib
import importlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PYTHON = "/usr/bin/python3"
CLEARED = None

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# (label, command prefix, exact --version output, first-line prefix of the usage)
INVOCATIONS = (
    ("bin/robolease", (str(ROOT / "bin" / "robolease"),),
     "robolease 0.0.0\n", "usage: robolease "),
    ("bin/robolease-admin", (str(ROOT / "bin" / "robolease-admin"),),
     "robolease-admin 0.0.0\n", "usage: robolease-admin "),
    ("-m robolease.cli", (PYTHON, "-m", "robolease.cli"),
     "robolease 0.0.0\n", "usage: robolease "),
    ("-m robolease.admin", (PYTHON, "-m", "robolease.admin"),
     "robolease-admin 0.0.0\n", "usage: robolease-admin "),
)

SHIMS = INVOCATIONS[:2]

# Argument lists that are neither exactly ["--version"] nor exactly ["--help"].
USAGE_ERRORS = (
    (),
    ("frobnicate",),
    ("-h",),
    ("--vers",),
    ("--version", "--help"),
    ("--help", "--version"),
)

# (module, exact --version output, first-line prefix of the usage)
MODULES = (
    ("robolease.cli", "robolease 0.0.0\n", "usage: robolease "),
    ("robolease.admin", "robolease-admin 0.0.0\n", "usage: robolease-admin "),
)


def scratch_env(home, denylist):
    """A minimal environment: scratch HOME, system paths only, no inherited git or python state."""
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "LANG": "en_US.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    tmp = os.environ.get("TMPDIR")
    if tmp:
        env["TMPDIR"] = tmp
    if denylist is not CLEARED:
        env["ROBOLEASE_DENYLIST"] = str(denylist)
    return env


def first_line(text):
    return (text.splitlines() or [""])[0]


def call_main(module_name, argv):
    """Call <module>.main(argv) in process; returns (exit code, stdout, stderr)."""
    module = importlib.import_module(module_name)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = module.main(argv)
        except SystemExit as exc:
            code = "raised SystemExit(%r) instead of returning" % (exc.code,)
    return code, out.getvalue(), err.getvalue()


class EntryPointTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.scratch = Path(tempfile.mkdtemp(prefix="entry-points-"))
        cls.home = cls.scratch / "home"
        cls.home.mkdir()
        cls.addClassCleanup(shutil.rmtree, str(cls.scratch), True)

    def run_command(self, prefix, args, cwd=ROOT):
        return subprocess.run(
            list(prefix) + list(args),
            cwd=str(cwd),
            env=scratch_env(self.home, CLEARED),
            capture_output=True,
            text=True,
            timeout=60,
        )


# MARK: - --version is accepted and names the program and its version

class VersionFlag(EntryPointTestCase):

    def test_prints_program_and_version_on_stdout_and_exits_0__for_version(self):
        """--version prints `<program> 0.0.0` alone on stdout — a wrong name or number misleads every bug report"""
        for label, prefix, version_output, _usage in INVOCATIONS:
            with self.subTest(label):
                result = self.run_command(prefix, ["--version"])

                self.assertEqual(
                    (0, version_output, ""),
                    (result.returncode, result.stdout, result.stderr),
                )


# MARK: - --help is accepted and its usage names the program

class HelpFlag(EntryPointTestCase):

    def test_prints_usage_naming_the_program_and_exits_0__for_help(self):
        """--help's first line is `usage: <program> ` on stdout — the other entry point's help would otherwise pass for this one's"""
        for label, prefix, _version, usage_prefix in INVOCATIONS:
            with self.subTest(label):
                result = self.run_command(prefix, ["--help"])

                self.assertEqual((0, ""), (result.returncode, result.stderr))
                self.assertTrue(
                    first_line(result.stdout).startswith(usage_prefix),
                    "first line %r does not start %r" % (first_line(result.stdout), usage_prefix),
                )


# MARK: - anything else is a usage error: exit 2, usage on stderr, stdout empty

class UsageErrors(EntryPointTestCase):

    def test_exits_2_with_usage_on_stderr_and_nothing_on_stdout__for_any_other_arguments(self):
        """every argument list but --version or --help alone is refused with exit 2 — a silently accepted typo looks like success to a script"""
        for label, prefix, _version, usage_prefix in INVOCATIONS:
            for args in USAGE_ERRORS:
                with self.subTest(label, args=args):
                    result = self.run_command(prefix, args)

                    self.assertEqual((2, ""), (result.returncode, result.stdout))
                    self.assertTrue(
                        first_line(result.stderr).startswith(usage_prefix),
                        "stderr first line %r does not start %r" % (first_line(result.stderr), usage_prefix),
                    )


# MARK: - main(argv=None) returns the exit code and reads sys.argv[1:] when argv is None

class MainFunction(unittest.TestCase):

    def test_returns_0_and_prints_the_version__for_version_argv(self):
        """main(["--version"]) returns 0 rather than exiting — a console script's sys.exit(main()) needs the code returned"""
        for module_name, version_output, _usage in MODULES:
            with self.subTest(module_name):
                code, out, _err = call_main(module_name, ["--version"])

                self.assertEqual((0, version_output), (code, out))

    def test_returns_2_without_raising__for_an_unknown_argument(self):
        """main(["frobnicate"]) returns 2 instead of raising SystemExit — callers and later verbs share the exit-code table"""
        for module_name, _version, usage_prefix in MODULES:
            with self.subTest(module_name):
                code, _out, err = call_main(module_name, ["frobnicate"])

                self.assertEqual(2, code)
                self.assertTrue(first_line(err).startswith(usage_prefix), err)

    def test_reads_process_arguments__when_argv_is_none(self):
        """main() with no argv reads sys.argv[1:] — the console script calls it with no arguments"""
        for module_name, version_output, _usage in MODULES:
            with self.subTest(module_name):
                module = importlib.import_module(module_name)
                out = io.StringIO()
                with mock.patch.object(sys, "argv", ["some-launcher", "--version"]):
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                        code = module.main()

                self.assertEqual((0, version_output), (code, out.getvalue()))

    def test_package_version_is_0_0_0(self):
        """robolease.__version__ is "0.0.0" — the one place the version lives, which pyproject.toml reads"""
        package = importlib.import_module("robolease")

        self.assertEqual("0.0.0", package.__version__)


# MARK: - a shim runs from any working directory

class ShimFromAnyDirectory(EntryPointTestCase):

    def test_answers_version__when_run_from_an_unrelated_directory(self):
        """a shim finds its package from any directory — a pinned checkout is run from wherever the caller stands"""
        elsewhere = Path(tempfile.mkdtemp(dir=str(self.scratch)))
        for label, prefix, version_output, _usage in SHIMS:
            with self.subTest(label):
                result = self.run_command(prefix, ["--version"], cwd=elsewhere)

                self.assertEqual((0, version_output), (result.returncode, result.stdout))


if __name__ == "__main__":
    unittest.main()
