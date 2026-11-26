"""`robolease status`, JSON and text, against a declared pool and a fake `xcrun`; the
evidence a leased entry shows and the leases reaped in the call.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`."""
import fcntl
import json
import time
import unittest

from tests.lease_harness import (
    CLOCK, GONE_PID, OTHER_OWNER, STARTED, TIMEOUT, LeaseTestCase, device_id, lease, lines_naming, now,
    pid_evidence, row, sim, slot_entry, time_limit,
)

STATUS_KEYS = {"schema", "source", "slots", "reaped", "waiting"}


def missing_slot(slot, name, runtime="iOS 27.2", model="iPhone 17 Pro"):
    """A slot no device matched: no device, no holder."""
    return {"slot": slot, "kind": "ios-simulator", "name": name, "model": model, "runtime": runtime,
            "state": "missing", "device_id": None, "booted": None, "owner": None, "folder": None,
            "evidence": None}


def parsed(result):
    """The JSON object a command printed, or None when it printed nothing."""
    return json.loads(result.stdout) if result.stdout.strip() else None


class TwoRowPool(LeaseTestCase):

    def setUp(self):
        super().setUp()
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))


# MARK: - S1 · status --json is one object: schema, source, one entry per spec row in slot order (SU7, LS16; D15)

class StatusJsonShape(TwoRowPool):

    def test_prints_exactly_schema_source_slots_reaped_and_waiting_and_exits_0__when_the_pool_is_known(self):
        """`status --json` is `{"schema": 1, "source": "simctl", "slots": [...], "reaped": [], "waiting": []}` and exit 0 — a key added or renamed breaks every reader"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(STATUS_KEYS, set(status))
        self.assertEqual((1, "simctl", []), (status["schema"], status["source"], status["reaped"]))

    def test_lists_one_entry_per_spec_row_in_slot_order__for_rows_declared_out_of_order(self):
        """slots come in slot order, one per spec row, whatever the file's order — readers index by position"""
        self.given_spec([row(3, "Example Sim 3"), row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 2", 2), sim("Example Sim 3", 3), sim("Example Sim 1", 1))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2, 3], [entry.get("slot") for entry in status["slots"]])

    def test_exits_0__while_standard_input_is_an_open_pipe_sending_nothing(self):
        """status never reads standard input — a harness that leaves stdin open would hang (LS2)"""
        code, out = self.run_with_open_stdin("status", "--json", "--spec", str(self.spec_path))

        self.assertEqual(0, code)
        self.assertIn(device_id(1), out)


# MARK: - S2 · each entry's state, device and holder (D4, D10, D16, D22; LS12, LS14, LS15)

class StatusJsonEntries(TwoRowPool):

    def test_shows_a_free_slot_with_its_device_and_booted__for_a_booted_unleased_device(self):
        """a free entry carries the device id and booted, holder fields null — a caller picks a warm simulator from this"""
        self.given_devices(sim("Example Sim 1", 1, state="Booted"), sim("Example Sim 2", 2))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
            "runtime": "iOS 27.2", "state": "free", "device_id": device_id(1), "booted": True,
            "owner": None, "folder": None, "evidence": None,
        }, status["slots"][0])

    def test_shows_a_leased_slot_with_owner_folder_and_evidence__for_a_held_lease(self):
        """a leased entry carries the owner, the folder's last component and the evidence — a caller sees who holds it and on what terms"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, cwd="/Users/you/work/app"))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({
            "slot": 2, "kind": "ios-simulator", "name": "Example Sim 2", "model": "iPhone 17 Pro",
            "runtime": "iOS 27.2", "state": "leased", "device_id": device_id(2), "booted": False,
            "owner": OTHER_OWNER, "folder": "app", "evidence": {"type": "ttl", "seconds": 43200},
        }, status["slots"][1])

    def test_shows_missing_with_no_device__when_slot_1s_only_namesake_misses_the_row(self):
        """name, model and runtime must each equal the row exactly, and the device be available — a near-miss device must never be shown as a pool slot"""
        near_misses = (
            ("another model", sim("Example Sim 1", 1, model="iPhone 17")),
            ("another runtime", sim("Example Sim 1", 1, runtime="iOS 26.5")),
            ("the runtime in another case", sim("Example Sim 1", 1, runtime="ios 27.2")),
            ("a longer name", sim("Example Sim 10", 1)),
            ("unavailable", sim("Example Sim 1", 1, available=False)),
        )
        for label, near_miss in near_misses:
            with self.subTest(label):
                self.given_devices(near_miss, sim("Example Sim 2", 2))

                result, status = self.status_json()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(missing_slot(1, "Example Sim 1"), status["slots"][0])

    def test_shows_ambiguous_with_no_device__when_two_available_devices_match_one_row(self):
        """two matching devices make the slot `ambiguous` with no device id — showing either one may point at the human's simulator"""
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 1", 3), sim("Example Sim 2", 2))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
            "runtime": "iOS 27.2", "state": "ambiguous", "device_id": None, "booted": None,
            "owner": None, "folder": None, "evidence": None,
        }, status["slots"][0])

    def test_shows_the_device_free_and_not_booted__for_a_device_shutting_down_or_booting(self):
        """a matching device in any state is in the pool, and only `Booted` is booted — a mid-transition device would drop out of the pool (LS15, LS20)"""
        for state in ("Shutting Down", "Booting"):
            with self.subTest(state):
                self.given_devices(sim("Example Sim 1", 1, state=state), sim("Example Sim 2", 2))

                result, status = self.status_json()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(("free", device_id(1), False),
                                 tuple(status["slots"][0].get(key) for key in ("state", "device_id", "booted")))

    def test_leaves_out_a_listed_device_that_matches_no_row__for_a_personal_simulator(self):
        """a device matching no row appears nowhere — status would advertise the human's own simulator"""
        self.given_devices(sim("Example Sim 1", 1), sim("My iPhone", 7), sim("Example Sim 2", 2))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], [entry.get("slot") for entry in status["slots"]])
        self.assertNotIn(device_id(7), result.stdout)


