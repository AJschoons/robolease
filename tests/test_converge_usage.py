"""`robolease-admin converge`'s line (D2, D3): `--help` names the verb, and any line it does not
take is exit 2 before any `simctl` call.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import unittest

from tests.lease_harness import CLOCK, LeaseTestCase, row, sim


class ConvergeLine(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, only slot 1 listed: a run that got past its line would have
    something to create."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1))

    # MARK: - R1 · `converge [--apply] [--spec PATH]`, and nothing else (D2)

    def test_names_converge__in_robolease_admin_help(self):
        """`--help` names `converge` — the maintainer has no other way to learn the verb exists (D2 "`--help` names the four verbs")"""
        result = self.admin("--help")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("converge", result.stdout)

    def test_exits_2_with_no_simctl_call__for_converge_apply_check(self):
        """`--apply` with `--check` is a usage error — a check that also applied would create and delete under a name that promises neither (D2)"""
        result = self.converge("--apply", "--check")

        self.assertEqual((2, []), (result.returncode, self.fake.calls()), result.stderr)

    def test_exits_2_with_no_simctl_call__for_converge_check_apply(self):
        """`--check` then `--apply` is the same usage error — once `--check` is a mode, the order of the two must not let one through (D2 "`--apply` with `--check` … exit 2")"""
        result = self.converge("--check", "--apply")

        self.assertEqual((2, []), (result.returncode, self.fake.calls()), result.stderr)

    def test_exits_2_with_no_simctl_call__for_converge_listing(self):
        """converge takes no `--listing` — a stale or hand-made listing would decide what gets deleted (D2, D5 "takes no `--listing`")"""
        listing = self.given_listing_file([sim("Example Sim 1", 1)])

        result = self.converge("--listing", str(listing))

        self.assertEqual((2, []), (result.returncode, self.fake.calls()), result.stderr)

    def test_exits_2_with_no_simctl_call__for_converge_with_an_extra_word(self):
        """a word converge does not take is a usage error — a mistyped flag must not run as a plain converge (D2 "any other line … exit 2")"""
        result = self.converge("extra")

        self.assertEqual((2, []), (result.returncode, self.fake.calls()), result.stderr)


if __name__ == "__main__":
    unittest.main()
