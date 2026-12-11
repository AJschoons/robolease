"""`robolease-admin`'s lines (D2, D3): `--help` names the eight verbs, and a `release`, `init` or
`reap` line the verb does not take is exit 2 before the store, the spec or a simulator is touched.

`converge`'s own lines are in `test_converge_usage`.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import re
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, OWNER, LeaseTestCase, contents_of, lease, pid_evidence, row, sim,
)

VERB_WORDS = re.compile(r"\b(converge|init|release|reap|repair|reserve|skills|unreserve)\b")


# MARK: - R1 · `--help` names the eight verbs (D2; 006-reserve row 33; robolease-030 U3 Pages (2); robolease-035 D13)

class AdminHelp(LeaseTestCase):

    def test_names_converge_init_release_reap_reserve_and_unreserve__in_robolease_admin_help(self):
        """`--help` names all eight verbs, `repair` and `skills` among them — a maintainer has no other way to learn `init`, `release`, `reap`, `repair`, `reserve`, `skills` or `unreserve` exist (D2 "`--help` names the four verbs"; 006-reserve row 33 "names `converge`, `init`, `release`, `reap`, `reserve` and `unreserve`"; robolease-030 U3 Pages (2) "gains the verb on purpose"; robolease-035 D13 "`tests/test_admin_usage.py` … gain the eighth verb on purpose")"""
        result = self.admin("--help")

        self.assertEqual((0, ["converge", "init", "reap", "release", "repair", "reserve", "skills", "unreserve"]),
                         (result.returncode, sorted(set(VERB_WORDS.findall(result.stdout)))), result.stderr)


# MARK: - R2 · a `release` or `reap` line outside D2 is exit 2 and touches nothing (D2, D3)

class ReleaseAndReapLines(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed and booted. `session-abc` holds slot 1; slot 2's lease
    is `session-def`'s, whose pid is gone: a line that got as far as the store would reap it and
    rewrite the file, and one that got as far as a release would shut a device down."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2, state="Booted"))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK),
                         lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, evidence=pid_evidence(GONE_PID), clock=CLOCK))
        self.store_before = contents_of(self.store_path)

    def assertRefused(self, result):
        """Exit 2, the store byte for byte as it was, and no `simctl` call."""
        self.assertEqual((2, self.store_before, []),
                         (result.returncode, contents_of(self.store_path), self.fake.calls()), result.stderr)

    def test_exits_2_leaving_the_store__for_release_slot_without_force(self):
        """`release --slot 1` without `--force` is refused — taking a slot from its holder must be asked for by name, never by a near-miss line (D2 "`release` without `--force` … exit 2")"""
        self.assertRefused(self.admin("release", "--slot", "1", "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_store__for_release_force_without_slot(self):
        """`release --force` without `--slot` is refused — a force release with no slot could only mean every slot (D2 "or without `--slot` … exit 2")"""
        self.assertRefused(self.admin("release", "--force", "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_store__for_release_force_slot_0(self):
        """`--slot 0` is refused — slots start at 1, and a 0 read as "none" or "all" would release the wrong thing (D2 `--slot N`; 001's Formats "`slot` is a positive integer")"""
        self.assertRefused(self.admin("release", "--force", "--slot", "0", "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_store__for_release_force_with_owner(self):
        """`--owner` is not on the force-release line — accepting it would suggest only that owner's lease is taken, when the slot's is, whoever holds it (D2 "any other line … exit 2"; D13 "whoever holds it")"""
        self.assertRefused(self.admin("release", "--force", "--slot", "2", "--owner", OTHER_OWNER,
                                      "--spec", str(self.spec_path)))

    def test_exits_2_leaving_the_store__for_reap_with_an_extra_word(self):
        """a word `reap` does not take is refused — a mistyped flag must not run as a plain reap (D2 "any other line … exit 2")"""
        self.assertRefused(self.admin("reap", "extra", "--spec", str(self.spec_path)))


# MARK: - R2 · an `init` line outside D2 is exit 2 and writes nothing (D2, D3)

class InitLines(LeaseTestCase):
    """No file at the scratch spec path; one device the fake lists, `Example Sim 1`, so an `init`
    that got past its line would write a spec."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1))

    def assertRefused(self, result):
        """Exit 2, no spec file, and no `simctl` call."""
        self.assertEqual((2, None, []), (result.returncode, contents_of(self.spec_path), self.fake.calls()),
                         result.stderr)

    def test_exits_2_writing_no_spec__for_init_with_an_extra_word(self):
        """a word `init` does not take is refused and nothing is written — a mistyped flag must not leave a spec behind (D2 "any other line … exit 2"; U3 "`init extra` … exit 2")"""
        self.assertRefused(self.init("extra"))

    def test_exits_2_writing_no_spec__for_init_listing(self):
        """`init` takes no `--listing` — a hand-made listing would decide which devices become pool rows (D2's `init` line; D15 "It works from a live listing as D5 says"; D5 "takes no `--listing`")"""
        listing = self.given_listing_file([sim("Example Sim 1", 1)])

        self.assertRefused(self.init("--prefix", "Example Sim", "--listing", str(listing)))


if __name__ == "__main__":
    unittest.main()