# MARK: - S3 · another owner's folder is its last component, outside [A-Za-z0-9._-] replaced by `?` (D10)

class FolderIsSanitized(TwoRowPool):

    def test_shows_the_last_component_with_unsafe_characters_replaced__for_each_kind_of_cwd(self):
        """the folder is the cwd's last component, each character outside [A-Za-z0-9._-] shown as `?`, an empty one as `?` — a raw path leaks layout and raw text can carry control characters"""
        examples = (
            ("/Users/you/work/app.v2_x-y", "app.v2_x-y"),
            ("/Users/you/work/my app;rm", "my?app?rm"),
            ("/Users/you/work/café", "caf?"),
            ("/", "?"),
        )
        for cwd, folder in examples:
            with self.subTest(cwd=cwd):
                self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, cwd=cwd))

                result, status = self.status_json()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(folder, status["slots"][1].get("folder"))


# MARK: - S4 · with no pool, status --json still prints its object and exits 4 (SU5, SU6; D15)

class StatusWithNoPool(TwoRowPool):

    def test_prints_every_slot_missing_with_source_none_and_exits_4__when_the_listing_command_fails(self):
        """an unknown pool is exit 4 with the object printed, every slot missing, source none — exit 0 would read as a healthy empty pool"""
        self.fake.set_exit("list", 1)

        result, status = self.status_json()

        self.assertEqual(4, result.returncode)
        self.assertEqual({"schema": 1, "source": "none", "reaped": [], "waiting": [],
                          "slots": [missing_slot(1, "Example Sim 1"), missing_slot(2, "Example Sim 2")]},
                         status)

    def test_prints_every_slot_missing_with_source_none_and_exits_4__when_no_listed_device_matches_a_row(self):
        """a listing with no device matching any row is an unknown pool: exit 4, every slot missing, source none"""
        self.given_devices(sim("My iPhone", 7), sim("Example Sim 1", 8, runtime="iOS 26.5"))

        result, status = self.status_json()

        self.assertEqual(4, result.returncode)
        self.assertEqual({"schema": 1, "source": "none", "reaped": [], "waiting": [],
                          "slots": [missing_slot(1, "Example Sim 1"), missing_slot(2, "Example Sim 2")]},
                         status)

    def test_prints_no_slots_with_source_none_and_exits_4__when_the_spec_file_does_not_exist(self):
        """no spec file is an unknown pool with no rows: exit 4 and the object with no slots — a missing spec must not look like an error in the store"""
        result = self.robolease("status", "--json", "--spec", str(self.scratch / "absent.json"))

        self.assertEqual(4, result.returncode)
        self.assertEqual({"schema": 1, "source": "none", "slots": [], "reaped": [], "waiting": []}, parsed(result))

    def test_exits_4__for_text_status_when_the_listing_command_fails(self):
        """text `status` with no pool is exit 4, as JSON is — scripts check the code, whichever form they asked for"""
        self.fake.set_exit("list", 1)

        result = self.status()

        self.assertEqual(4, result.returncode)


# MARK: - S5 · status creates a missing state directory and waits for the lock (ST1, ST6)

