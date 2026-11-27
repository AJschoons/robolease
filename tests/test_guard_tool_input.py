"""The guard on a simulator tool that is not the shell (D15; rows 35 to 37): its input is judged
by its keys. A `udid` the session holds runs; any other `udid`, or a `device` key, is refused; an
input with neither runs, and nothing is read.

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


class SimulatorToolInput(SessionHoldsH):

    def test_allows_a_udid_the_session_holds(self):
        """`{"udid": H}` runs (D15; row 35)"""
        self.assertAllowed(self.guard(self.tool_payload({"udid": H, "action": "screenshot"})))

    def test_denies_another_udid_and_a_device_name(self):
        """`{"udid": X}` and `{"device": "iPhone 17 Pro"}` are refused (D15; row 36)"""
        for tool_input in ({"udid": X, "action": "screenshot"}, {"device": "iPhone 17 Pro", "action": "screenshot"}):
            with self.subTest(tool_input=tool_input):
                self.denial_reason(self.guard(self.tool_payload(tool_input)))

    def test_allows_an_input_with_neither_key__reading_nothing(self):
        """an input with neither `udid` nor `device` runs, and `robolease` is never called (D15; row 37)"""
        result = self.guard(self.tool_payload({"action": "list"}))

        self.assertAllowed(result)
        self.assertEqual([], self.robolease_calls())


if __name__ == "__main__":
    unittest.main()
