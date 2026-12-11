"""A lease of a kind this version does not know (robolease-030 U2; D6, D8, D10): a stored lease that
has the version-1 shape and whose `kind` is in the kind form (1 to 32 characters: a lowercase letter,
then lowercase letters, digits and `-`) but is none of the four device kinds is read, and every save
writes it back unchanged, every field and its place in the list. It holds its slot: no request is
granted that slot, `reserve` refuses it, no reap drops it whatever its state, evidence or age,
`--inherit` does not take it over, its owner's `release` leaves it with one line naming
`robolease-admin release --force --slot N`, and that command removes it. No device command is run for
it. A `kind` that is text outside the form is exit 5; so is a malformed lease of a kind it knows, a
`schema` other than 1, and two leases on one slot.

Every command runs as `bin/robolease` or `bin/robolease-admin` under `tests.support.scratch_env`, set
up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`. "No device command" is read from what
the fake `xcrun`, `adb` and `emulator` recorded."""
import re
import shutil
import unittest

from tests.lease_harness import (
    AVD_1, CLOCK, GONE_PID, OTHER_OWNER, OWNER, STARTED, THIRD_OWNER, AndroidTestCase, LeaseTestCase,
    both_streams, contents_of, device_id, device_lease, lease, lines_naming, lines_with, pid_evidence,
    reservation, row, sim, ticket, time_limit,
)

UNKNOWN_KIND = "tvos-simulator"
TV_NAME = "Example TV"
TV_DEVICE = 92  # `device_id(92)`, which no listing lists
TV_RUNTIME = "tvOS 27.2"  # a runtime in the runtime form, which a simulator lease carries
OLD_OWNER = "session-old"
FORCE_LINE_2 = "robolease-admin release --force --slot 2"
# The kind form's edges (D8): 32 characters is in it, 33 is not.
KIND_32 = "tvos-" + "a" * 27
KIND_33 = KIND_32 + "a"
NEGATION = re.compile(r"(?i)\b(no|not|never|nothing|untouched)\b")
DEVICE_WORD = re.compile(r"(?i)\bdevices?\b")


def unknown_lease(slot=2, owner=OTHER_OWNER, **fields):
    """A lease of the kind `tvos-simulator`, which this version does not know, as the brief's Example
    has it: `runtime` null and a field `"tv": true` beside the version-1 fields. Alive under every rule
    a known lease is reaped by (a time limit of 43,200 s renewed a minute before CLOCK); its device
    `<92>`, which no listing lists. `fields` replace or add as given."""
    entry = lease(slot, TV_NAME, TV_DEVICE, owner=owner, runtime=None, clock=CLOCK)
    entry.update(kind=UNKNOWN_KIND, tv=True)
    entry.update(fields)
    return entry


def lines_saying_no_device_was_touched(text):
    """The lines of `text` that speak of a device and hold a negation."""
    return [line for line in text.splitlines() if DEVICE_WORD.search(line) and NEGATION.search(line)]


class TwoSimPool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, `Example Sim 1` and `Example Sim 2`, listed and shut down; now is
    CLOCK; a listing that exits non-zero is retried with no wait."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), row(2, "Example Sim 2")])
        self.given_devices(sim("Example Sim 1", 1), sim("Example Sim 2", 2))

    def assertRefusedAsUnreadable(self, result, before):
        """Exit 5 naming the store, no traceback, nothing on standard output, the store as it was (D14)."""
        self.assertUnreadableStateError(result, self.store_path, before)
        self.assertEqual("", result.stdout)

    def assertNoDeviceCommand(self):
        """The fake `xcrun` recorded no `simctl shutdown`."""
        self.assertEqual([], self.shutdowns())


# MARK: - The brief's Examples

class TheExample(TwoSimPool):
    """The Example: the `tvos-simulator` lease, `runtime` null and `"tv": true`, on slot 2 of a
    two-simulator pool."""

    def setUp(self):
        super().setUp()
        self.tv = unknown_lease()
        self.given_store(self.tv)

    def test_shows_slot_2_leased__in_status_json_for_the_example(self):
        """`status` shows slot 2 leased — a slot shown free would be handed to an agent over a newer version's lease (U2 Example; R7)"""
        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("leased", [entry.get("state") for entry in status["slots"] if entry.get("slot") == 2][0])

    def test_stores_the_same_lease_object__after_status_for_the_example(self):
        """the stored lease is the same object after `status` (U2 Example "the stored lease is the same object after each")"""
        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.tv], self.stored_leases())

    def test_is_granted_slot_1__for_acquire_in_the_example(self):
        """`acquire` is granted slot 1, never slot 2 (U2 Example "`acquire` is granted slot 1"; R6)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))

    def test_stores_the_same_lease_object_first__after_acquire_saves_for_the_example(self):
        """`acquire`'s save writes the lease back unchanged in its place, first — a dropped `tv` field or a lost lease is a newer version's data gone (U2 Example; R5)"""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(self.tv, self.stored_leases()[0])


class TheReleasingExample(TwoSimPool):
    """The Example's second half: the same lease `releasing`, its `releasing_at` 200 seconds old."""

    def setUp(self):
        super().setUp()
        self.tv = unknown_lease(state="releasing", releasing_at=CLOCK - 200)
        self.given_store(self.tv)

    def test_keeps_the_lease_unchanged__after_admin_reap_with_releasing_at_200_seconds_old(self):
        """the abandoned-looking release is not reaped — this version cannot finish a release of a kind it does not know (U2 Example "still there after `robolease-admin reap`"; R6; D6)"""
        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([self.tv], self.stored_leases())

    def test_records_no_shutdown__for_admin_reap_with_releasing_at_200_seconds_old(self):
        """the fake `xcrun` records no `shutdown` — a simulator shut down for a lease that is not a simulator's (U2 Example "the fake `xcrun` recorded no `shutdown`"; D6 "its device never touched")"""
        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNoDeviceCommand()


