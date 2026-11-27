"""`robolease-admin init` (D15): it writes a spec only where no file is, works from a live listing,
makes the spec's directory, and with no rows to adopt writes an empty `devices`, the newest
available `iOS ` runtime as `default_runtime`, and prints one example row.

Adopting devices by `--prefix` is in `test_init_adopt`.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import json
import unittest

from tests.fake_xcrun import runtime
from tests.lease_harness import CLOCK, LeaseTestCase, both_streams, contents_of, json_objects_in, sim

LIST_WAIT = 30


# MARK: - R3 · init never overwrites (D15; C2)

class InitNeverOverwrites(LeaseTestCase):
    """The fake lists `Example Sim 1` on iOS 27.2, so an `init --prefix 'Example Sim'` that wrote
    would write a row for slot 1."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("Example Sim 1", 1))

    def test_exits_5_leaving_the_file_byte_for_byte__when_a_spec_is_at_the_path(self):
        """a spec already there is refused and kept — init writing over it would wipe the maintainer's pool (D15 "a file already at the path is exit 5 and left as it was"; C2 "never overwrites a file")"""
        before = self.given_bytes(self.spec_path, b'{"schema": 1, "default_runtime": "iOS 27.2", "devices": []}\n').read_bytes()

        result = self.init("--prefix", "Example Sim")

        self.assertEqual((5, before), (result.returncode, contents_of(self.spec_path)), result.stderr)

    def test_exits_5_leaving_the_file_byte_for_byte__when_the_file_at_the_path_is_not_json(self):
        """a file that is not a spec is refused and kept too — a half-edited spec is still the maintainer's work (D15; U3 "A file at the spec path, valid or not: exit 5, its bytes unchanged")"""
        before = self.given_bytes(self.spec_path, b"not json\n").read_bytes()

        result = self.init("--prefix", "Example Sim")

        self.assertEqual((5, before), (result.returncode, contents_of(self.spec_path)), result.stderr)

    def test_names_the_path_on_standard_error__when_a_file_is_at_the_path(self):
        """the refusal names the file — a maintainer who set ROBOLEASE_SPEC elsewhere learns which file init found (001's D14 "the file's path in the message", by D3's exit 5) (assumed Q4)"""
        self.given_bytes(self.spec_path, b"not json\n")

        result = self.init()

        self.assertIn(str(self.spec_path), result.stderr)

    def test_exits_5_leaving_a_file_that_appears_while_the_listing_is_fetched(self):
        """a file written by someone else between init's start and its write is not replaced — a check-then-replace would overwrite it (D15 "The file is created exclusively: one that appears before the write is exit 5 and is not replaced")"""
        self.fake.block("list")
        process = self.start_init("--prefix", "Example Sim")
        self.addCleanup(self.fake.release_block, "list")
        self.assertTrue(self.fake.wait_until_blocked("list", LIST_WAIT), "no simctl list call arrived")
        appeared = self.given_bytes(self.spec_path, b'{"written": "by another hand"}\n').read_bytes()

        self.fake.release_block("list")
        status = self.wait_for_exit(process)

        self.assertEqual((5, appeared), (status, contents_of(self.spec_path)))


