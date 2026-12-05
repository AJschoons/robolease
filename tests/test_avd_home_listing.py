"""Membership read from the AVD home (011's A3, D9). A name is listed when `<name>.ini` is a regular
file in the AVD home and the name is in the name form, `[A-Za-z0-9._-]{1,64}`; a folder or a link
to nothing named `<name>.ini` is not a regular file. The home is read by each command, and no
`emulator -list-avds` runs. An AVD home that does not exist lists no AVD; one that exists and cannot
be read is an unknown listing, as a failed `-list-avds` was at the base (U10's D6): Android slots
`missing`, no Android lease reaped, an Android request exit 4, simulators as with no Android row.

These replace the tests of the listing process (`test_android_membership.py`'s two listings for two
`status` calls, the lock left free during a listing, and the `FailedAvdListing` suites).

The `ListAvds` suite calls `android_emulator.list_avds` in this process with `ANDROID_AVD_HOME`,
`ANDROID_HOME` and `HOME` pointed at a scratch folder; every other command runs as `bin/robolease`
or `bin/robolease-admin` under `tests.support.scratch_env`, with the fake SDK and a scratch AVD
home, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from robolease.drivers import android_emulator
from tests.lease_harness import (
    ANDROID_SLOT, AVD_1, CLOCK, OTHER_OWNER, OWNER, SIM_NAME, SIM_SLOT, AndroidTestCase, android_lease,
    android_row, device_id, emulator_record, row, sim, slot_entry,
)

NAME_OF_64 = ("Example_AVD." * 6)[:64]


class AvdHomePool(AndroidTestCase):
    """Slot 1 `Example Sim 1` listed as `<1>`; slot 11 `Example_AVD_1`, no `system_image`; the AVD
    home made and empty."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(SIM_SLOT, SIM_NAME), android_row(ANDROID_SLOT, AVD_1, 5600, 5701)])
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_avd_home()

    def slot_11(self):
        _, status = self.status_json()
        return slot_entry(status, ANDROID_SLOT)


# MARK: - R14 · a name is listed when its .ini is a regular file in the AVD home (D9, A3)

class ListedFromTheAvdHome(AvdHomePool):

    def test_shows_slot_11_free_on_example_avd_1__when_its_ini_is_a_regular_file_in_the_avd_home(self):
        """`Example_AVD_1.ini` in the AVD home makes slot 11's device `Example_AVD_1` (D9 "a name is listed when `<name>.ini` is a regular file there"; R14.1)"""
        self.given_avd_on_disk(AVD_1)

        entry = self.slot_11()

        self.assertEqual(("free", AVD_1), (entry["state"], entry["device_id"]))

    def test_shows_slot_11_missing__when_its_ini_is_a_folder(self):
        """a folder named `Example_AVD_1.ini` is not a regular file, so no AVD (D9 "is a regular file"; R14.2; Q7)"""
        self.given_lone_avd_folder(AVD_1)
        self.avd_ini(AVD_1).mkdir()

        self.assertEqual("missing", self.slot_11()["state"])

    def test_shows_slot_11_missing__when_its_ini_is_a_link_to_nothing(self):
        """a link named `Example_AVD_1.ini` that points at nothing is not a regular file (D9 "is a regular file"; R14.3; Q7)"""
        self.given_lone_avd_folder(AVD_1)
        os.symlink(str(self.avd_home / "gone.ini"), str(self.avd_ini(AVD_1)))

        self.assertEqual("missing", self.slot_11()["state"])

    def test_shows_slot_11_missing__when_only_its_avd_folder_exists(self):
        """the `.avd` folder without its `.ini` is not listed — D5 writes the `.ini` last so a half-made AVD is never listed (A3 "a name is listed when `<name>.ini` is a regular file"; D5; R14.4) Declared guard: a `.avd` folder alone listed, so a half-made AVD is leased."""
        self.given_lone_avd_folder(AVD_1)

        self.assertEqual("missing", self.slot_11()["state"])

    def test_shows_slot_11_free__for_a_second_status_after_its_avd_is_written(self):
        """each command reads the AVD home afresh — an AVD converge just made must be leasable at once (D9 "One source for converge and the lease"; R14.5)"""
        self.status("--json")
        self.given_avd_on_disk(AVD_1)

        self.assertEqual("free", self.slot_11()["state"])

    def test_runs_no_emulator_list_avds__for_status_converge_and_converge_apply(self):
        """no command runs `emulator -list-avds` — the guard's `status` would pay for it on every device command, and a sandboxed shell cannot run it (A3 "No subprocess"; R14.6)"""
        self.given_avd_on_disk(AVD_1)

        self.status("--json")
        self.converge()
        self.converge("--apply")

        self.assertEqual([], self.android.avd_listings())