# MARK: - R5 · every save writes the lease back unchanged, in its place

class FourSimPool(TwoSimPool):
    """Slots 1 to 4 on iOS 27.2, listed and shut down. The store holds, in this order, the unknown-kind
    lease on slot 2 and `session-ghi`'s live lease on slot 1, then what the test adds: a save that
    sorted by slot, or appended the lease back last, moves it from first."""

    def setUp(self):
        super().setUp()
        self.given_spec([row(n, "Example Sim %d" % n) for n in (1, 2, 3, 4)])
        self.given_devices(*(sim("Example Sim %d" % n, n) for n in (1, 2, 3, 4)))
        self.tv = unknown_lease()
        self.alive = lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, clock=CLOCK)

    def given_leases(self, *more, reservations=None):
        self.given_store(self.tv, self.alive, *more, reservations=reservations)

    @staticmethod
    def expired_on_slot_3():
        """`session-abc`'s lease on slot 3 whose 60-second time limit ran out a second ago: the reap
        that drops it makes the command save."""
        return lease(3, "Example Sim 3", 3, owner=OWNER, evidence=time_limit(60), renewed_at=CLOCK - 61, clock=CLOCK)

    def slots_held(self):
        return sorted(entry["slot"] for entry in self.stored_leases())

    def test_writes_it_back_unchanged_and_first__for_acquire(self):
        """`acquire`'s grant of slot 3 is saved with the lease first and whole (R5 "every save writes that lease back unchanged, every field and its place in the list") (assumed Q2)"""
        self.given_leases()

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2, 3], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_release_of_another_lease(self):
        """`release` of `session-abc`'s slot 3 saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(lease(3, "Example Sim 3", 3, owner=OWNER, clock=CLOCK))

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_run(self):
        """`run`'s grant and give-back save with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases()
        probe = self.given_probe()

        result = self.robolease_run("--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("3", probe.device_variables()["ROBOLEASE_SLOTS"])
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_status_that_reaps(self):
        """`status` reaping slot 3 saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(self.expired_on_slot_3())

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_admin_reap(self):
        """`robolease-admin reap` dropping slot 3 saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(self.expired_on_slot_3())

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_admin_release_force_of_slot_3(self):
        """`robolease-admin release --force --slot 3` saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(lease(3, "Example Sim 3", 3, owner=OWNER, clock=CLOCK))

        result = self.force_release(3)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([1, 2], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_admin_reserve_of_slot_3(self):
        """`robolease-admin reserve --slot 3` saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases()

        result = self.reserve(3)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([3], [one["slot"] for one in self.stored_reservations()])
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_admin_unreserve_of_slot_3(self):
        """`robolease-admin unreserve --slot 3` saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(reservations=[reservation(3)])

        result = self.unreserve("--slot", "3")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_reservations())
        self.assertEqual(self.tv, self.stored_leases()[0])

    def test_writes_it_back_unchanged_and_first__for_admin_converge_that_reaps(self):
        """`robolease-admin converge` reaping slot 3 saves with the lease first and whole (R5) (assumed Q2)"""
        self.given_leases(self.expired_on_slot_3())

        self.converge()

        self.assertEqual([1, 2], self.slots_held())
        self.assertEqual(self.tv, self.stored_leases()[0])


# MARK: - R6 · it holds its slot: no grant, no reservation

class HoldsItsSlot(TwoSimPool):

    def test_exits_3_granting_nothing__for_acquire_when_slot_1_is_held_too(self):
        """with slot 1 held and slot 2 the unknown lease's, `acquire` has nothing to grant (R6 "`acquire` … do[es] not grant slot N"; D6 "holds its slot")"""
        tv = unknown_lease()
        self.given_store(lease(1, "Example Sim 1", 1, owner=THIRD_OWNER, clock=CLOCK), tv)

        result = self.acquire(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases_of(OWNER))

    def test_exits_3_and_keeps_the_lease__for_acquire_slot_2(self):
        """`acquire --slot 2` is refused as for any held slot, and the lease stays (R6; D6) (assumed Q3)"""
        tv = unknown_lease()
        self.given_store(tv)

        result = self.acquire(OWNER, "--slot", "2")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_hands_its_command_slot_1__for_run_devices_1(self):
        """`run` is granted slot 1, never slot 2 (R6 "`acquire` and `run` do not grant slot N")"""
        self.given_store(unknown_lease())
        probe = self.given_probe()

        result = self.robolease_run("--devices", "1", "--", *probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("1", probe.device_variables()["ROBOLEASE_SLOTS"])

    def test_exits_3_and_never_starts_its_command__for_run_devices_2(self):
        """two devices cannot be had while slot 2 is held (R6; D6 "holds its slot") (assumed Q3)"""
        self.given_store(unknown_lease())
        command, marker = self.given_never_started_command()

        result = self.robolease_run("--devices", "2", "--", *command)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertFalse(marker.exists())

    def test_exits_3_storing_no_reservation__for_admin_reserve_slot_2(self):
        """`reserve --slot 2` exits 3 as for any leased slot (R6 "`reserve --slot N` exits 3 as for any leased slot")"""
        tv = unknown_lease()
        self.given_store(tv)

        result = self.reserve(2)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertFalse(self.stored_reservations())
        self.assertEqual([tv], self.stored_leases())

    def test_leaves_it_unrenewed_and_grants_slot_1__for_acquire_by_its_owner(self):
        """its owner's `acquire` does not renew it — this version cannot keep a device of that kind alive (D6 "never … renewed"; R6) (assumed Q4)"""
        tv = unknown_lease(owner=OWNER)
        self.given_store(tv)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result).get("slot"))
        self.assertEqual(tv, self.stored_leases()[0])


