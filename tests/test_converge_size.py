"""Oversized pool devices (D11; M2.1, M2.2, D3.1–D3.3): with `bloat_gb` in the spec, a device that
is its slot's one match and whose folder holds strictly more than `bloat_gb` × 10⁹ bytes is listed
by the dry run with its row's name, `xcrun simctl erase <its id>` and its holder, is drift under
`--check`, and is never erased; a size that cannot be read is unknown and not drift; and without
the key, or for a device that is not its slot's one match, nothing is sized.

A device's folder is the parent of its listed `dataPath`, `<scratch>/Devices/<id>`; its size is the
sum of the sizes of the regular files under it, links not followed. Folders here hold a few
thousand bytes, so `bloat_gb` is a small fraction: 0.000001 GB is 1,000 bytes.

Every command runs as `bin/robolease-admin` under `tests.support.scratch_env`, set up by
`tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import errno
import os
import tempfile
import unittest
from unittest import mock

from robolease import converge
from tests.lease_harness import (
    ABSENT, CLOCK, OTHER_OWNER, UNKNOWN_SIZE_LINE, LeaseTestCase, device_id, lease, lines_with, row, sim,
)

CONVERGE_COMMAND = "robolease-admin converge"
ERASE = "xcrun simctl erase"

# 0.000001 × 10⁹ = 1,000 bytes: slot 1's 5,000-byte folder is over it, slot 2's 100-byte one is not.
THOUSAND_BYTES_GB = 0.000001
# 0.001 × 10⁹ = 1,000,000 bytes: both folders are under it.
MILLION_BYTES_GB = 0.001
# 2⁻⁹ = 0.001953125, exactly a binary fraction: × 10⁹ = 1,953,125 bytes with no rounding.
EDGE_GB = 0.001953125
EDGE_BYTES = 1953125
SLOT_1_BYTES = 5000
SLOT_2_BYTES = 100
# Past the 10 GB `init` writes (D15), as a sparse file: its size is 10,000,000,001 bytes, its disk use nil.
OVER_TEN_GB_BYTES = 10 * 10 ** 9 + 1


class SizePool(LeaseTestCase):
    """Slots 1 and 2 on iOS 27.2, matched by `<1>` and `<2>`. `given_pool` lists both with a
    `dataPath` and writes the spec, so each test says which `bloat_gb` and which sizes it is about."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.rows = [row(1, "Example Sim 1"), row(2, "Example Sim 2")]

    def given_pool(self, bloat_gb=ABSENT, slot_1_bytes=SLOT_1_BYTES, beside_data=False, sparse=False,
                   also=()):
        """Slot 1's folder holds one file of `slot_1_bytes` (inside `data`, or beside it), slot 2's
        holds 100 bytes; `also` are more listed devices. The spec carries `bloat_gb` when given."""
        self.slot_1_data = self.given_device_folder(1, slot_1_bytes, beside_data=beside_data, sparse=sparse)
        self.slot_2_data = self.given_device_folder(2, SLOT_2_BYTES)
        self.given_devices(sim("Example Sim 1", 1, data_path=self.slot_1_data),
                           sim("Example Sim 2", 2, data_path=self.slot_2_data), *also)
        self.given_spec(self.rows, bloat_gb=bloat_gb)

    def check(self):
        return self.converge("--check")

    def assertSilent(self, result):
        """Exit 0 and nothing on either stream (D10)."""
        self.assertEqual((0, "", ""), (result.returncode, result.stdout, result.stderr))

    def erase_lines(self, result):
        """Every line of standard output holding `xcrun simctl erase`."""
        return lines_with(result.stdout, ERASE)


# MARK: - R7 · a pool device over `bloat_gb` is listed with its erase line and holder, is drift, and is never erased (D11; M2.1, M2.2, D3.1, D3.2)

