"""`robolease acquire` against a declared pool and a fake `xcrun`: owner, locations, membership,
no pool, the grant, runtime selection, renewal, exhaustion and exclusivity; pid evidence and
`--ttl`, the holder's own lease under reaping, the runtime move, and the holder's releasing lease.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import fcntl
import json
import os
import time
import unittest

from tests.lease_harness import (
    CLOCK, DEFAULT_TIME_LIMIT, GONE_PID, OTHER_OWNER, OWNER, RESTARTED, STARTED, THIRD_OWNER, TIMEOUT,
    LeaseTestCase, device_id, lease, lines_naming, now, pid_evidence, row, sim,
)


class TwoSlotPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, both listed; slot 2 already leased to another owner, so a
    granted lease is on slot 1 and a refused call has a store to leave alone."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))


# MARK: - R2 · the owner is named by flag or environment, and must be well-formed (D3; AQ16)

class OwnerIsNamed(TwoSlotPool):

    def test_records_the_flag_owner__when_flag_and_environment_both_name_one(self):
        """`--owner` beats ROBOLEASE_OWNER — a stale environment owner would take a lease the caller named for itself"""
        result = self.acquire("session-flag", env=self.env(ROBOLEASE_OWNER="session-env"))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("session-flag", self.printed_lease(result).get("owner"))

    def test_records_the_environment_owner__when_no_flag_is_given(self):
        """ROBOLEASE_OWNER names the owner when `--owner` is absent — a hook-set owner would otherwise be ignored"""
        result = self.robolease("acquire", "--spec", str(self.spec_path),
                                env=self.env(ROBOLEASE_OWNER="session-env"))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("session-env", self.printed_lease(result).get("owner"))

    def test_exits_2_and_leaves_the_store_untouched__when_no_owner_is_named(self):
        """no `--owner` and no ROBOLEASE_OWNER is a usage error — an ownerless lease can never be renewed or released"""
        before = self.store_snapshot()

        result = self.robolease("acquire", "--spec", str(self.spec_path))

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_exits_2_and_leaves_the_store_untouched__for_an_owner_outside_the_allowed_form(self):
        """an owner outside [A-Za-z0-9._:-], empty, or over 128 characters is refused — it is printed to other callers and must be safe to show"""
        for owner in ("a b", "x;y", "", "a" * 129, "café"):
            with self.subTest(owner=owner):
                before = self.store_snapshot()

                result = self.acquire(owner)

                self.assertEqual((2, ""), (result.returncode, result.stdout))
                self.assertEqual(before, self.store_snapshot())

    def test_exits_2_and_leaves_the_store_untouched__for_a_malformed_environment_owner(self):
        """ROBOLEASE_OWNER is held to the same form as `--owner` — the environment would be a way around the check (assumed Q13)"""
        before = self.store_snapshot()

        result = self.robolease("acquire", "--spec", str(self.spec_path),
                                env=self.env(ROBOLEASE_OWNER="x;y"))

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_records_the_owner__for_exactly_128_characters_using_every_allowed_mark(self):
        """an owner of exactly 128 characters with `.`, `_`, `:` and `-` is accepted — an off-by-one would refuse a legal owner"""
        owner = "team.ci:job_7-" + "x" * 114
        self.assertEqual(128, len(owner))

        result = self.acquire(owner)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(owner, self.printed_lease(result).get("owner"))

    def test_exits_2_and_leaves_the_store_untouched__for_an_unknown_option(self):
        """an option `acquire` does not define is a usage error — a mistyped flag silently ignored looks like success"""
        before = self.store_snapshot()

        result = self.acquire(OWNER, "--frobnicate")

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())


# MARK: - R3 · where the spec and the state directory are (D3; ST1)

class Locations(LeaseTestCase):
    """Two candidate specs, each declaring a different device; which one is granted shows which
    spec was read."""

    def setUp(self):
        super().setUp()
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.home_spec = self.home / ".config" / "robolease" / "pool.json"
        self.home_state = self.home / ".local" / "state" / "robolease"

    def test_reads_the_flag_spec__when_flag_and_environment_both_name_one(self):
        """`--spec` beats ROBOLEASE_SPEC — a caller pointing at a test pool would lease from the machine's"""
        flag_spec = self.given_spec([row(1, "Example Sim 1")], path=self.scratch / "flag.json")
        env_spec = self.given_spec([row(2, "Example Sim 2")], path=self.scratch / "env.json")

        result = self.robolease("acquire", "--owner", OWNER, "--spec", str(flag_spec),
                                env=self.env(ROBOLEASE_SPEC=str(env_spec)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, device_id(1)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_reads_the_environment_spec__when_no_flag_names_one(self):
        """ROBOLEASE_SPEC beats the default under HOME — an overridden pool would be ignored"""
        self.given_spec([row(1, "Example Sim 1")], path=self.home_spec)
        env_spec = self.given_spec([row(2, "Example Sim 2")], path=self.scratch / "env.json")

        result = self.robolease("acquire", "--owner", OWNER, env=self.env(ROBOLEASE_SPEC=str(env_spec)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_reads_the_spec_under_home__when_neither_flag_nor_environment_names_one(self):
        """the spec defaults to ~/.config/robolease/pool.json — a machine's declared pool would not be found"""
        self.given_spec([row(2, "Example Sim 2")], path=self.home_spec)

        result = self.robolease("acquire", "--owner", OWNER, env=self.env(ROBOLEASE_SPEC=None))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_writes_the_store_in_the_environment_state_directory__when_it_is_set(self):
        """ROBOLEASE_STATE_DIR beats the default — two pools sharing one store would hand out each other's slots"""
        self.given_spec([row(1, "Example Sim 1")])

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.printed_lease(result)], self.stored_leases())
        self.assertFalse(self.home_state.exists())

    def test_writes_the_store_under_home__when_no_state_directory_is_set(self):
        """the state directory defaults to ~/.local/state/robolease/ — callers that set nothing must share one store"""
        self.given_spec([row(1, "Example Sim 1")])

        result = self.acquire(OWNER, env=self.env(ROBOLEASE_STATE_DIR=None))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"schema": 1, "leases": [self.printed_lease(result)], "waiters": []},
                         self.stored(self.home_state / "leases.json"))

    def test_creates_the_directory_its_lock_and_its_store__when_the_state_directory_is_missing(self):
        """a missing state directory is created, nested parents included, with leases.lock — a first run on a fresh machine would fail"""
        self.given_spec([row(1, "Example Sim 1")])
        state_dir = self.scratch / "missing" / "deeper" / "state"

        result = self.acquire(OWNER, env=self.env(ROBOLEASE_STATE_DIR=str(state_dir)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((state_dir / "leases.lock").is_file())
        self.assertEqual({"schema": 1, "leases": [self.printed_lease(result)], "waiters": []},
                         self.stored(state_dir / "leases.json"))


# MARK: - R4 · only an available device matching a row's name, model and runtime is leasable (D4, D16, D22)

class OnlyPoolDevicesAreGranted(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])

    def test_grants_slot_2__when_slot_1s_only_namesake_is_another_model(self):
        """a device named like a row but of another model is not a pool device — handing it out may hand out the human's simulator"""
        self.given_devices(sim("Example Sim 1", 1, model="iPhone 17"), sim("Example Sim 2", 2))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_grants_slot_2__when_two_available_devices_match_slot_1(self):
        """an ambiguous slot is not leasable — one of two same-named devices may be the human's"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 3), sim("Example Sim 2", 2))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))


# MARK: - R5 · with no pool, acquire exits 4, prints nothing, and leaves the store alone (AQ1, RP12)

class NoPool(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))

    def test_exits_4_with_empty_stdout_and_the_store_untouched__when_the_spec_file_does_not_exist(self):
        """no spec file means no pool: exit 4 — a caller must not mistake an undeclared machine for an exhausted one"""
        before = self.store_snapshot()

        result = self.robolease("acquire", "--owner", OWNER, "--spec", str(self.scratch / "absent.json"))

        self.assertEqual((4, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_exits_4_with_empty_stdout_and_the_store_untouched__when_the_listing_command_fails(self):
        """a failed `simctl list` means no pool: exit 4 and no store write — a broken listing must not rewrite anyone's lease"""
        self.fake.set_exit("list", 1)
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_exits_4_with_empty_stdout_and_the_store_untouched__when_no_listed_device_matches_a_row(self):
        """a listing with no device matching any row means no pool: exit 4 — a near-miss device must not make the pool look known"""
        self.given_devices(sim("My iPhone", 7), sim("Example Sim 1", 8, runtime="iOS 26.5"))
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((4, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())


# MARK: - R6 · a grant prints the lease as one line of JSON and stores the same object (AQ2, AQ15, AQ18; D5)

class Grant(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def test_prints_one_line_of_lease_json_and_stores_the_same_object__for_a_free_slot(self):
        """exit 0, the D5 lease on one line, and `{"schema": 1, "leases": [that lease], "waiters": []}` on disk — a caller parses the line and the next command reads the file"""
        app = self.given_folder("app")
        before = now()

        result = self.acquire(OWNER, "--cwd", str(app))

        after = now()
        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertIsNow(printed.get("acquired_at"), before, after)
        self.assertIsNow(printed.get("renewed_at"), before, after)
        self.assertEqual({
            "schema": 1, "slot": 1, "kind": "ios-simulator", "device_id": device_id(1),
            "name": "Example Sim 1", "runtime": "iOS 27.2", "owner": OWNER,
            "evidence": {"type": "ttl", "seconds": 43200}, "cwd": str(app),
            "acquired_at": printed.get("acquired_at"), "renewed_at": printed.get("renewed_at"),
            "state": "held", "releasing_at": None,
        }, printed)
        self.assertEqual({"schema": 1, "leases": [printed], "waiters": []}, self.stored())

    def test_records_the_process_working_folder__when_no_cwd_is_given(self):
        """with no `--cwd` the lease's cwd is the folder the command ran in — the folder shown to other callers would be wrong"""
        here = self.given_folder("here")

        result = self.acquire(OWNER, cwd=here)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(str(here), self.printed_lease(result).get("cwd"))

    def test_records_the_cwd_made_absolute__for_a_relative_cwd(self):
        """`--cwd ../app` is stored absolute, against the working folder — a relative cwd means nothing to the next reader (assumed Q2)"""
        app = self.given_folder("app")
        here = self.given_folder("here")

        result = self.acquire(OWNER, "--cwd", "../app", cwd=here)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(str(app), self.printed_lease(result).get("cwd"))

    def test_exits_0_with_the_lease__while_standard_input_is_an_open_pipe_sending_nothing(self):
        """acquire never reads standard input — a harness that leaves stdin open would hang every call (LS2)"""
        code, out = self.run_with_open_stdin("acquire", "--owner", OWNER, "--spec", str(self.spec_path))

        self.assertEqual(0, code)
        self.assertEqual(device_id(1), json.loads(out).get("device_id"))


# MARK: - R7 · runtime: the spec's default unless asked; a booted slot first, then the lowest (D17, D23; L1.1–L1.3, AQ3, AQ4)

class RuntimePool(LeaseTestCase):
    """Default iOS 26.5. Slot 1 is on iOS 27.1, slots 2 and 3 on iOS 26.5: the lowest slot is
    never the default runtime's."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 27.1"),
                         row(2, "Example Sim 2", runtime="iOS 26.5"),
                         row(3, "Example Sim 3", runtime="iOS 26.5")],
                        default_runtime="iOS 26.5")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 27.1"),
                           sim("Example Sim 2", 2, runtime="iOS 26.5"),
                           sim("Example Sim 3", 3, runtime="iOS 26.5"))


class Runtime(RuntimePool):

    def test_grants_a_default_runtime_slot__for_a_bare_acquire_with_a_lower_slot_on_another_runtime(self):
        """a bare acquire gets the spec's default runtime, not the lowest slot — tests would run on an OS CI does not use"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, "iOS 26.5"), (self.printed_lease(result).get("slot"),
                                           self.printed_lease(result).get("runtime")))

    def test_exits_3_and_leaves_the_other_runtime_free__when_every_default_runtime_slot_is_leased(self):
        """no fallback: with every default-runtime slot leased a bare acquire exits 3 and slot 1 stays free — a silent fallback runs tests on the wrong OS"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, runtime="iOS 26.5"),
                         lease(3, "Example Sim 3", 3, owner=THIRD_OWNER, runtime="iOS 26.5"))
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_grants_the_slot_whose_runtime_contains_it__for_runtime_7_1(self):
        """`--runtime 7.1` matches iOS 27.1 as a substring — callers name a version, not the full runtime name"""
        result = self.acquire(OWNER, "--runtime", "7.1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, device_id(1)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_grants_the_matching_slot__for_a_runtime_in_another_case(self):
        """`--runtime ios 27.1` matches iOS 27.1 ignoring case — a lower-cased runtime would be refused as exhausted"""
        result = self.acquire(OWNER, "--runtime", "ios 27.1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((1, device_id(1)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))


class DefaultRuntimeNotInPool(LeaseTestCase):

    def test_exits_3_naming_the_default_and_the_converge_command__when_no_row_has_the_default(self):
        """a default no pool device carries exits 3 with that runtime and `robolease-admin converge` — the caller learns how to fix the pool, not just that it failed"""
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 27.1")], default_runtime="iOS 25.0")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 27.1"))

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertIn("ios 25.0", result.stderr.lower())
        self.assertIn("robolease-admin converge", result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_exits_3_naming_the_default_and_the_converge_command__when_every_default_row_is_missing(self):
        """a default declared in the spec but on no listed device is still "no pool device carries it" — exit 3 pointing at converge"""
        self.given_spec([row(1, "Example Sim 1", runtime="iOS 27.1"),
                         row(2, "Example Sim 2", runtime="iOS 26.5")],
                        default_runtime="iOS 26.5")
        self.given_devices(sim("Example Sim 1", 1, runtime="iOS 27.1"))

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertIn("ios 26.5", result.stderr.lower())
        self.assertIn("robolease-admin converge", result.stderr)
        self.assertEqual([], self.stored_leases())


class RuntimeNoSlotCanServe(LeaseTestCase):

    def test_exits_3_listing_the_runtimes_missing_slot__when_its_only_row_is_missing(self):
        """the refusal still lists every slot with its state, so the caller sees why the runtime cannot be served"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1))

        result = self.acquire(OWNER, "--runtime", "iOS 26.5")

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        lines = lines_naming(result.stderr, 2)
        self.assertEqual(1, len(lines), result.stderr)
        self.assertIn("missing", lines[0].lower())


class Selection(LeaseTestCase):

    def test_grants_the_booted_slot__when_a_lower_free_slot_is_shut_down(self):
        """a booted device wins over a lower slot — booting a second simulator costs the caller a minute and memory"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1, state="Shutdown"), sim("Example Sim 2", 2, state="Booted"))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_grants_the_lower_slot__of_two_alike_declared_and_listed_higher_first(self):
        """of two free shut-down slots the lower slot wins, whatever the spec's or listing's order — the grant would depend on file order"""
        self.given_spec([row(5, "Example Sim 5"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 5", 5), sim("Example Sim 2", 2))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((2, device_id(2)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))


# MARK: - R8 · a holder's acquire returns its lease, renewed (D6, D7; L1.4, AQ5, AQ6)

class HolderAcquiresAgain(RuntimePool):

    def test_returns_its_lease_with_acquired_at_kept_and_renewal_cwd_and_evidence_new__for_a_bare_acquire(self):
        """a holder's bare acquire keeps slot, device and acquired_at; renewed_at, cwd and evidence come from this call — a live session could not extend its lease"""
        acquired = now() - 3600
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, runtime="iOS 27.1",
                               cwd="/Users/you/old/place", evidence={"type": "ttl", "seconds": 600},
                               acquired_at=acquired, renewed_at=now() - 60))
        new_folder = self.given_folder("new")
        before = now()

        result = self.acquire(OWNER, "--cwd", str(new_folder))

        after = now()
        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertIsNow(printed.get("renewed_at"), before, after)
        self.assertEqual({
            "schema": 1, "slot": 1, "kind": "ios-simulator", "device_id": device_id(1),
            "name": "Example Sim 1", "runtime": "iOS 27.1", "owner": OWNER,
            "evidence": DEFAULT_TIME_LIMIT, "cwd": str(new_folder),
            "acquired_at": acquired, "renewed_at": printed.get("renewed_at"),
            "state": "held", "releasing_at": None,
        }, printed)
        self.assertEqual([printed], self.stored_leases())

    def test_returns_its_lease__for_a_runtime_its_lease_matches(self):
        """a holder of slot 3 (iOS 26.5) asking `--runtime 26` keeps slot 3, not the lower free slot 2 — idempotence would hand a session a second device"""
        acquired = now() - 3600
        self.given_store(lease(3, "Example Sim 3", 3, owner=OWNER, runtime="iOS 26.5",
                               acquired_at=acquired, renewed_at=now() - 60))

        result = self.acquire(OWNER, "--runtime", "26")

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((3, device_id(3), acquired),
                         (printed.get("slot"), printed.get("device_id"), printed.get("acquired_at")))
        self.assertEqual([printed], self.stored_leases())