# MARK: - R6 · --inherit does not take it over

class NotInherited(TwoSimPool):

    def test_leaves_its_owner__for_acquire_inherit_with_its_pid_and_start_time(self):
        """a session that inherits by pid takes known leases only — taking it over would hand the caller a device it cannot use (R6 "`acquire --inherit` does not take it over"; D6 "inherited")"""
        pid = self.given_live_owner(STARTED)
        tv = unknown_lease(owner=OLD_OWNER, evidence=pid_evidence(pid, STARTED))
        self.given_store(tv)

        result = self.acquire(OWNER, "--owner-pid", str(pid), "--inherit")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(tv, self.stored_leases()[0])


# MARK: - R6 · no reap drops it, whatever its state, evidence or age

class NeverReaped(TwoSimPool):
    """The lease carries a text runtime, as a simulator lease does, unless the test says otherwise
    (D6 "This holds for a lease the base read as a simulator's")."""

    def test_keeps_it__for_admin_reap_when_its_pid_is_gone(self):
        """pid evidence for a gone process does not reap it (R6 "no reap drops it whatever its … evidence"; D6)"""
        tv = unknown_lease(runtime=TV_RUNTIME, evidence=pid_evidence(GONE_PID, STARTED))
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it__for_admin_reap_when_its_time_limit_ran_out_a_second_ago(self):
        """60 seconds of time limit, renewed 61 seconds ago, does not reap it (R6 "… or age"; D6)"""
        tv = unknown_lease(runtime=TV_RUNTIME, evidence=time_limit(60), renewed_at=CLOCK - 61)
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it__for_admin_reap_when_it_has_been_releasing_200_seconds(self):
        """a release more than 120 s old is not finished for it (R6 "whatever its `state`"; D6)"""
        tv = unknown_lease(runtime=TV_RUNTIME, state="releasing", releasing_at=CLOCK - 200)
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_records_no_shutdown__for_admin_reap_when_it_has_been_releasing_200_seconds(self):
        """the abandoned release is not finished by shutting down its device id (R6 "no device command is run for it"; D6 "its device never touched")"""
        self.given_store(unknown_lease(runtime=TV_RUNTIME, state="releasing", releasing_at=CLOCK - 200))

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNoDeviceCommand()

    def test_keeps_it__for_admin_reap_when_it_has_been_starting_400_seconds(self):
        """a start more than 300 s old is not abandoned for it (R6 "whatever its `state`")"""
        tv = unknown_lease(state="starting", starting_at=CLOCK - 400)
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it__for_admin_reap_when_neither_its_device_nor_slot_2s_is_listed(self):
        """no listing shows it vanished (R6 "no reap drops it whatever its … evidence")"""
        self.given_devices(sim("Example Sim 1", 1))
        tv = unknown_lease(runtime=TV_RUNTIME)
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it__for_status_when_its_pid_is_gone(self):
        """`status`'s own reap leaves it too (R6 "no reap drops it")"""
        tv = unknown_lease(runtime=TV_RUNTIME, evidence=pid_evidence(GONE_PID, STARTED))
        self.given_store(tv)

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it_and_records_no_shutdown__for_acquire_when_it_has_been_releasing_200_seconds(self):
        """`acquire`, which finishes abandoned releases, finishes none for it (R6; D6 "its device never touched")"""
        tv = unknown_lease(runtime=TV_RUNTIME, state="releasing", releasing_at=CLOCK - 200)
        self.given_store(tv)

        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(tv, self.stored_leases()[0])
        self.assertNoDeviceCommand()


