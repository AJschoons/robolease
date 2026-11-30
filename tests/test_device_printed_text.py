"""What `devicectl` wrote is never printed (robolease-013 D18; U1 check 11): a device listing whose
device name, model and host names carry `$(reboot)` and a newline, and a failing listing whose error
text does, leave no trace of either in any command's output. Everything printed is built from the
spec, the store and D5's and D6's fixed texts.

The fake also prints its own table naming each device to standard output, as `devicectl` does. A
newline cannot be looked for in output made of lines, so each hostile string carries a marker
after its newline, `INJECTED`, and the tests look for that marker and for `$(reboot)`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import unittest

from tests.fake_xcrun import DEVICE_LIST, physical_device
from tests.lease_harness import (
    CLOCK, OTHER_OWNER, OWNER, PHONE_UDID, SECOND_PHONE_UDID, LeaseTestCase, both_streams, device_lease,
    device_row, row, sim,
)

COMMAND_TEXT = "$(reboot)"
AFTER_NEWLINE = "INJECTED"


def hostile_phone(udid):
    """A connected, paired phone with Developer Mode on whose own name, model and host names each
    carry `$(reboot)`, a newline and the marker."""
    return physical_device(
        udid,
        name="Phone %s\n%s-NAME" % (COMMAND_TEXT, AFTER_NEWLINE),
        marketing_name="iPhone %s\n%s-MODEL" % (COMMAND_TEXT, AFTER_NEWLINE),
        host_names=("Phone-%s\n%s-HOST.coredevice.local" % (COMMAND_TEXT, AFTER_NEWLINE),
                    "Phone-%s\n%s-HOST.local" % (COMMAND_TEXT, AFTER_NEWLINE)),
    )


class HostileListingPool(LeaseTestCase):
    """Slot 1 the simulator `Example Sim 1`, listed; slot 20 `Example Phone`, its device listed
    usable under hostile names. Now = CLOCK."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_spec([row(1, "Example Sim 1"), device_row()])
        self.given_devices(sim("Example Sim 1", 1))
        self.given_device_listing(hostile_phone(PHONE_UDID))

    def assertCarriesNothingDevicectlWrote(self, result):
        """Neither stream holds `$(reboot)` or the text after a hostile newline."""
        printed = both_streams(result)
        self.assertNotIn(COMMAND_TEXT, printed)
        self.assertNotIn(AFTER_NEWLINE, printed)


# MARK: - R23 · nothing devicectl wrote is printed: not the device's name, model or host names, nor its error text (D18; check 11)

class NothingDevicectlWroteIsPrinted(HostileListingPool):

    def test_prints_no_hostile_text__for_status_json(self):
        """`status --json` is built from the row and the store — the guard and agents read it, so a device name there is a command put before them (D18; check 11) Guards D18: it reddens when devicectl's own output reaches what the command prints, as when its output is no longer captured."""
        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_text_status(self):
        """text `status` prints the row's label, never the device's own name (D18 "the row's `name` as the base prints one"; check 11) Guards D18: it reddens when devicectl's own output reaches what the command prints, as when its output is no longer captured."""
        result = self.status()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_a_granted_acquire(self):
        """the printed lease carries the udid and the row's label only (D9, D18; check 11) Guards D18: it reddens when devicectl's own output reaches what the command prints, as when its output is no longer captured."""
        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_an_acquire_refused_because_another_owner_holds_the_phone(self):
        """a refusal's slot lines carry no device text (D18; check 11)"""
        self.given_store(device_lease(owner=OTHER_OWNER, clock=CLOCK))

        result = self.acquire(OWNER, "--kind", "ios-device")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_slot_20_not_connected_beside_an_undeclared_hostile_phone(self):
        """a listed phone the spec does not declare is not echoed in slot 20's `not connected` refusal (D18; check 11) Guards D18: it reddens when devicectl's own output reaches what the command prints, as when its output is no longer captured."""
        self.given_device_listing(hostile_phone(SECOND_PHONE_UDID))

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(3, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_an_acquire_when_the_failing_listing_writes_hostile_error_text(self):
        """the device service's own error text is not passed on in the exit-4 message (D18 "Nothing `devicectl` wrote is echoed: … error text")"""
        self.fake.set_exit(DEVICE_LIST, 1)
        self.fake.set_stderr(DEVICE_LIST, "error: %s\n%s-ERROR\n" % (COMMAND_TEXT, AFTER_NEWLINE))

        result = self.acquire(OWNER, "--slot", "20")

        self.assertEqual(4, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)

    def test_prints_no_hostile_text__for_status_when_the_failing_listing_writes_hostile_error_text(self):
        """`status` with the service unreachable prints its fixed reason, not the service's text (D5, D18) Guards D18: it reddens when devicectl's own output reaches what the command prints, as when its output is no longer captured."""
        self.fake.set_exit(DEVICE_LIST, 1)
        self.fake.set_stderr(DEVICE_LIST, "error: %s\n%s-ERROR\n" % (COMMAND_TEXT, AFTER_NEWLINE))

        result = self.status("--json")

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertCarriesNothingDevicectlWrote(result)


if __name__ == "__main__":
    unittest.main()