# MARK: - R9 · exhausted is exit 3: the wanted runtime and one entry per spec row on stderr (AQ10; D10)

class Exhausted(LeaseTestCase):
    """Default iOS 27.2 and nothing free on it. Slot 11 leased from folder `my app;rm`, 12
    missing, 13 ambiguous, 14 free on iOS 26.5, 15 releasing."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(11, "Example Sim 11"), row(12, "Example Sim 12"),
                         row(13, "Example Sim 13"), row(14, "Example Sim 14", runtime="iOS 26.5"),
                         row(15, "Example Sim 15")])
        self.given_devices(sim("Example Sim 11", 1), sim("Example Sim 13", 3), sim("Example Sim 13", 6),
                           sim("Example Sim 14", 4, runtime="iOS 26.5"), sim("Example Sim 15", 5))
        self.given_store(
            lease(11, "Example Sim 11", 1, owner=OTHER_OWNER, cwd="/Users/you/work/my app;rm"),
            lease(15, "Example Sim 15", 5, owner=THIRD_OWNER, state="releasing",
                  releasing_at=now() - 10),
        )

    def test_exits_3_with_empty_stdout_and_the_store_untouched__when_no_slot_on_the_wanted_runtime_is_free(self):
        """exhausted is exit 3 and no write — a refused caller must not disturb the leases it was refused by"""
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_names_the_wanted_runtime_on_stderr__when_exhausted(self):
        """the exhausted message carries the wanted runtime — the caller cannot tell which runtime ran out"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode)
        self.assertIn("ios 27.2", result.stderr.lower())

    def test_gives_each_spec_row_one_line_with_its_state_or_holder__when_exhausted(self):
        """one entry per spec row: free, missing, ambiguous, releasing, or the holder's owner and folder — the caller sees who to ask (assumed Q3)"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode)
        expected = {
            11: (OTHER_OWNER, "my?app?rm"),
            12: ("missing",),
            13: ("ambiguous",),
            14: ("free",),
            15: ("releasing",),
        }
        for slot, facts in expected.items():
            with self.subTest(slot=slot):
                lines = lines_naming(result.stderr, slot)
                self.assertEqual(1, len(lines), result.stderr)
                for fact in facts:
                    self.assertIn(fact, lines[0].lower())

    def test_shows_the_holders_folder_as_its_sanitized_last_component_only__when_exhausted(self):
        """another owner's folder appears as `my?app?rm`, never its path or raw name — a path leaks the holder's layout and raw text can carry control characters (D10)"""
        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode)
        self.assertNotIn("/Users/you/work", result.stderr)
        self.assertNotIn("my app;rm", result.stderr)


# MARK: - R10 · leases are exclusive: one lock, whole-file replaces (ST5–ST8)

class Exclusive(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def test_grants_exactly_one__for_two_acquires_started_together_on_one_free_slot(self):
        """two concurrent acquires for one free slot: one exits 0, the other 3, one lease stored — two sessions on one simulator corrupt each other's runs"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=THIRD_OWNER))
        self.fake.block("list")
        first = self.start_robolease("acquire", "--owner", OWNER, "--spec", str(self.spec_path))
        second = self.start_robolease("acquire", "--owner", OTHER_OWNER, "--spec", str(self.spec_path))
        self.assertTrue(self.fake.wait_until_blocked("list", 30), "no listing call arrived")
        time.sleep(0.5)

        self.fake.release_block("list")
        first.communicate(timeout=TIMEOUT)
        second.communicate(timeout=TIMEOUT)

        self.assertEqual([0, 3], sorted([first.returncode, second.returncode]))
        exits = {OWNER: first.returncode, OTHER_OWNER: second.returncode}
        on_slot_1 = [held for held in self.stored_leases() if held.get("slot") == 1]
        self.assertEqual(1, len(on_slot_1), self.stored_leases())
        self.assertEqual(0, exits[on_slot_1[0].get("owner")])

    def test_waits_then_grants__while_another_process_holds_the_lock(self):
        """an acquire started while leases.lock is flocked elsewhere waits, then finishes — skipping the lock lets two writers lose a lease (assumed Q18)"""
        self.state_dir.mkdir()
        with open(str(self.lock_path), "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            process = self.start_robolease("acquire", "--owner", OWNER, "--spec", str(self.spec_path))
            time.sleep(1.5)
            waited = process.poll() is None
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        out, _err = process.communicate(timeout=TIMEOUT)

        self.assertTrue(waited, "acquire finished while the lock was held")
        self.assertEqual(0, process.returncode)
        self.assertEqual([json.loads(out)], self.stored_leases())

    def test_replaces_the_store_file_as_a_new_file__when_it_writes_a_lease(self):
        """the store is written by replacing the file, never rewriting it in place — a reader mid-write would see half a store (ST7)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER))
        inode_before = os.stat(str(self.store_path)).st_ino

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNotEqual(inode_before, os.stat(str(self.store_path)).st_ino)
        self.assertEqual({1, 2}, {held.get("slot") for held in self.stored_leases()})


# MARK: - R16, R17 · one lease per device: a device matched by two rows, or held under another slot, is not leasable (D22)

class OneLeasePerDevice(LeaseTestCase):

    def test_exits_3_with_empty_stdout_and_no_lease_stored__when_the_only_listed_device_matches_two_rows(self):
        """a device two rows match is leasable through neither: exit 3 — one simulator would go to two owners (assumed R16)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual([], self.stored_leases())

    def test_grants_the_third_row__when_the_lower_two_rows_match_one_listed_device(self):
        """the two rows sharing a device are skipped and a row on its own device is granted — the shared simulator would go to two owners (assumed R16)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 1"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 3", 3))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((3, device_id(3)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))

    def test_exits_3_with_empty_stdout_and_the_store_untouched__when_a_lease_on_another_slot_holds_the_only_rows_device(self):
        """a slot whose device a lease already holds is not free, whatever slot that lease names — after a spec edit a held simulator would go to a second owner (assumed R17)"""
        self.given_spec([row(1, "Example Sim 9"), row(3, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER))
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_grants_the_next_slot__when_a_lease_on_another_slot_holds_the_lower_slots_device(self):
        """the slot on a held device is passed over for the next free one — after a spec edit a held simulator would go to a second owner (assumed R17)"""
        self.given_spec([row(1, "Example Sim 9"), row(3, "Example Sim 1"), row(4, "Example Sim 4")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 4", 4))
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((4, device_id(4)), (self.printed_lease(result).get("slot"),
                                             self.printed_lease(result).get("device_id")))



# MARK: - R18 · `--owner-pid` with a readable start time gives pid evidence; otherwise a time limit, `--ttl` seconds or 43,200 (D18, D20; OW1, OW7, OW10)

OWNER_PID = 4242


class OwnerEvidence(LeaseTestCase):
    """One free slot, now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

    def test_prints_and_stores_pid_evidence_with_the_start_time_ps_prints__for_owner_pid_4242(self):
        """`--owner-pid 4242` with a readable start time records the pid and that time — without the start time a reused pid keeps a dead lease alive (D20; OW1)"""
        self.ps.set_start(OWNER_PID, STARTED)

        result = self.acquire(OWNER, "--owner-pid", str(OWNER_PID), "--cwd", str(self.work))

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual({
            "schema": 1, "slot": 1, "kind": "ios-simulator", "device_id": device_id(1),
            "name": "Example Sim 1", "runtime": "iOS 27.2", "owner": OWNER,
            "evidence": {"type": "pid", "pid": 4242, "started": "Sun Nov 22 10:00:00 2026"},
            "cwd": str(self.work), "acquired_at": CLOCK, "renewed_at": CLOCK,
            "state": "held", "releasing_at": None,
        }, printed)
        self.assertEqual([printed], self.stored_leases())

    def test_records_the_43200_second_time_limit__when_the_owner_pids_start_time_cannot_be_read(self):
        """an unreadable start time gives time-limit evidence, never a pid that cannot be checked — such a lease would never be proven gone (D20)"""
        result = self.acquire(OWNER, "--owner-pid", str(OWNER_PID))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 43200}, self.printed_lease(result).get("evidence"))

    def test_records_the_43200_second_time_limit_and_status_reads_the_store__when_ps_prints_a_start_time_outside_its_form(self):
        """a start time the store would refuse counts as unreadable, so `acquire` never writes a store every later command exits 5 on (D20; D14)"""
        self.ps.set_start(OWNER_PID, STARTED + "; x")

        result = self.acquire(OWNER, "--owner-pid", str(OWNER_PID))
        status = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 43200}, self.printed_lease(result).get("evidence"))
        self.assertEqual(0, status.returncode, status.stderr)

    def test_records_the_ttl_seconds__when_the_owner_pids_start_time_cannot_be_read(self):
        """the fallback time limit is `--ttl`'s when given, 60 here (D18, D20)"""
        result = self.acquire(OWNER, "--owner-pid", str(OWNER_PID), "--ttl", "60")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 60}, self.printed_lease(result).get("evidence"))

    def test_records_the_43200_second_time_limit__for_owner_pid_0(self):
        """`--owner-pid 0` means no pid: time-limit evidence (D20; OW7)"""
        result = self.acquire(OWNER, "--owner-pid", "0")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 43200}, self.printed_lease(result).get("evidence"))

    def test_records_pid_evidence_and_no_time_limit__for_ttl_with_a_readable_owner_pid(self):
        """`--ttl 60` beside a pid with a readable start time is accepted and unused: pid evidence — a live session would lose its device after a minute (D18)"""
        self.ps.set_start(OWNER_PID, STARTED)

        result = self.acquire(OWNER, "--owner-pid", str(OWNER_PID), "--ttl", "60")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "pid", "pid": 4242, "started": "Sun Nov 22 10:00:00 2026"},
                         self.printed_lease(result).get("evidence"))

    def test_records_the_ttl_seconds__for_ttl_60(self):
        """`--ttl 60` sets that lease's limit to 60 seconds — a short job could not ask to be reclaimed sooner (D18)"""
        result = self.acquire(OWNER, "--ttl", "60")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 60}, self.printed_lease(result).get("evidence"))

    def test_records_one_second__for_ttl_1(self):
        """1 is the smallest `--ttl` accepted (D18: "an integer of 1 or more")"""
        result = self.acquire(OWNER, "--ttl", "1")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({"type": "ttl", "seconds": 1}, self.printed_lease(result).get("evidence"))


