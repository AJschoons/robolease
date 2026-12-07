"""What the adb server wrote is never printed (robolease-014 D15; U1 check 13): a listing whose phone
line carries `model:$(reboot)` and a second device whose serial is `x;reboot`, and a `FAIL` reply
whose message carries `$(reboot)`, leave no trace of either in any command's output. Everything
printed is built from the spec, the store and D5's and D6's fixed texts.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/android_device_pool.py`, against the fake default adb server and the fake SDK. Now is the
clock seam, `CLOCK`."""
import unittest

from tests.android_device_pool import PHONE_KIND, PHONE_SERIAL, AndroidDeviceTestCase, phone_lease
from tests.fake_adb_server import device_line, usb_line
from tests.lease_harness import CLOCK, OTHER_OWNER, OWNER, both_streams

COMMAND_TEXT = "$(reboot)"
HOSTILE_SERIAL = "x;reboot"


def hostile_phone_line(state="device"):
    """Slot 30's phone in `state`, its `model` field `$(reboot)` (check 13)."""
    return usb_line(PHONE_SERIAL, state, model=COMMAND_TEXT)


def hostile_stranger_line():
    """A second device whose serial is `x;reboot`, its model `$(reboot)` too (check 13)."""
    return device_line(HOSTILE_SERIAL, "device", usb="1-2", product="x", model=COMMAND_TEXT, device="x",
                       transport_id="2")


class HostileListingPool(AndroidDeviceTestCase):
    """Slot 1 `Example Sim 1`, listed; slot 30 `Example Phone`, listed `device` under a hostile model,
    beside the hostile stranger. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_phone_pool()
        self.given_listed(hostile_phone_line(), hostile_stranger_line())

    def assertCarriesNothingTheServerWrote(self, result):
        """Neither stream holds `$(reboot)` or `x;reboot`."""
        printed = both_streams(result)
        self.assertNotIn(COMMAND_TEXT, printed)
        self.assertNotIn(HOSTILE_SERIAL, printed)


# MARK: - R17 · nothing the adb server wrote is printed (D15; check 13)

class NothingTheServerWroteIsPrinted(HostileListingPool):

    def test_prints_no_hostile_text__for_status_json(self):
        """`status --json` is built from the row and the store — the guard and agents read it, so a model or stranger's serial there is a command put before them (D15 "Nothing the adb server wrote is echoed: no model … and no serial that is not a row's"; check 13)"""
        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_text_status(self):
        """text `status` prints the row's label and serial, never the server's fields (D15; check 13 "no command's output contains either")"""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_a_granted_acquire(self):
        """the printed lease carries the row's serial and label only (D8, D15; check 13)"""
        result = self.acquire_phone(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_an_acquire_refused_because_another_owner_holds_the_phone(self):
        """a refusal's slot lines carry no server text (D15; check 13)"""
        self.given_store(phone_lease(owner=OTHER_OWNER, clock=CLOCK))

        result = self.acquire_phone(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_slot_30_not_authorized_under_a_hostile_model(self):
        """a refusal for an unusable phone prints D6's fixed reason, not the line it read (D15 "a reason only from D5's and D6's fixed texts"; check 13)"""
        self.given_listed(hostile_phone_line("unauthorized"), hostile_stranger_line())

        result = self.acquire(OWNER, "--slot", "30")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_slot_30_not_connected_beside_the_hostile_stranger(self):
        """a listed device the spec does not declare is not echoed in slot 30's `not connected` refusal (D15 "no serial that is not a row's"; check 13)"""
        self.given_listed(hostile_stranger_line())

        result = self.acquire_phone(OWNER)

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_a_run_of_kind_android_device(self):
        """`run` prints nothing of the server's either; its command's own output is the probe's (D15; check 13)"""
        result = self.robolease_run("--kind", PHONE_KIND, "--", *self.probe.command())

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_an_acquire_when_the_server_answers_fail_with_hostile_text(self):
        """the server's own `FAIL` message is not passed on in the exit-4 message (D15 "Nothing the adb server wrote is echoed")"""
        self.adb_server.answer_fail("error: %s" % COMMAND_TEXT)

        result = self.acquire_phone(OWNER)

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)

    def test_prints_no_hostile_text__for_status_when_the_server_answers_fail_with_hostile_text(self):
        """`status` with a `FAIL` reply prints its fixed reason, not the server's text (D5, D15)"""
        self.adb_server.answer_fail("error: %s" % COMMAND_TEXT)

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingTheServerWrote(result)


if __name__ == "__main__":
    unittest.main()