# MARK: - R6a · release by its owner leaves it and says so in one line (D10)

class ReleasedByItsOwner(TwoSimPool):

    def test_exits_0_and_keeps_it_unchanged__for_release_by_its_owner(self):
        """its owner's `release` leaves it and exits 0 (D10 "leaves that lease … and exits 0")"""
        tv = unknown_lease(owner=OWNER)
        self.given_store(tv)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_prints_one_line_naming_the_command_slot_2_the_kind_and_the_force_release__for_release_by_its_owner(self):
        """one line on standard error holds `robolease release`, slot 2, the kind and the command that removes it — an owner told nothing would think it gave the slot back (R6a; D10 "says so in one line on standard error") (assumed Q1)"""
        self.given_store(unknown_lease(owner=OWNER))

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        lines = lines_with(result.stderr, FORCE_LINE_2)
        self.assertEqual(1, len(lines), result.stderr)
        self.assertIn("robolease release", lines[0])
        self.assertIn(UNKNOWN_KIND, lines[0])
        self.assertTrue(lines_naming(lines[0], 2), lines[0])

    def test_records_no_shutdown__for_release_by_its_owner_of_a_lease_with_a_text_runtime(self):
        """its owner's `release` shuts nothing down, though the base read it as a simulator's (D6 "its device never touched"; R6 "no device command")"""
        self.given_store(unknown_lease(owner=OWNER, runtime=TV_RUNTIME))

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNoDeviceCommand()

    def test_keeps_it_unchanged__for_release_slot_2_by_its_owner(self):
        """`release --slot 2` leaves it too (D10; D6 "released by its owner")"""
        tv = unknown_lease(owner=OWNER, runtime=TV_RUNTIME)
        self.given_store(tv)

        result = self.release(OWNER, "--slot", "2")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_keeps_it_unchanged__for_release_no_shutdown_by_its_owner(self):
        """`release --no-shutdown`, which removes a lease at once, leaves it (D10; D6 "never … released by its owner")"""
        tv = unknown_lease(owner=OWNER, runtime=TV_RUNTIME)
        self.given_store(tv)

        result = self.release(OWNER, "--no-shutdown")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())

    def test_gives_back_slot_1_and_keeps_slot_2__for_release_by_an_owner_of_both(self):
        """the owner's simulator lease on slot 1 is released and shut down as ever; the unknown one stays (D10 "leaves that lease")"""
        tv = unknown_lease(owner=OWNER)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), tv)

        result = self.release(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())
        self.assertEqual([device_id(1)], self.shutdowns())


# MARK: - R8 · robolease-admin release --force --slot N removes it and touches no device

class ForceReleased(TwoSimPool):

    def setUp(self):
        super().setUp()
        self.given_store(unknown_lease(runtime=TV_RUNTIME))

    def test_removes_it__for_admin_release_force_slot_2(self):
        """the maintainer's way to free the slot removes the lease (R8; D6 "`release --force --slot N` removes it")"""
        result = self.force_release(2)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())

    def test_records_no_shutdown__for_admin_release_force_slot_2(self):
        """taking it back shuts nothing down (R8 "no device command runs"; D6 "touches no device")"""
        result = self.force_release(2)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertNoDeviceCommand()

    def test_says_no_device_was_touched__for_admin_release_force_slot_2(self):
        """the maintainer is told the device was left as it is, so they know to see to it (R8 "says no device was touched") (assumed Q5)"""
        result = self.force_release(2)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue(lines_saying_no_device_was_touched(both_streams(result)), both_streams(result))


class ForceReleasedFromAnEmulatorRow(AndroidTestCase):
    """The Formats pool: slot 1 `Example Sim 1`, slot 11 `Example_AVD_1` (console 5600, adb server
    5701), its AVD listed. The unknown-kind lease is on slot 11 with an emulator's fields."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        pid = self.given_live_owner(STARTED)
        self.tv = unknown_lease(slot=11, serial="emulator-5600", adb_server_port=5701,
                                emulator={"pid": pid, "started": STARTED})
        self.given_store(self.tv)

    def test_removes_it_running_no_adb_emulator_or_shutdown__for_admin_release_force_slot_11(self):
        """on an emulator row the lease is removed and neither `adb`, `emulator` nor `simctl shutdown` runs — a stop aimed at another kind's device (R8 "no device command runs")"""
        result = self.force_release(11)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], self.stored_leases())
        self.assertEqual(([], [], []), (self.android.adb_calls(), self.android.emulator_starts(), self.shutdowns()))

    def test_exits_2_and_leaves_the_store__for_admin_release_force_slot_11_no_shutdown(self):
        """`--no-shutdown` on an emulator row is exit 2 as at the base (R8 "`--no-shutdown` on an emulator row is exit 2 as at the base (`admin.py:374`)")"""
        before = contents_of(self.store_path)

        result = self.force_release(11, "--no-shutdown")

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual(before, contents_of(self.store_path))