class AvdHomeAbsent(AvdHomePool):

    def test_shows_slot_11_missing_and_exits_0_with_nothing_on_stderr__for_status_json(self):
        """an AVD home not there yet lists no AVD and is no error — a Mac with no emulator made yet is ordinary (D9 "An AVD home that does not exist lists no AVD"; R14.7) Declared guard: an absent AVD home raised or printed as an error."""
        result, status = self.status_json(env=self.env(ANDROID_AVD_HOME=str(self.scratch / "no-avd-home")))

        self.assertEqual((0, "missing", ""), (result.returncode, slot_entry(status, ANDROID_SLOT)["state"],
                                              result.stderr))


# MARK: - R14 · an AVD home that cannot be read is an unknown listing, for Android slots alone (D9; U10's D6)

class AvdHomeUnreadable(AvdHomePool):
    """`Example_AVD_1` in the AVD home, which may not be opened (mode 000); `session-def` holds
    slot 11 on a running emulator, time limit renewed a minute ago."""

    def setUp(self):
        super().setUp()
        self.given_avd_on_disk(AVD_1)
        pid = self.given_running_emulator()
        self.theirs = android_lease(owner=OTHER_OWNER, emulator=emulator_record(pid), clock=CLOCK)
        self.given_store(self.theirs)
        self.given_unopenable(self.avd_home)

    def test_keeps_the_android_lease__after_status(self):
        """an AVD home that cannot be read reaps no Android lease as vanished — an unknown listing is no proof the AVD is gone (D9 "an unknown listing, as a failed `-list-avds` is at the base"; U10's D6 "no Android lease is reaped as `vanished`"; R14.8) Declared guard: an unreadable AVD home reaping Android leases as vanished."""
        self.status("--json")

        self.assertEqual([self.theirs], self.stored_leases())

    def test_shows_slot_11_missing__in_status_json(self):
        """every Android slot is `missing` while the AVD home cannot be read (D9; U10's D6 "every Android slot is `missing`"; R14.9) Declared guard: an unreadable AVD home showing Android slots free."""
        self.assertEqual("missing", self.slot_11()["state"])

    def test_shows_slot_1_free_on_its_device_as_with_no_android_row__in_status_json(self):
        """the simulator slot reads exactly as with no Android row (D9; U10's D6 "unknown, per kind"; R14.10) Declared guard: an unreadable AVD home changing a simulator slot's entry."""
        _, status = self.status_json()

        self.assertEqual({
            "slot": 1, "kind": "ios-simulator", "name": SIM_NAME, "model": "iPhone 17 Pro", "runtime": "iOS 27.2",
            "state": "free", "device_id": device_id(1), "booted": False, "owner": None, "folder": None,
            "evidence": None, "note": None, "reserved_at": None, "serial": None, "adb_server_port": None,
        }, slot_entry(status, 1))

    def test_exits_4_with_no_emulator_start__for_kind_android_emulator(self):
        """an Android request while the AVD home cannot be read can never be met now (D9; U10's D6 "an Android request is exit 4"; R14.11) Declared guard: an Android request starting an emulator while the AVD home cannot be read."""
        self.given_store()

        result = self.acquire_android(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertEqual(([], []), (self.android.emulator_starts(), self.android.adb_calls()))

    def test_grants_the_simulator__for_a_bare_acquire(self):
        """an unreadable AVD home leaves simulator requests as they were (D9; U10's D6 "unknown, per kind"; D2; R14.12) Declared guard: an unreadable AVD home failing simulator requests too."""
        result = self.acquire(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(1, self.printed_lease(result)["slot"])


# MARK: - R14 · `list_avds` keeps its name and shape, and lists names in the name form only (D9)

class ListAvds(unittest.TestCase):
    """`android_emulator.list_avds` in this process, `ANDROID_AVD_HOME` naming `<scratch>/avd`,
    `ANDROID_HOME` an empty scratch SDK and `HOME` a scratch home, so nothing real is read or run."""

    def setUp(self):
        self.scratch = Path(os.path.realpath(tempfile.mkdtemp(prefix="avd-listing-")))
        self.addCleanup(shutil.rmtree, str(self.scratch), True)
        self.home = self.scratch / "avd"
        (self.scratch / "empty-sdk").mkdir()
        (self.scratch / "home").mkdir()
        patched = mock.patch.dict(os.environ, {"ANDROID_AVD_HOME": str(self.home),
                                               "ANDROID_HOME": str(self.scratch / "empty-sdk"),
                                               "HOME": str(self.scratch / "home")})
        patched.start()
        self.addCleanup(patched.stop)
        for name in ("ANDROID_USER_HOME", "ANDROID_SDK_ROOT"):
            os.environ.pop(name, None)

    def given_file(self, name, text="avd.ini.encoding=UTF-8\n"):
        self.home.mkdir(exist_ok=True)
        (self.home / name).write_text(text, encoding="utf-8")

    def given_avd(self, name):
        """`<name>.ini` naming `<name>.avd/`, and that folder holding a `config.ini`."""
        folder = self.home / ("%s.avd" % name)
        folder.mkdir(parents=True)
        (folder / "config.ini").write_text("hw.sdCard=no\n", encoding="utf-8")
        self.given_file("%s.ini" % name, "path=%s\n" % folder)

    def listed(self):
        avds = android_emulator.list_avds()
        return None if avds is None else sorted(avds)

    def test_lists_example_avd_1_in_the_base_shape__for_its_regular_ini(self):
        """the listing keeps the base's `Avd` shape: id and name the AVD's name, available, not booted, kind `android-emulator` (D9 "`android_emulator.list_avds` keeps its name and return shape"; shape at 7e9b87b; R14.13)"""
        self.given_avd(AVD_1)

        self.assertEqual([android_emulator.Avd(AVD_1, AVD_1, None, None, False, True, None, "android-emulator")],
                         self.listed())

    def test_lists_no_name__for_an_ini_whose_stem_is_outside_the_name_form(self):
        """`Bad Name.ini`, a 65-character stem and a bare `.ini` are not names — a name outside the form could never be a row's, nor reach a printed line (D9 "and the name is in the name form"; R14.14)"""
        self.given_file("Bad Name.ini")
        self.given_file(NAME_OF_64 + "x.ini")
        self.given_file(".ini")

        self.assertEqual([], self.listed())

    def test_lists_a_name_of_64_characters__for_its_regular_ini(self):
        """a 64-character name is in the form and listed (D9; the name form's edge; R14.15, held-out)"""
        self.given_avd(NAME_OF_64)

        self.assertEqual([NAME_OF_64], [avd.device_id for avd in self.listed()])

    def test_lists_nothing__for_files_and_folders_that_are_not_an_ini(self):
        """only `<name>.ini` lists a name: not `notes.txt`, not a lone `.avd` folder, not `Example_AVD_1.ini.bak` (A3 "`<name>.ini` is a regular file there"; R14.16)"""
        self.given_file("notes.txt")
        self.given_file("Example_AVD_1.ini.bak")
        (self.home / "Example_AVD_1.avd").mkdir()

        self.assertEqual([], self.listed())

    def test_lists_nothing__when_the_avd_home_does_not_exist(self):
        """a home not there is an empty listing, not an unknown one (D9 "An AVD home that does not exist lists no AVD"; R14.17)"""
        self.assertEqual([], self.listed())

    def test_returns_none__when_the_avd_home_cannot_be_read(self):
        """a home that cannot be read is the base's unknown listing, None (D9 "one that exists and cannot be read is an unknown listing, as a failed `-list-avds` is at the base"; R14.18; assumed Q8)"""
        self.given_avd(AVD_1)
        os.chmod(str(self.home), 0)
        self.addCleanup(os.chmod, str(self.home), 0o700)

        self.assertIsNone(self.listed())


if __name__ == "__main__":
    unittest.main()