class StatusAndState(TwoRowPool):

    def test_creates_the_directory_and_its_lock_and_shows_every_slot_free__when_the_state_directory_is_missing(self):
        """a missing state directory is created with leases.lock and read as holding no leases — a first `status` would fail"""
        state_dir = self.scratch / "missing" / "deeper" / "state"

        result = self.status("--json", env=self.env(ROBOLEASE_STATE_DIR=str(state_dir)))

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((state_dir / "leases.lock").is_file())
        self.assertEqual(["free", "free"], [entry.get("state") for entry in parsed(result)["slots"]])

    def test_waits_then_answers__while_another_process_holds_the_lock(self):
        """status started while leases.lock is flocked elsewhere waits, then exits 0 — reading mid-update would show a half-made grant (assumed Q18)"""
        self.state_dir.mkdir()
        with open(str(self.lock_path), "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            process = self.start_robolease("status", "--json", "--spec", str(self.spec_path))
            time.sleep(1.5)
            waited = process.poll() is None
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        process.communicate(timeout=TIMEOUT)

        self.assertTrue(waited, "status finished while the lock was held")
        self.assertEqual(0, process.returncode)


# MARK: - S6 · text status: one line per slot carrying the JSON's facts, and a count of free slots (SU1)

class StatusText(LeaseTestCase):
    """Slot 21 free and booted, 22 leased from folder `app`, 23 missing, 24 ambiguous, 25 free:
    two free of five."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(21, "Example Sim 21"), row(22, "Example Sim 22"), row(23, "Example Sim 23"),
                         row(24, "Example Sim 24"), row(25, "Example Sim 25", runtime="iOS 26.5")])
        self.given_devices(sim("Example Sim 21", 1, state="Booted"), sim("Example Sim 22", 2),
                           sim("Example Sim 24", 4), sim("Example Sim 24", 6),
                           sim("Example Sim 25", 5, runtime="iOS 26.5"))
        self.given_store(lease(22, "Example Sim 22", 2, owner=OTHER_OWNER, cwd="/Users/you/work/app"))

    def test_prints_one_line_per_slot_with_its_facts_and_exits_0__when_the_pool_is_known(self):
        """each slot gets one line with its name, model, runtime and state, device id where matched, holder and folder where leased (assumed Q4)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        expected = {
            21: ("example sim 21", "iphone 17 pro", "ios 27.2", "free", "booted", device_id(1)),
            22: ("example sim 22", "ios 27.2", device_id(2), OTHER_OWNER, "app"),
            23: ("example sim 23", "ios 27.2", "missing"),
            24: ("example sim 24", "ios 27.2", "ambiguous"),
            25: ("example sim 25", "ios 26.5", "free", device_id(5)),
        }
        for slot, facts in expected.items():
            with self.subTest(slot=slot):
                lines = lines_naming(result.stdout, slot)
                self.assertEqual(1, len(lines), result.stdout)
                for fact in facts:
                    self.assertIn(fact, lines[0].lower())

    def test_prints_the_count_of_free_slots__when_the_pool_is_known(self):
        """a line apart from the slot lines counts the free slots, 2 here — the quickest answer to "can I get one?" (assumed Q4)"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        slot_lines = {line for slot in (21, 22, 23, 24, 25) for line in lines_naming(result.stdout, slot)}
        other_lines = [line for line in result.stdout.splitlines() if line not in slot_lines]
        counts = [line for line in other_lines if "free" in line.lower() and lines_naming(line, 2)]
        self.assertEqual(1, len(counts), result.stdout)


# MARK: - R16, R17 · one lease per device: a device matched by two rows, or held under another slot (D22)

class OneLeasePerDeviceInStatus(LeaseTestCase):

    def test_shows_both_rows_ambiguous_with_no_device__when_one_listed_device_matches_two_rows(self):
        """a device two rows match makes both `ambiguous` with no device id — status would advertise one simulator as two free slots (assumed R16)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([
            {"slot": 1, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
             "runtime": "iOS 27.2", "state": "ambiguous", "device_id": None, "booted": None,
             "owner": None, "folder": None, "evidence": None},
            {"slot": 2, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
             "runtime": "iOS 27.2", "state": "ambiguous", "device_id": None, "booted": None,
             "owner": None, "folder": None, "evidence": None},
        ], status["slots"])

    def test_shows_both_rows_missing__when_two_identical_rows_match_no_listed_device(self):
        """identical rows with no listed device stay `missing`, not `ambiguous` — status would report a duplicate where the device is simply absent (R16 boundary)"""
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 1"), row(3, "Example Sim 3")])
        self.given_devices(sim("Example Sim 3", 3))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([missing_slot(1, "Example Sim 1"), missing_slot(2, "Example Sim 1")],
                         status["slots"][:2])

    def test_shows_the_slot_in_the_leases_state_with_its_owner_folder_and_evidence__when_a_lease_on_another_slot_holds_its_device(self):
        """a slot whose device a lease holds shows that lease's state and holder, whatever slot the lease names — status would show a held simulator free (assumed R17)"""
        self.given_spec([row(1, "Example Sim 9"), row(3, "Example Sim 1")])
        self.given_devices(sim("Example Sim 1", 1))
        cases = (
            ("held", lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, cwd="/Users/you/work/app"), "leased"),
            ("releasing", lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, cwd="/Users/you/work/app",
                                state="releasing", releasing_at=now() - 10), "releasing"),
        )
        for label, stored, shown in cases:
            with self.subTest(label):
                self.given_store(stored)

                result, status = self.status_json()

                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual({
                    "slot": 3, "kind": "ios-simulator", "name": "Example Sim 1", "model": "iPhone 17 Pro",
                    "runtime": "iOS 27.2", "state": shown, "device_id": device_id(1), "booted": False,
                    "owner": OTHER_OWNER, "folder": "app", "evidence": {"type": "ttl", "seconds": 43200},
                }, status["slots"][1])