class Oversized(SizePool):

    def test_lists_slot_1_with_xcrun_simctl_erase_and_its_id__for_a_dry_run_when_its_folder_is_over_bloat_gb(self):
        """the dry run puts row 1's name and the erase command for `<1>` on one line, and none for slot 2 under the limit — the person runs that line, so it must name the right device (D11 "is listed with `xcrun simctl erase <device id>`"; M2.1; assumed Q1)"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB)

        result = self.converge()

        self.assertTrue(lines_with(result.stdout, "Example Sim 1", "%s %s" % (ERASE, device_id(1))), result.stdout)
        self.assertEqual([], lines_with(result.stdout, "%s %s" % (ERASE, device_id(2))), result.stdout)

    def test_carries_the_holder_on_slot_1s_erase_line__for_a_dry_run_when_a_lease_holds_slot_1(self):
        """a leased oversized device's line names who holds it — erasing it now would wipe a session's simulator (D11 "and with its holder when leased"; U2 "the dry run's line carries the owner")"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB)
        self.given_store(lease(1, "Example Sim 1", 1, owner=OTHER_OWNER, clock=CLOCK))

        result = self.converge()

        self.assertTrue(lines_with(result.stdout, "%s %s" % (ERASE, device_id(1)), OTHER_OWNER), result.stdout)

    def test_never_calls_erase__for_apply_when_slot_1s_folder_is_over_bloat_gb(self):
        """apply flags the device and erases nothing — erasing wipes a simulator someone may be relying on (D11 "Nothing is ever erased"; M2.2)"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB)

        self.converge("--apply")

        self.assertEqual([], self.erases())

    def test_exits_1_naming_example_sim_1_and_robolease_admin_converge_with_no_erase__for_check_when_slot_1s_folder_is_over_bloat_gb(self):
        """an oversized pool device is drift, named — the daily check is how a person learns a simulator has bloated (D10 "a pool device over `bloat_gb`"; D3.1 "stdout names Agent Sim 1")"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB)

        result = self.check()

        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn("Example Sim 1", result.stdout)
        self.assertIn(CONVERGE_COMMAND, result.stdout)
        self.assertEqual([], self.erases())

    def test_prints_nothing_and_exits_0__for_check_when_every_folder_is_under_bloat_gb(self):
        """folders under the limit are not drift — 5,000 and 100 bytes against 1,000,000 (D3.2 "a pool device under `bloat_gb` is not")"""
        self.given_pool(bloat_gb=MILLION_BYTES_GB)

        self.assertSilent(self.check())

    def test_prints_nothing_and_exits_0__for_check_when_slot_1s_folder_is_exactly_bloat_gb(self):
        """a folder of exactly the limit is not over it — 0.001953125 × 10⁹ = 1,953,125 bytes, and only strictly larger counts (D11 "strictly larger than that many gigabytes (10⁹ bytes)"; assumed Q4)"""
        self.given_pool(bloat_gb=EDGE_GB, slot_1_bytes=EDGE_BYTES)

        self.assertSilent(self.check())

    def test_exits_1_naming_example_sim_1__for_check_when_slot_1s_folder_is_one_byte_over_bloat_gb(self):
        """one byte over the limit is over it — 1,953,126 > 1,953,125 (D11 "strictly larger"; assumed Q4)"""
        self.given_pool(bloat_gb=EDGE_GB, slot_1_bytes=EDGE_BYTES + 1)

        result = self.check()

        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn("Example Sim 1", result.stdout)

    def test_exits_1_naming_example_sim_1__for_check_when_slot_1s_bytes_lie_beside_data_and_not_in_it(self):
        """the folder measured is `dataPath`'s parent, so bytes beside `data` count — a simulator's bulk is not all under `data` (D11 "the parent of the listing's `dataPath`")"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB, beside_data=True)

        result = self.check()

        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn("Example Sim 1", result.stdout)

    def test_prints_nothing_and_exits_0__for_check_when_slot_1s_folder_links_to_a_large_file_outside_it(self):
        """a symbolic link is not followed — 100 bytes of its own plus a link to 5,000 bytes elsewhere is 100 bytes, under 1,000 (D11 "the sum of the sizes of the regular files under it, links not followed")"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB, slot_1_bytes=SLOT_2_BYTES)
        outside = self.given_bytes(self.scratch / "Elsewhere" / "large.bin", b"x" * SLOT_1_BYTES)
        os.symlink(str(outside), str(self.slot_1_data / "large-link.bin"))

        self.assertSilent(self.check())