class OnAnEmulatorRow(AndroidTestCase):
    """The Formats pool, the unknown-kind lease on slot 11 recording this test's live process as its
    emulator."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_formats_pool()
        self.pid = self.given_live_owner(STARTED)

    def test_keeps_it_running_no_device_command__for_admin_reap_when_it_has_been_releasing_200_seconds(self):
        """an abandoned-looking release on an emulator row is neither finished nor stopped: no `adb`, no `simctl shutdown` (R6 "no device command is run for it"; D6)"""
        tv = unknown_lease(slot=11, serial="emulator-5600", adb_server_port=5701, state="releasing",
                           releasing_at=CLOCK - 200, emulator={"pid": self.pid, "started": STARTED})
        self.given_store(tv)

        result = self.reap()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([tv], self.stored_leases())
        self.assertEqual(([], []), (self.android.adb_calls(), self.shutdowns()))

    def test_exits_3_starting_no_emulator__for_acquire_slot_11(self):
        """`acquire --slot 11` is not granted the slot and starts nothing (R6 "do not grant slot N"; D6) (assumed Q3)"""
        tv = unknown_lease(slot=11)
        self.given_store(tv)

        result = self.acquire(OWNER, "--slot", "11")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertEqual([], self.android.emulator_starts())
        self.assertEqual([tv], self.stored_leases())


# MARK: - R9 · the kind form (D8): in it, read; text outside it, exit 5

class KindForm(TwoSimPool):
    """Each lease carries a text runtime, which the base read as a simulator's whatever its kind."""

    def lease_kind_of_slot_2(self):
        result, status = self.status_json()
        self.assertEqual(0, result.returncode, result.stderr)
        return [entry.get("lease_kind") for entry in status["slots"] if entry.get("slot") == 2][0]

    def test_reads_it_as_an_unknown_kind__when_its_kind_is_32_characters(self):
        """32 characters is in the kind form: read, and shown as its kind (D8 "1 to 32 characters"; D9)"""
        self.given_store(unknown_lease(kind=KIND_32, runtime=TV_RUNTIME))

        self.assertEqual(KIND_32, self.lease_kind_of_slot_2())

    def test_reads_it_as_an_unknown_kind__when_its_kind_is_one_letter(self):
        """one lowercase letter is in the kind form (D8 "1 to 32 characters: a lowercase letter")"""
        self.given_store(unknown_lease(kind="t", runtime=TV_RUNTIME))

        self.assertEqual("t", self.lease_kind_of_slot_2())

    def assertRefusedForKind(self, kind):
        self.given_store(unknown_lease(kind=kind, runtime=TV_RUNTIME))
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedAsUnreadable(result, before)

    def test_exits_5_and_leaves_the_store__when_its_kind_is_33_characters(self):
        """33 characters is outside the form: exit 5 — the base read it as a simulator's (R9 "exit 5, new per D8")"""
        self.assertRefusedForKind(KIND_33)

    def test_exits_5_and_leaves_the_store__when_its_kind_has_an_uppercase_letter(self):
        """`TVOS-simulator` is outside the form (D8 "lowercase")"""
        self.assertRefusedForKind("TVOS-simulator")

    def test_exits_5_and_leaves_the_store__when_its_kind_starts_with_a_digit(self):
        """`2tvos` is outside the form (D8 "a lowercase letter, then")"""
        self.assertRefusedForKind("2tvos")

    def test_exits_5_and_leaves_the_store__when_its_kind_starts_with_a_hyphen(self):
        """`-tvos` is outside the form (D8 "a lowercase letter, then")"""
        self.assertRefusedForKind("-tvos")

    def test_exits_5_and_leaves_the_store__when_its_kind_is_empty(self):
        """an empty kind is outside the form (D8 "1 to 32 characters")"""
        self.assertRefusedForKind("")

    def test_exits_5_and_leaves_the_store__when_its_kind_holds_an_underscore(self):
        """`tvos_simulator` is outside the form (D8 "lowercase letters, digits and `-`")"""
        self.assertRefusedForKind("tvos_simulator")

    def test_exits_5_and_leaves_the_store__when_its_kind_ends_in_a_newline(self):
        """a kind with a trailing newline is outside the form — it would split `status`'s line (D8; Invariants "No stored text outside a form reaches standard output")"""
        self.assertRefusedForKind(UNKNOWN_KIND + "\n")

    def test_exits_5_and_leaves_the_store__when_its_kind_is_a_number(self):
        """a kind that is not text is malformed, as at the base (R9; `broker.is_lease`)"""
        self.assertRefusedForKind(7)