def slot_lines(text, slot, name):
    """The lines naming `slot` that carry its row's `name`: the free-count line can name the
    same number."""
    return [line for line in lines_naming(text, slot) if name.lower() in line.lower()]


# MARK: - R29 · a leased entry shows its evidence: the pid, or that it is on a time limit (SU1, SU2, SU8)

class StatusShowsEvidence(TwoRowPool):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)

    def test_shows_pid_evidence_in_the_entry__for_a_lease_whose_owner_pid_is_live(self):
        """`status --json` carries the lease's pid evidence as stored — a reader could not tell a pid-held lease from a timed one (Formats; SU1)"""
        pid = self.given_live_owner(started=STARTED)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=pid_evidence(pid, STARTED)))

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(("leased", {"type": "pid", "pid": pid, "started": STARTED}),
                         (slot_entry(status, 1).get("state"), slot_entry(status, 1).get("evidence")))

    def test_shows_the_pid_on_the_slots_line__for_a_lease_whose_owner_pid_is_live(self):
        """text `status` names the holder's pid on its slot's line — the pid is what a person checks with `ps` (SU1)"""
        pid = self.given_live_owner(started=STARTED)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=pid_evidence(pid, STARTED)))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        lines = slot_lines(result.stdout, 1, "Example Sim 1")
        self.assertEqual(1, len(lines), result.stdout)
        self.assertIn(str(pid), lines[0])

    def test_shows_that_the_lease_is_on_a_time_limit__on_the_slots_line(self):
        """text `status` marks a 600-second lease as on a time limit — a reader would take it for a lease nothing reclaims (SU2, SU8; assumed Q29)"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=time_limit(600)))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        lines = slot_lines(result.stdout, 1, "Example Sim 1")
        self.assertEqual(1, len(lines), result.stdout)
        shown = lines[0].lower()
        self.assertTrue("ttl" in shown or "limit" in shown or "600" in shown, lines[0])


# MARK: - R29 · text status reports each lease reaped in the call with its reason; with no pool the drop is still saved (SU4, SU9)

class StatusReportsReaped(TwoRowPool):

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)

    def reaped_lines(self, text):
        return [line for line in text.splitlines()
                if "reaped" in line.lower() and lines_naming(line, 2)]

    def test_prints_a_reaped_line_with_the_reason__when_an_owner_is_gone(self):
        """a lease dropped for a gone owner gets a `reaped` line naming slot 2 and that the owner is gone — its holder would not learn why the device was lost (SU4; assumed Q30)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=pid_evidence(GONE_PID)))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        lines = self.reaped_lines(result.stdout)
        self.assertEqual(1, len(lines), result.stdout)
        self.assertIn("gone", lines[0].lower())

    def test_prints_a_reaped_line_with_the_reason__when_a_time_limit_has_passed(self):
        """a lease dropped past its limit gets a `reaped` line naming slot 2 and that it expired (SU4; assumed Q30)"""
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK,
                               acquired_at=CLOCK - 43201, renewed_at=CLOCK - 43201))

        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        lines = self.reaped_lines(result.stdout)
        self.assertEqual(1, len(lines), result.stdout)
        self.assertIn("expire", lines[0].lower())

    def test_saves_the_drop_and_exits_4__for_text_status_with_a_gone_owner_and_no_pool(self):
        """with the pool unknown text `status` still drops a provably gone owner's lease and saves it, then exits 4 (SU9; RP11)"""
        self.fake.set_exit("list", 1)
        self.given_store(lease(2, "Example Sim 2", 2, owner=OTHER_OWNER, clock=CLOCK,
                               evidence=pid_evidence(GONE_PID)))

        result = self.status()

        self.assertEqual(4, result.returncode)
        self.assertEqual([], self.stored_leases())


if __name__ == "__main__":
    unittest.main()