class NoRowsPool(LeaseTestCase):
    """No file at the scratch spec path. The fake lists the human's `My Phone` on iOS 27.2, and
    iOS 9.3 and iOS 26.2 with no device: no name has the `Example Sim <n>` form."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim("My Phone", 9), runtimes=[runtime("iOS 9.3"), runtime("iOS 26.2")])


# MARK: - R6 · with no rows, default_runtime is the newest available iOS runtime (D15)

class DefaultRuntimeWithNoRows(NoRowsPool):

    def test_writes_an_empty_devices_list_and_exits_0__with_no_prefix(self):
        """no `--prefix` adopts nothing — init must never turn the human's simulators into pool rows unasked (D15; U3 "No `--prefix` … `devices` is `[]`")"""
        result = self.init()

        self.assertEqual((0, []), (result.returncode, self.written_rows()), result.stderr)

    def test_writes_an_empty_devices_list__for_a_prefix_no_device_name_has(self):
        """a prefix no device carries adopts nothing — `My Phone` is the human's (D15; U3 "or no device of that form: `devices` is `[]`")"""
        result = self.init("--prefix", "Example Sim")

        self.assertEqual((0, []), (result.returncode, self.written_rows()), result.stderr)

    def test_names_ios_27_2_the_default_runtime_over_ios_9_3_and_26_2__with_no_rows(self):
        """versions compare as numbers — compared as text `iOS 9.3` would win and the pool would default to a runtime years old (D15 "the available `iOS ` runtime with the highest version, comparing the numbers in its name as a tuple": (27, 2) > (26, 2) > (9, 3))"""
        self.init()

        self.assertEqual("iOS 27.2", self.written("default_runtime"))

    def test_names_ios_27_10_the_default_runtime_over_ios_27_2__with_no_rows(self):
        """the minor number compares as a number too — as text `27.2` sorts after `27.10` (D15, as a tuple: (27, 10) > (27, 2))"""
        self.given_devices(sim("My Phone", 9), runtimes=[runtime("iOS 27.10")])

        self.init()

        self.assertEqual("iOS 27.10", self.written("default_runtime"))

    def test_passes_over_a_watchos_runtime_and_an_unavailable_ios_runtime__for_the_default_runtime(self):
        """only an available `iOS ` runtime counts — defaulting to watchOS 30.0 or an uninstallable iOS 28.0 would leave every acquire with no device (D15 "the available `iOS ` runtime"; D8 "available when the listing's `isAvailable` for it is true")"""
        self.given_devices(sim("My Phone", 9),
                           runtimes=[runtime("watchOS 30.0"), runtime("iOS 28.0", available=False)])

        self.init()

        self.assertEqual("iOS 27.2", self.written("default_runtime"))

    def test_exits_4_writing_no_file__when_no_ios_runtime_is_available(self):
        """with no rows and no available `iOS ` runtime there is no `default_runtime` to write, and no half-made spec is left (D15 "exit 4 when there is none")"""
        self.given_devices(runtimes=[runtime("watchOS 30.0"), runtime("iOS 27.2", available=False)])

        result = self.init()

        self.assertEqual((4, None), (result.returncode, contents_of(self.spec_path)), result.stderr)


# MARK: - R7 · with no rows, one example row on standard output (D15)

class ExampleRow(NoRowsPool):

    def test_prints_one_json_object_on_standard_output_that_a_spec_accepts_as_a_row__with_no_rows(self):
        """the example row is valid as written — a maintainer who pastes it in would otherwise get exit 5 from every verb (D15 "it also prints one example row, a JSON object `spec.py` accepts as a `devices` entry")"""
        result = self.init()
        objects = json_objects_in(result.stdout)
        self.assertEqual(1, len(objects), result.stdout)
        example_spec = self.given_json(self.scratch / "example.json",
                                       {"schema": 1, "default_runtime": "iOS 27.2", "devices": objects})
        self.given_devices(runtimes=[runtime("iOS 27.2")])

        status = self.robolease("status", "--json", "--spec", str(example_spec))

        self.assertNotEqual(5, status.returncode, status.stderr)
        self.assertEqual(1, len(json.loads(status.stdout)["slots"]), status.stdout)

    def test_prints_no_runtime_name_outside_the_runtime_form__in_the_example_row(self):
        """a runtime name outside the runtime form is not printed — listing text reaches the agent reading init's output (D17 "a runtime's name only in `broker.RUNTIME_FORM` … A value outside its form is left out, and a command line that would need it is not printed") (gate F1)"""
        self.given_devices(sim("My Phone", 9), runtimes=[runtime("iOS 28;x")])

        result = self.init()

        self.assertEqual((0, False), (result.returncode, "28;x" in both_streams(result)), result.stdout)

    def test_writes_the_spec_and_one_line_on_standard_error_and_no_example_row__when_the_newest_runtime_name_is_outside_the_runtime_form(self):
        """a left-out example row is said on standard error, without the name — silence would read as init forgetting the row (D17)"""
        self.given_devices(sim("My Phone", 9), runtimes=[runtime("iOS 28;x")])

        result = self.init()

        lines = result.stderr.splitlines()
        self.assertEqual((0, True), (result.returncode, self.spec_path.is_file()), result.stderr)
        self.assertEqual((1, True), (len(lines), bool(lines and lines[0].strip())), result.stderr)
        self.assertEqual((False, []), ("28;x" in both_streams(result), json_objects_in(result.stdout)))

    def test_prints_one_example_row_and_nothing_on_standard_error__when_the_newest_runtime_name_is_in_the_runtime_form(self):
        """an example row that is printed needs no line beside it — a warning on every good init would teach the maintainer to ignore it (D17)"""
        result = self.init()

        self.assertEqual((0, "", 1), (result.returncode, result.stderr, len(json_objects_in(result.stdout))))