# MARK: - R9 · a malformed lease of a known kind is still exit 5 (hotspot `store._read`)

class MalformedKnownKind(TwoSimPool):

    def assertRefusedHolding(self, entry):
        self.given_store(entry)
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedAsUnreadable(result, before)

    def test_exits_5__when_an_ios_simulator_lease_has_a_null_runtime(self):
        """a simulator lease with no runtime is broken, not an unknown kind (Invariants hotspot "A malformed lease of a known kind must not pass as an unknown one"; Out of scope "An entry of a known kind that a newer version changed: exit 5")"""
        self.assertRefusedHolding(lease(2, "Example Sim 2", 2, runtime=None, clock=CLOCK))

    def test_exits_5__when_an_ios_simulator_lease_is_starting(self):
        """a simulator lease never starts (hotspot `store._read`; Out of scope)"""
        self.assertRefusedHolding(dict(lease(2, "Example Sim 2", 2, state="starting", clock=CLOCK), starting_at=CLOCK))

    def test_exits_5__when_an_ios_device_lease_has_a_text_runtime(self):
        """a device lease's runtime is null (hotspot `store._read`; Out of scope)"""
        self.assertRefusedHolding(device_lease(runtime="iOS 27.2", clock=CLOCK))

    def test_exits_5__when_an_android_emulator_lease_lacks_the_emulator_fields(self):
        """an emulator lease with none of `serial`, `adb_server_port`, `emulator`, `starting_at` (hotspot `store._read`; Out of scope)"""
        entry = lease(11, AVD_1, 1, runtime=None, clock=CLOCK)
        entry.update(kind="android-emulator", device_id=AVD_1)
        self.assertRefusedHolding(entry)


# MARK: - R9 · an unknown kind is no pass: the version-1 shape, schema 1, one lease per slot

class UnknownKindStillChecked(TwoSimPool):

    def assertRefused(self):
        before = contents_of(self.store_path)

        result = self.status("--json")

        self.assertRefusedAsUnreadable(result, before)

    def test_exits_5__when_the_unknown_kind_lease_has_no_owner(self):
        """the kind does not excuse a missing field (Language "Unknown-kind lease: … passes `broker.is_lease`")"""
        tv = unknown_lease()
        del tv["owner"]
        self.given_store(tv)

        self.assertRefused()

    def test_exits_5__when_the_unknown_kind_lease_has_schema_2(self):
        """a lease whose `schema` is not 1 is exit 5 as at the base (R9)"""
        self.given_store(unknown_lease(schema=2))

        self.assertRefused()

    def test_exits_5__when_the_store_holding_it_has_schema_2(self):
        """a store whose `schema` is not 1 is exit 5 as at the base (R9)"""
        self.given_json(self.store_path, {"schema": 2, "leases": [unknown_lease()]})

        self.assertRefused()

    def test_exits_5__when_a_ticket_beside_it_has_schema_2(self):
        """a ticket whose `schema` is not 1 is exit 5 as at the base (R9)"""
        late = ticket("ticket-1", THIRD_OWNER, queued_at=CLOCK, polled_at=CLOCK)
        late["schema"] = 2
        self.given_store(unknown_lease(), waiters=[late])

        self.assertRefused()

    def test_exits_5__when_a_reservation_beside_it_has_schema_2(self):
        """a reservation whose `schema` is not 1 is exit 5 as at the base (R9)"""
        kept = reservation(1)
        kept["schema"] = 2
        self.given_store(unknown_lease(), reservations=[kept])

        self.assertRefused()

    def test_exits_5__when_a_simulator_lease_shares_slot_2_with_it(self):
        """two leases on one slot, the unknown one counted, are exit 5 (R9 "two leases on one slot with an unknown-kind lease counted")"""
        self.given_store(unknown_lease(), lease(2, "Example Sim 2", 2, owner=THIRD_OWNER, clock=CLOCK))

        self.assertRefused()

    def test_exits_5__when_two_unknown_kind_leases_share_slot_2(self):
        """two unknown-kind leases on one slot are exit 5 (R9)"""
        self.given_store(unknown_lease(), unknown_lease(owner=THIRD_OWNER))

        self.assertRefused()


# MARK: - robolease-035 U1 · D7: release names every unknown-kind lease it leaves, whatever its state

VISION_KIND = "vision-simulator"  # U1's Example
FORCE_COMMAND = "robolease-admin release --force"
FORCE_LINE_1 = "robolease-admin release --force --slot 1"
HELD_WORD = re.compile(r"(?i)\bheld\b")
STILL_STARTING = re.compile(r"(?i)still starting")