# MARK: - R8 · a size that cannot be read is printed as unknown, with no erase line, and is not drift (D11)

class UnknownSize(SizePool):
    """Slot 1's `dataPath` points into a folder that does not exist; slot 2 is listed with no
    `dataPath` at all."""

    def setUp(self):
        super().setUp()
        missing = self.scratch / "Gone" / device_id(1) / "data"
        self.given_devices(sim("Example Sim 1", 1, data_path=missing), sim("Example Sim 2", 2))
        self.given_spec(self.rows, bloat_gb=THOUSAND_BYTES_GB)

    def unknown_lines_for(self, result, name, n):
        """Lines of standard output that say unknown and carry the device's row name or its id."""
        return (lines_with(result.stdout, name, kind=UNKNOWN_SIZE_LINE)
                + lines_with(result.stdout, device_id(n), kind=UNKNOWN_SIZE_LINE))

    def test_names_each_device_as_unknown_with_no_erase_line__for_a_dry_run(self):
        """a size that cannot be read is shown as unknown and never with an erase line — printing 0.0 would hide it, and an erase line for it would be a guess (D11 "printed as unknown with no erase line"; U2 Unknown size; assumed Q2)"""
        result = self.converge()

        self.assertTrue(self.unknown_lines_for(result, "Example Sim 1", 1), result.stdout)
        self.assertTrue(self.unknown_lines_for(result, "Example Sim 2", 2), result.stdout)
        self.assertEqual([], self.erase_lines(result), result.stdout)

    def test_prints_nothing_and_exits_0__for_check(self):
        """an unknown size is not drift — the check would otherwise fail on every device listed without a folder (D11 "and is not drift"; U2 Unknown size)"""
        self.assertSilent(self.check())


# MARK: - R9 · without `bloat_gb`, or for a device that is not its slot's one match, nothing is sized (D11, D6; D3.3)

class NotSized(SizePool):

    def test_prints_no_erase_line__for_a_dry_run_when_two_devices_both_match_row_1_over_bloat_gb(self):
        """devices that share a slot are not sized — only a slot's one match is a pool device to flag (D11 "a device that is its slot's one match")"""
        third = self.given_device_folder(3, SLOT_1_BYTES)
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB, also=[sim("Example Sim 1", 3, data_path=third)])

        result = self.converge()

        self.assertEqual([], self.erase_lines(result), result.stdout)

    def test_prints_nothing_and_exits_0__for_check_when_a_device_with_no_rows_name_is_over_bloat_gb(self):
        """a device whose name is no row's is never sized — every other simulator belongs to the person (D11 "The human's devices are never sized"; D3.3)"""
        human = self.given_device_folder(9, SLOT_1_BYTES)
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB, slot_1_bytes=SLOT_2_BYTES,
                        also=[sim("Example Sim 9", 9, data_path=human)])

        self.assertSilent(self.check())

    def test_never_names_a_device_with_no_rows_name__for_a_dry_run_when_its_folder_is_over_bloat_gb(self):
        """the dry run prints neither the person's device nor an erase line for it — such a device is printed only for a retired runtime (D6 "is printed only by D12"; D11; D3.3)"""
        human = self.given_device_folder(9, SLOT_1_BYTES)
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB, also=[sim("Example Sim 9", 9, data_path=human)])

        result = self.converge()
        output = result.stdout + "\n" + result.stderr

        self.assertNotIn(device_id(9), output)
        self.assertNotIn("Example Sim 9", output)

    def test_prints_no_erase_line__for_a_dry_run_with_no_bloat_gb_when_slot_1s_folder_is_over_10_gb(self):
        """with no `bloat_gb` nothing is sized, not even past the 10 that `init` writes — the key is optional because older specs lack it (D11 "Without the key there is no size check")"""
        self.given_pool(slot_1_bytes=OVER_TEN_GB_BYTES, sparse=True)

        result = self.converge()

        self.assertEqual([], self.erase_lines(result), result.stdout)

    def test_prints_nothing_and_exits_0__for_check_with_no_bloat_gb_when_slot_1s_folder_is_over_10_gb(self):
        """with no `bloat_gb`, a large folder is not drift (D11 "Without the key there is no size check"; U2 "`--check` is silent")"""
        self.given_pool(slot_1_bytes=OVER_TEN_GB_BYTES, sparse=True)

        self.assertSilent(self.check())