class OwnerEvidenceUsage(TwoSlotPool):

    def test_exits_2_and_leaves_the_store_untouched__for_a_malformed_owner_pid_or_ttl(self):
        """a negative or non-integer pid, or a `--ttl` below 1 or not an integer, is a usage error that stores nothing — `-1` would signal every process (D18, D20; OW10)"""
        before = self.store_snapshot()
        for args in (("--owner-pid", "-1"), ("--owner-pid", "abc"), ("--ttl", "0"), ("--ttl", "-5"),
                     ("--ttl", "abc"), ("--ttl", "1.5")):
            with self.subTest(args=args):
                result = self.acquire(OWNER, *args)

                self.assertEqual((2, ""), (result.returncode, result.stdout))
                self.assertEqual(before, self.store_snapshot())

    def test_exits_2_and_leaves_the_store_untouched__for_an_owner_pid_past_the_largest_pid(self):
        """2**31 is past the largest pid (pid_t is 32-bit): a usage error, so no lease the next command would refuse as malformed is ever stored (D20 "`--owner-pid <n>`")"""
        before = self.store_snapshot()

        result = self.acquire(OWNER, "--owner-pid", str(2 ** 31))

        self.assertEqual((2, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())


# MARK: - R25 · the holder's own lease is kept through acquire unless its device has vanished (D7, D6; hotspot "the holder's own lease") — cause A

class HolderUnderReaping(LeaseTestCase):
    """Slots 1 to 3 on iOS 27.2, all listed, now = CLOCK; `session-abc` holds slot 2, so a lease
    lost and granted again would land on the lower slot 1."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2), sim("Example Sim 3", 3))

    def test_keeps_slot_device_and_acquired_at_and_takes_the_new_pid__when_its_recorded_pid_is_gone(self):
        """a restarted session (old pid gone) asking with its new pid keeps its device and records the new pid — reaping it first would hand it a different simulator (D7)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OWNER, evidence=pid_evidence(GONE_PID, STARTED),
                               acquired_at=CLOCK - 3600, renewed_at=CLOCK - 3600))
        self.ps.set_start(4242, RESTARTED)

        result = self.acquire(OWNER, "--owner-pid", "4242")

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((2, device_id(2), CLOCK - 3600, CLOCK,
                          {"type": "pid", "pid": 4242, "started": "Mon Nov 23 09:00:00 2026"}),
                         (printed.get("slot"), printed.get("device_id"), printed.get("acquired_at"),
                          printed.get("renewed_at"), printed.get("evidence")))
        self.assertEqual([printed], self.stored_leases())

    def test_keeps_slot_device_and_acquired_at_and_renews__when_its_time_limit_has_passed(self):
        """a holder whose limit passed 1 second ago renews by acquiring, not losing its device — D7 drops the holder's lease only when its device vanished"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OWNER, acquired_at=CLOCK - 43201,
                               renewed_at=CLOCK - 43201))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((2, device_id(2), CLOCK - 43201, CLOCK),
                         (printed.get("slot"), printed.get("device_id"), printed.get("acquired_at"),
                          printed.get("renewed_at")))
        self.assertEqual([printed], self.stored_leases())

    def test_grants_the_lowest_free_slot_anew__when_its_leases_device_has_vanished(self):
        """the holder's lease on a vanished device is dropped and a free slot granted afresh — a lease on a simulator that is gone is useless (D7)"""
        self.given_store(lease(2, "Example Sim 2", 9, owner=OWNER, acquired_at=CLOCK - 3600,
                               renewed_at=CLOCK - 3600))

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((1, device_id(1), CLOCK),
                         (printed.get("slot"), printed.get("device_id"), printed.get("acquired_at")))
        self.assertEqual([printed], self.stored_leases())