def vision_lease(slot=2, owner=OWNER, **fields):
    """U1's Example lease: `session-abc`'s, of the kind `vision-simulator`, on `slot` (device `<92>` on
    slot 2, `<91>` on slot 1); `fields` (its `state` and that state's time) as given."""
    return unknown_lease(slot=slot, owner=owner, kind=VISION_KIND, name="Example Vision %d" % slot,
                         device_id=device_id(90 + slot), **fields)


def releasing(slot=2, owner=OWNER):
    """`vision_lease` in the state `releasing`, marked 30 s before CLOCK."""
    return vision_lease(slot, owner, state="releasing", releasing_at=CLOCK - 30)


def starting(slot=2, owner=OWNER):
    """`vision_lease` in the state `starting`, started 30 s before CLOCK."""
    return vision_lease(slot, owner, state="starting", starting_at=CLOCK - 30)


class LeftWhateverItsState(TwoSimPool):
    """R1, R3: the owner's `release` of an unknown-kind lease that is `releasing` or `starting`."""

    def assertOneForceLineForSlot2(self, result):
        """Exit 0, and one line on standard error holding `robolease release`, slot 2, the kind and
        `robolease-admin release --force --slot 2`, and no other force line. Returns the line."""
        self.assertEqual(0, result.returncode, result.stderr)
        lines = lines_with(result.stderr, FORCE_COMMAND)
        self.assertEqual(1, len(lines), result.stderr)
        self.assertIn(FORCE_LINE_2, lines[0])
        self.assertIn("robolease release", lines[0])
        self.assertIn(VISION_KIND, lines[0])
        self.assertTrue(lines_naming(lines[0], 2), lines[0])
        return lines[0]

    def test_exits_0_and_keeps_it_unchanged__for_release_by_the_owner_of_a_releasing_lease(self):
        """a `releasing` unknown-kind lease is left as it was, as a `held` one is (D7 R1 "exits 0, and leaves the stored lease unchanged") — green on arrival"""
        tv = releasing()
        self.given_store(tv)

        result = self.release(OWNER)

        self.assertEqual((0, [tv]), (result.returncode, self.stored_leases()), result.stderr)

    def test_prints_one_line_naming_the_command_slot_2_the_kind_and_the_force_release__for_a_releasing_lease(self):
        """the owner is told the lease on slot 2 was left and how to remove it — told nothing, they think the slot is free (U1 Example "one line naming slot 2 and `robolease-admin release --force --slot 2`"; D7 R1; D7 "The line still holds the command's name, the slot number, the kind text and `robolease-admin release --force --slot N`")"""
        self.given_store(releasing())

        result = self.release(OWNER)

        self.assertOneForceLineForSlot2(result)

    def test_does_not_say_held__in_the_line_for_a_releasing_lease(self):
        """the line does not call a `releasing` lease held — a line that is false of the lease's state misleads whoever reads it (U1 Example "without the word 'held'"; D7 R3)"""
        self.given_store(releasing())

        result = self.release(OWNER)

        self.assertNotRegex(self.assertOneForceLineForSlot2(result), HELD_WORD)

    def test_exits_0_and_keeps_it_unchanged__for_release_by_the_owner_of_a_starting_lease(self):
        """a `starting` unknown-kind lease is left as it was (D7 R1 "or `starting`") — green on arrival"""
        tv = starting()
        self.given_store(tv)

        result = self.release(OWNER)

        self.assertEqual((0, [tv]), (result.returncode, self.stored_leases()), result.stderr)

    def test_prints_one_line_naming_the_command_slot_2_the_kind_and_the_force_release__for_a_starting_lease(self):
        """the same line for a `starting` lease (D7 R1)"""
        self.given_store(starting())

        result = self.release(OWNER)

        self.assertOneForceLineForSlot2(result)

    def test_does_not_say_held__in_the_line_for_a_starting_lease(self):
        """the line does not call a `starting` lease held (D7 R3)"""
        self.given_store(starting())

        result = self.release(OWNER)

        self.assertNotRegex(self.assertOneForceLineForSlot2(result), HELD_WORD)

    def test_prints_a_line_for_each__for_release_by_the_owner_of_a_releasing_lease_on_1_and_a_starting_one_on_2(self):
        """each lease `release` leaves gets its own line, and both stay as they were (D7 "D10's line is printed for every unknown-kind lease of the owner's that `release` leaves, whatever its state")"""
        leases = [releasing(1), starting(2)]
        self.given_store(*leases)

        result = self.release(OWNER)

        self.assertEqual((0, 1, 1, 2, leases),
                         (result.returncode, len(lines_with(result.stderr, FORCE_LINE_1)),
                          len(lines_with(result.stderr, FORCE_LINE_2)), len(lines_with(result.stderr, FORCE_COMMAND)),
                          self.stored_leases()), result.stderr)