# MARK: - R8 · the file init writes loads (D15)

class WrittenSpecLoads(NoRowsPool):

    def test_writes_a_spec_converge_check_finds_nothing_wrong_with__with_no_rows(self):
        """the empty spec loads and is converged — init's own output must not be drift, nor make every Mac's runtimes retired (D15 "The file it writes loads without error"; D12 "A spec with no rows retires nothing"; U3 "`converge --check` on it is silent, exit 0")"""
        self.init()

        result = self.converge("--check")

        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))


# MARK: - R9 · init works from a live listing (D15, D5)

class InitNeedsALiveListing(NoRowsPool):

    def test_exits_4_writing_no_file__when_simctl_list_exits_non_zero(self):
        """no listing, no spec — a spec written without one would name a `default_runtime` this Mac may not have (D15 "one that cannot be fetched is exit 4 and no file")"""
        self.fake.set_exit("list", 1)

        result = self.init()

        self.assertEqual((4, None), (result.returncode, contents_of(self.spec_path)), result.stderr)

    def test_exits_4_writing_no_file__when_simctl_list_fails_beside_a_fresh_cache(self):
        """a cached listing does not stand in — it may predate the devices init would adopt (D15 "from a live listing as D5 says"; D5 "never reads or reuses the listing cache")"""
        self.given_cache([sim("Example Sim 1", 1)], CLOCK - 10)
        self.fake.set_exit("list", 1)

        result = self.init("--prefix", "Example Sim")

        self.assertEqual((4, None), (result.returncode, contents_of(self.spec_path)), result.stderr)


# MARK: - R10 · init makes the spec's directory (D15; 001's D3)

class SpecDirectory(NoRowsPool):

    def test_makes_the_directory_and_the_spec__for_a_spec_path_in_a_missing_directory(self):
        """a fresh Mac has no config directory — init failing there would fail on exactly the machine it is for (D15 "It creates the spec's directory when that is missing")"""
        path = self.scratch / "config" / "robolease" / "pool.json"

        result = self.admin("init", "--spec", str(path))

        self.assertEqual((0, []), (result.returncode, self.written_rows(path)), result.stderr)

    def test_writes_the_spec_where_every_verb_looks__with_neither_spec_flag_nor_variable(self):
        """with no `--spec` and no `ROBOLEASE_SPEC` init writes `~/.config/robolease/pool.json` — a spec anywhere else is one no verb reads (001's D3 "spec `--spec`, else `ROBOLEASE_SPEC`, else `~/.config/robolease/pool.json`"; D2 `init [--spec PATH]`)"""
        result = self.admin("init")

        self.assertEqual((0, []), (result.returncode,
                                   self.written_rows(self.home / ".config" / "robolease" / "pool.json")),
                         result.stderr)


if __name__ == "__main__":
    unittest.main()