# MARK: - R12 · an oversized device alone leaves plain converge's exit status 0 (D9)

class PlainExit(SizePool):

    def test_exits_0__for_a_dry_run_when_the_only_finding_is_an_oversized_device(self):
        """plain converge exits 1 only for what D9 lists, and an oversized device is not on it (D9 "Exit 1 when anything is waiting, duplicated, ambiguous or failed; else 0"; assumed Q3)"""
        self.given_pool(bloat_gb=THOUSAND_BYTES_GB)

        result = self.converge()

        self.assertEqual(0, result.returncode, result.stderr)


# MARK: - a file or folder gone mid-walk is skipped; any other unreadable part leaves the size unknown (D11)

class VanishedDuringWalk(unittest.TestCase):
    """In process: a folder holding `a` (3,000 bytes), `b` (2,000) and `sub/c` (500), and one part
    made to fail with an error raised for exactly that path, as a booted device's churn would."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = scratch.name
        os.mkdir(os.path.join(self.folder, "sub"))
        for name, size in (("a", 3000), ("b", 2000), (os.path.join("sub", "c"), 500)):
            with open(os.path.join(self.folder, name), "wb") as file:
                file.write(b"x" * size)

    def failing(self, function, failing_path, error):
        real = getattr(os, function)

        def fake(path, *args, **kwargs):
            if os.fspath(path) == failing_path:
                raise error(errno.ENOENT if error is FileNotFoundError else errno.EACCES, "fake", failing_path)
            return real(path, *args, **kwargs)
        return mock.patch.object(os, function, fake)

    def test_sums_the_files_left__when_a_file_is_gone_before_its_lstat(self):
        """a file removed between the folder's listing and its lstat is skipped, so an oversized device stays visible (D11)"""
        with self.failing("lstat", os.path.join(self.folder, "b"), FileNotFoundError):
            size = converge.folder_size(self.folder)

        self.assertEqual(3500, size)

    def test_sums_the_files_left__when_a_folder_is_gone_before_it_is_listed(self):
        """a folder removed before the walk lists it is skipped the same way (D11)"""
        with self.failing("scandir", os.path.join(self.folder, "sub"), FileNotFoundError):
            size = converge.folder_size(self.folder)

        self.assertEqual(5000, size)

    def test_is_unknown__when_a_file_cannot_be_read_for_another_reason(self):
        """only a vanished part is skipped; a part refused for another reason still makes the size unknown (D11 "a size that cannot be read is unknown")"""
        with self.failing("lstat", os.path.join(self.folder, "b"), PermissionError):
            size = converge.folder_size(self.folder)

        self.assertIsNone(size)

    def test_is_unknown__when_a_folder_cannot_be_listed_for_another_reason(self):
        """a folder the walk is refused for another reason still makes the size unknown (D11 "a size that cannot be read is unknown")"""
        with self.failing("scandir", os.path.join(self.folder, "sub"), PermissionError):
            size = converge.folder_size(self.folder)

        self.assertIsNone(size)

    def test_is_unknown__when_the_folder_itself_is_gone(self):
        """a device folder that does not exist is unknown, not 0 (D11)"""
        self.assertIsNone(converge.folder_size(os.path.join(self.folder, "missing")))


if __name__ == "__main__":
    unittest.main()
