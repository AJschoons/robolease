"""The guard on `xcodebuild` (D9, D11; rows 12 to 16): every `-destination` must name a held id,
a `generic/` destination or the Mac; with no destination, `test` and `test-without-building` are
refused, since the tool would pick a device itself, and anything else runs.

Every guard runs as `/usr/bin/python3 <script>` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`, with a recording `robolease` first on PATH that answers `status --json`:
slot 1's device `H` leased to this session, slot 2's `X` to another."""
import unittest

from tests.lease_harness import OTHER_OWNER, OWNER, HookTestCase, device_id, status_slot

H = device_id(1)
X = device_id(2)


class SessionHoldsH(HookTestCase):

    def setUp(self):
        super().setUp()
        self.given_status_answer(status_slot(1, 1, owner=OWNER), status_slot(2, 2, owner=OTHER_OWNER))


# MARK: - D11, D9 · a destination naming the held device (row 12)

class DestinationNamesTheHeldDevice(SessionHoldsH):

    def test_allows_test__with_an_id_destination_of_the_held_device(self):
        """`-destination 'id=H'`, `"platform=iOS Simulator,id=H"` and `id=$ROBOLEASE_DEVICE_ID` run (D11, D9; row 12)"""
        for destination in ("'id=%s'" % H, '"platform=iOS Simulator,id=%s"' % H, "id=$ROBOLEASE_DEVICE_ID"):
            with self.subTest(destination=destination):
                self.assertAllowed(self.guard_command("xcodebuild test -scheme App -destination %s" % destination))


# MARK: - D11 · a destination that names another device or lets the tool choose (rows 13, 16)

class DestinationNamesAnotherDevice(SessionHoldsH):

    def test_denies_a_name_destination_and_another_devices_id(self):
        """`name=iPhone 17 Pro` lets the tool choose, and `id=X` is not held: both refused (D11; row 13)"""
        for destination in ("'platform=iOS Simulator,name=iPhone 17 Pro'", "'id=%s'" % X):
            with self.subTest(destination=destination):
                self.denial_reason(self.guard_command("xcodebuild test -destination %s" % destination))

    def test_denies__when_one_of_two_destinations_is_another_devices(self):
        """`-destination 'id=H' -destination 'id=X'` is refused: each destination is judged (D11; row 16)"""
        self.denial_reason(self.guard_command("xcodebuild test -destination 'id=%s' -destination 'id=%s'" % (H, X)))


# MARK: - D11 · no device touched (row 14)

class NoDeviceTouched(SessionHoldsH):

    def test_allows_build_with_no_destination_a_generic_destination_and_a_mac_destination(self):
        """`build -scheme App`, `build -destination 'generic/platform=iOS Simulator'` and `test -destination 'platform=macOS'` run (D11; row 14)"""
        for command in ("xcodebuild build -scheme App",
                        "xcodebuild build -destination 'generic/platform=iOS Simulator'",
                        "xcodebuild test -destination 'platform=macOS'"):
            with self.subTest(command=command):
                self.assertAllowed(self.guard_command(command))


# MARK: - D11 · tests with no destination (row 15)

class TestsWithNoDestination(SessionHoldsH):

    def test_denies_test_and_test_without_building__with_no_destination(self):
        """`test -scheme App` and `test-without-building -scheme App` are refused — with no destination the tool picks a device itself (D11; row 15)"""
        for command in ("xcodebuild test -scheme App", "xcodebuild test-without-building -scheme App"):
            with self.subTest(command=command):
                self.denial_reason(self.guard_command(command))


if __name__ == "__main__":
    unittest.main()