# MARK: - R26 · a holder asking another runtime moves only when a slot on it is granted (D8; AQ7, AQ8) — cause B

class RuntimeMove(LeaseTestCase):
    """Slot 1 on iOS 27.2 held by `session-abc` since an hour ago; slot 5 on iOS 26.5. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_spec([row(1, "Example Sim 1"), row(5, "Example Sim 5", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 5", 5, runtime="iOS 26.5"))
        self.mine = lease(1, "Example Sim 1", 1, owner=OWNER, acquired_at=CLOCK - 3600,
                          renewed_at=CLOCK - 3600)

    def test_grants_a_fresh_lease_on_the_asked_runtime_and_removes_the_old__when_a_slot_on_it_is_free(self):
        """a holder on 27.2 asking `--runtime 26.5` gets slot 5 afresh and holds nothing on 27.2 — one owner holding two devices starves the pool (D8; AQ8)"""
        self.given_store(self.mine)

        result = self.acquire(OWNER, "--runtime", "26.5")

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((5, device_id(5), "iOS 26.5", CLOCK),
                         (printed.get("slot"), printed.get("device_id"), printed.get("runtime"),
                          printed.get("acquired_at")))
        self.assertEqual([printed], self.stored_leases())

    def test_records_no_shutdown__when_the_holder_moves_runtime(self):
        """the old 27.2 device is not shut down by the move — only `release` stops a simulator (D8; AQ8)"""
        self.given_store(self.mine)

        result = self.acquire(OWNER, "--runtime", "26.5")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.shutdowns())

    def test_exits_3_and_keeps_the_holders_lease_unchanged__when_no_slot_on_the_asked_runtime_is_free(self):
        """asking for a runtime with nothing free costs the holder nothing: exit 3, its 27.2 lease as it was — dropping it would leave the caller with nothing (D8; AQ7, cause B)"""
        theirs = lease(5, "Example Sim 5", 5, owner=OTHER_OWNER, runtime="iOS 26.5", clock=CLOCK)
        self.given_store(self.mine, theirs)

        result = self.acquire(OWNER, "--runtime", "26.5")

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual([self.mine, theirs], self.stored_leases())


# MARK: - R25 · the caller's own `releasing` lease is not its lease to renew (D13) — cause G

class OwnReleasingLease(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))
        self.releasing = lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK, state="releasing",
                               releasing_at=CLOCK - 10)

    def test_exits_3_and_leaves_the_store_untouched__when_the_only_slot_is_the_callers_own_releasing_lease(self):
        """an owner's acquire during its own release does not take the slot back — it would be granted a simulator about to shut down (D13)"""
        self.given_spec([row(1, "Example Sim 1")])
        self.given_store(self.releasing)
        before = self.store_snapshot()

        result = self.acquire(OWNER)

        self.assertEqual((3, ""), (result.returncode, result.stdout))
        self.assertEqual(before, self.store_snapshot())

    def test_grants_another_slot_and_keeps_the_releasing_lease__when_one_is_free(self):
        """with slot 2 free the owner is granted slot 2 and its releasing lease on slot 1 stays as it was (assumed Q26)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_store(self.releasing)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        printed = self.printed_lease(result)
        self.assertEqual((2, device_id(2)), (printed.get("slot"), printed.get("device_id")))
        self.assertEqual(sorted([self.releasing, printed], key=lambda entry: entry["slot"]),
                         sorted(self.stored_leases(), key=lambda entry: entry.get("slot", 0)))


if __name__ == "__main__":
    unittest.main()