class LeftOnTheSlotAsked(TwoSimPool):
    """R2: `--slot N` limits the line to slot N."""

    def test_prints_only_slot_2s_line__for_release_slot_2_by_the_owner_of_unknown_kind_leases_on_1_and_2(self):
        """`--slot 2` names slot 2's lease and not slot 1's, and both stay (D7 R2 "`--slot N` limits the line to slot N")"""
        leases = [releasing(1), starting(2)]
        self.given_store(*leases)

        result = self.release(OWNER, "--slot", "2")

        self.assertEqual((0, [], 1, leases),
                         (result.returncode, lines_with(result.stderr, FORCE_LINE_1),
                          len(lines_with(result.stderr, FORCE_LINE_2)), self.stored_leases()), result.stderr)

    def test_prints_no_force_line__for_release_slot_1_by_the_owner_of_a_simulator_on_1_and_a_releasing_lease_on_2(self):
        """`--slot 1` gives back slot 1's simulator and says nothing of slot 2 (D7 R2) — green on arrival"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), releasing(2))

        result = self.release(OWNER, "--slot", "1")

        self.assertEqual((0, []), (result.returncode, lines_with(result.stderr, FORCE_COMMAND)), result.stderr)


class OthersAsEver(TwoSimPool):
    """D7: "No other lease is released, renewed or touched differently"."""

    def test_gives_back_slot_1_and_keeps_the_releasing_lease_on_2__for_release_by_an_owner_of_both(self):
        """the owner's simulator on slot 1 is given back and shut down as ever; the `releasing` unknown-kind lease stays (D7 "No other lease is released, renewed or touched differently") — green on arrival"""
        tv = releasing(2)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, clock=CLOCK), tv)

        result = self.release(OWNER)

        self.assertEqual((0, [tv], [device_id(1)]), (result.returncode, self.stored_leases(), self.shutdowns()),
                         result.stderr)

    def test_prints_no_force_line__for_release_by_the_owner_of_a_releasing_simulator_lease(self):
        """a `releasing` lease of a kind this version knows gets no such line: the line is for a kind it does not know (D7 "every unknown-kind lease"; Language "D10's line … for a lease … it leaves because its kind is unknown") — green on arrival"""
        self.given_store(lease(1, "Example Sim 1", 1, owner=OWNER, state="releasing", releasing_at=CLOCK - 30,
                               clock=CLOCK))

        result = self.release(OWNER)

        self.assertEqual((0, []), (result.returncode, lines_with(result.stderr, FORCE_COMMAND)), result.stderr)

    def test_prints_no_force_line__for_release_by_an_owner_when_another_owners_lease_is_releasing(self):
        """another owner's `releasing` unknown-kind lease is not this owner's to be told of (D7 "every unknown-kind lease of the owner's") — green on arrival"""
        tv = releasing(2, owner=OTHER_OWNER)
        self.given_store(tv)

        result = self.release(OWNER)

        self.assertEqual((0, [], [tv]), (result.returncode, lines_with(result.stderr, FORCE_COMMAND),
                                         self.stored_leases()), result.stderr)


class NotStillStarting(TwoSimPool):
    """R5: the owner's `acquire --slot 2` while its unknown-kind lease on slot 2 is `starting`."""

    def acquire_slot_2_with(self, tv):
        """A state directory holding only the store with `tv`, then `session-abc`'s
        `acquire --slot 2`."""
        shutil.rmtree(str(self.state_dir), ignore_errors=True)
        self.given_store(tv)
        return self.acquire(OWNER, "--slot", "2")

    def test_is_refused_as_when_the_lease_is_held__for_acquire_slot_2_by_the_owner_of_a_starting_lease(self):
        """the refusal's exit status and words are those the same request gets for a `held` lease — this version cannot start a device of that kind, so "still starting" promises a start that never comes (D7 R5 "refused with the words and exit status the same request gets when that lease is `held`")"""
        when_held = self.acquire_slot_2_with(vision_lease())
        self.assertEqual(3, when_held.returncode, when_held.stderr)
        self.assertNotIn("Traceback", when_held.stderr)

        result = self.acquire_slot_2_with(starting())

        self.assertEqual((when_held.returncode, when_held.stdout, when_held.stderr),
                         (result.returncode, result.stdout, result.stderr))

    def test_never_says_still_starting__for_acquire_slot_2_by_the_owner_of_a_starting_lease(self):
        """no line says the device is still starting for this owner (D7 R5 "never 'still starting for this owner'")"""
        result = self.acquire_slot_2_with(starting())

        self.assertNotRegex(both_streams(result), STILL_STARTING)

    def test_keeps_the_starting_lease_unchanged__for_acquire_slot_2_by_its_owner(self):
        """the refused request leaves the lease as it was (D7 "No other lease is released, renewed or touched differently") — green on arrival"""
        tv = starting()

        result = self.acquire_slot_2_with(tv)

        self.assertEqual([tv], self.stored_leases(), result.stderr)


if __name__ == "__main__":
    unittest.main()
