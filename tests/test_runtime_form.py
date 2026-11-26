"""The wanted runtime's form (D21): `--runtime` on `acquire` and `run` is 1 to 64 characters of
`[A-Za-z0-9 ._-]`, else exit 2 with nothing stored and no command started. A spec's
`default_runtime` is held to no form.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import unittest

from tests.lease_harness import OWNER, LeaseTestCase, row, sim

LONGEST_RUNTIME = "A" * 64
TOO_LONG_RUNTIME = "A" * 65


class TwoRuntimePool(LeaseTestCase):
    """Slot 1 on iOS 27.2 and slot 2 on iOS 27.1, listed and free."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2", runtime="iOS 27.1")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2, runtime="iOS 27.1"))

    def assertRefusedStoringNothing(self, result):
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())


# MARK: - R2 · a --runtime outside the form is exit 2 with nothing stored (D21)

class RuntimeOutsideTheForm(TwoRuntimePool):

    def test_exits_2_storing_nothing__for_acquire_runtime_with_a_semicolon(self):
        """`x;y` is outside the form: the runtime is stored and printed to other callers, so it is checked (D21 "else exit 2"; U2 "`acquire --runtime 'x;y'` ... exit 2 ... with nothing stored")"""
        result = self.acquire(OWNER, "--runtime", "x;y")

        self.assertRefusedStoringNothing(result)

    def test_exits_2_storing_nothing__for_acquire_runtime_of_65_characters(self):
        """65 characters is one past the form's 64 (D21 "1 to 64 characters"; U2 "a 65-character runtime are exit 2 on both verbs")"""
        result = self.acquire(OWNER, "--runtime", TOO_LONG_RUNTIME)

        self.assertRefusedStoringNothing(result)

    def test_exits_2_storing_nothing__for_acquire_runtime_empty(self):
        """an empty runtime is one short of the form's 1 — it would match every slot as a substring (D21 "1 to 64 characters")"""
        result = self.acquire(OWNER, "--runtime", "")

        self.assertRefusedStoringNothing(result)

    def test_exits_2_storing_nothing__for_acquire_runtime_with_a_non_ascii_letter(self):
        """`é` is a letter but not one of A-Z a-z — a check by `\\w` would let it through (D21 "`[A-Za-z0-9 ._-]`")"""
        result = self.acquire(OWNER, "--runtime", "iOS 27.2é")

        self.assertRefusedStoringNothing(result)

    def test_exits_2_storing_nothing__for_acquire_runtime_ending_in_a_newline(self):
        """a trailing newline is outside the form — a check anchored by `$` would let it through and print a broken line (D21 "`[A-Za-z0-9 ._-]`")"""
        result = self.acquire(OWNER, "--runtime", "iOS 27.2\n")

        self.assertRefusedStoringNothing(result)

    def test_exits_2_leasing_and_starting_nothing__for_run_runtime_with_a_semicolon(self):
        """`run` holds `--runtime` to the same form, before anything is leased or started (D21 "`--runtime` on `acquire` and `run`")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--runtime", "x;y", "--", *command)

        self.assertEqual((2, False), (result.returncode, marker.exists()), result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_exits_2_leasing_and_starting_nothing__for_run_runtime_of_65_characters(self):
        """a 65-character runtime is exit 2 on `run` too (U2 "a 65-character runtime are exit 2 on both verbs")"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--runtime", TOO_LONG_RUNTIME, "--", *command)

        self.assertEqual((2, False), (result.returncode, marker.exists()), result.stderr)
        self.assertEqual([], self.stored_leases())


# MARK: - R2 · a --runtime inside the form is taken as before (D21)

class RuntimeInsideTheForm(TwoRuntimePool):

    def test_grants_slot_1__for_acquire_runtime_ios_27_2(self):
        """a runtime with a space and a dot is inside the form (U2 "`--runtime 'iOS 27.2'` ... accepted")"""
        result = self.acquire(OWNER, "--runtime", "iOS 27.2")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])

    def test_grants_slot_2__for_acquire_runtime_7_1(self):
        """a version fragment is inside the form and still matches as a substring (U2 "`--runtime 7.1` are accepted"; 001's D23)"""
        result = self.acquire(OWNER, "--runtime", "7.1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(2, self.printed_lease(result)["slot"])

    def test_exits_3_not_2__for_acquire_runtime_of_64_characters(self):
        """64 characters is the form's longest: taken, then exhausted because no slot carries it (D21 "1 to 64 characters")"""
        result = self.acquire(OWNER, "--runtime", LONGEST_RUNTIME)

        self.assertEqual(3, result.returncode, result.stderr)

    def test_exits_3_not_2__for_acquire_runtime_using_every_kind_of_allowed_character(self):
        """upper and lower case, a digit, a space, `.`, `_` and `-` are each inside the form (D21 "`[A-Za-z0-9 ._-]`")"""
        result = self.acquire(OWNER, "--runtime", "Ab9 ._-")

        self.assertEqual(3, result.returncode, result.stderr)

    def test_exits_3_not_2__for_run_runtime_of_64_characters(self):
        """`run` takes a 64-character runtime; no slot carries it, so the pool can never meet it (D21; D11)"""
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--runtime", LONGEST_RUNTIME, "--", *command)

        self.assertEqual((3, False), (result.returncode, marker.exists()), result.stderr)

    def test_exits_0__for_run_runtime_ios_27_2(self):
        """`run --runtime 'iOS 27.2'` is taken and the command runs (D21; U2 "accepted")"""
        result = self.robolease_run("--runtime", "iOS 27.2", "--", "sh", "-c", "exit 0")

        self.assertEqual(0, result.returncode, result.stderr)


# MARK: - R2 · a spec's default runtime has no form (D21)

class DefaultRuntimeHasNoForm(LeaseTestCase):

    def test_grants_slot_1__for_a_bare_acquire_when_the_default_runtime_is_outside_the_form(self):
        """the form checks what a caller types, not the spec: a bare acquire on a `(beta)` default is granted (D21 "A spec's `default_runtime` has no such rule")"""
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 27.2 (beta)")], default_runtime="iOS 27.2 (beta)")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 27.2 (beta)"))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


if __name__ == "__main__":
    unittest.main()
