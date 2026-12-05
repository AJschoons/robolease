"""An Android row's `system_image` (011's A1, D3; U1 rules C1, C2): one optional text key, three
parts joined by `/`, each 1 to 64 characters from `A-Za-z0-9._-` and none `.` or `..`. The row
carries it, and `status` and a lease are as without it. On a simulator or device row, or outside
that form, it is exit 5 naming the row, here from `status`.

Every command runs as `bin/robolease` under `tests.support.scratch_env`, with the fake SDK and a
scratch AVD home, set up by `tests/lease_harness.py`. Now is the clock seam, `CLOCK`."""
import re
import unittest

from robolease import spec
from tests.lease_harness import (
    ANDROID_KIND, ANDROID_LEASE_KEYS, ANDROID_SLOT, AVD_1, CLOCK, OWNER, PHONE_SLOT, SIM_NAME, SIM_SLOT,
    SYSTEM_IMAGE, AndroidTestCase, android_row, device_row, row, sim, slot_entry,
)

# Three parts of 64 characters each, every character of the form among them.
PART_OF_64 = ("Az09._-" * 10)[:64]
IMAGE_OF_64S = "/".join([PART_OF_64, PART_OF_64, PART_OF_64])


class SystemImagePool(AndroidTestCase):
    """`Example Sim 1` listed as `<1>`; `Example_AVD_1` in the AVD home; the spec is each test's."""

    def setUp(self):
        super().setUp()
        self.given_clock(CLOCK)
        self.given_retry_wait(0)
        self.given_devices(sim(SIM_NAME, SIM_SLOT))
        self.given_avd_on_disk(AVD_1, SYSTEM_IMAGE)

    def given_android_row(self, **extra):
        """The spec: slot 1 `Example Sim 1`, and slot 11 `Example_AVD_1` with `extra` keys."""
        self.given_spec([row(SIM_SLOT, SIM_NAME), android_row(ANDROID_SLOT, AVD_1, 5600, 5701, **extra)])

    def loaded_row(self, slot):
        return [loaded for loaded in spec.load(str(self.spec_path)).rows if loaded.slot == slot][0]

    def assertRefusesNamingRow(self, result, slot, name):
        """Exit 5, no traceback, and the row on standard error by its slot or its name (C2 "as
        other field refusals do")."""
        self.assertEqual(5, result.returncode, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(re.search(r"(?<![\w.-])%d(?![\w.])" % slot, result.stderr) or name in result.stderr,
                        result.stderr)


# MARK: - R1 · a row in D3's form carries its image; status and a lease are as without it (C1)

class SystemImageLoads(SystemImagePool):

    def test_carries_the_image_on_slot_11s_row__for_a_system_image_in_its_form(self):
        """the loaded row carries `android-37.0/google_apis_playstore/arm64-v8a` — converge has nothing to create from otherwise (C1 "The row carries it"; R1.1)"""
        self.given_android_row(system_image=SYSTEM_IMAGE)

        self.assertEqual(SYSTEM_IMAGE, self.loaded_row(ANDROID_SLOT).system_image)

    def test_carries_no_image__for_an_android_row_without_system_image(self):
        """a row without the key carries None — every Android spec written before 011 must still load (A1 "One optional text key"; R1.2) Declared guard: a row without the key read as carrying a default image, which converge would then create from."""
        self.given_android_row()

        self.assertIsNone(self.loaded_row(ANDROID_SLOT).system_image)

    def test_loads__for_three_parts_of_64_characters_from_the_whole_form(self):
        """64 characters a part, from the whole form, loads — the edge of D3's form must not be refused (D3 "each 1 to 64 characters from `A-Za-z0-9._-`"; R1.3)"""
        self.given_android_row(system_image=IMAGE_OF_64S)

        result, status = self.status_json()

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(ANDROID_KIND, slot_entry(status, ANDROID_SLOT)["kind"])

    def test_prints_the_same_status_json__as_for_the_row_without_system_image(self):
        """`status --json` is the same document with and without the key — a reader of the status protocol sees no new field (C1 "`status` and every lease are as without it"; R1.4) Declared guard: the new key leaking into `status --json`, a public shape."""
        self.given_android_row()
        _, without = self.status_json()
        self.given_android_row(system_image=SYSTEM_IMAGE)

        _, with_image = self.status_json()

        self.assertEqual(without, with_image)

    def test_prints_and_stores_the_android_lease_keys_and_no_more__for_acquire_kind_android_emulator(self):
        """the printed and the stored lease carry exactly 010's Android lease keys — the image is the spec's, not the lease's (C1 "every lease [is] as without it"; R1.5)"""
        self.given_android_row(system_image=SYSTEM_IMAGE)

        result = self.acquire_android(OWNER)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual((ANDROID_LEASE_KEYS, [ANDROID_LEASE_KEYS]),
                         (set(self.printed_lease(result)), [set(stored) for stored in self.stored_leases()]))


# MARK: - R2 · on another kind, or outside D3's form, it is exit 5 naming the row (C2)

class SystemImageRefused(SystemImagePool):

    def test_exits_5_naming_the_row__for_system_image_on_a_simulator_row(self):
        """a simulator row refuses the key — converge would never read it there, and a person would believe it did (C2 "`system_image` on a simulator … row … Exit 5 naming the row"; A1 "other kinds refuse the key"; R2.1)"""
        simulator = row(SIM_SLOT, SIM_NAME)
        simulator["system_image"] = SYSTEM_IMAGE
        self.given_spec([simulator, android_row(ANDROID_SLOT, AVD_1, 5600, 5701)])

        self.assertRefusesNamingRow(self.status(), SIM_SLOT, SIM_NAME)

    def test_exits_5_naming_the_row__for_system_image_on_a_device_row(self):
        """a physical device row refuses the key (C2 "on a … device row"; A1; R2.2)"""
        self.given_spec([row(SIM_SLOT, SIM_NAME), device_row(system_image=SYSTEM_IMAGE)])

        self.assertRefusesNamingRow(self.status(), PHONE_SLOT, "Example Phone")

    def test_exits_5_naming_the_row__for_an_empty_system_image(self):
        """an empty image names no folder (C2 "outside D3's form (empty, …)"; R2.3)"""
        self.given_android_row(system_image="")

        self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_two_or_four_parts(self):
        """only three parts name an image folder (C2 "two parts"; D3 "three parts joined by `/`"; R2.4)"""
        for image in ("android-37.0/arm64-v8a", "android-37.0/google_apis/arm64-v8a/extra"):
            with self.subTest(image=image):
                self.given_android_row(system_image=image)

                self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_a_part_that_is_dot_or_dot_dot(self):
        """`.` and `..` parts are refused — `..` would name a folder outside `system-images/` (C2 "`..`"; D3 "none `.` or `..`"; R2.5)"""
        for image in ("../google_apis/arm64-v8a", "android-37.0/google_apis/..", "android-37.0/./arm64-v8a"):
            with self.subTest(image=image):
                self.given_android_row(system_image=image)

                self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_a_slash_first_or_last(self):
        """a `/` first would name a path from the root; a `/` last leaves an empty part (C2 "a `/` first"; D3 "each 1 to 64 characters"; R2.6)"""
        for image in ("/android-37.0/google_apis/arm64-v8a", "android-37.0/google_apis/arm64-v8a/"):
            with self.subTest(image=image):
                self.given_android_row(system_image=image)

                self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_a_part_of_65_characters(self):
        """one character past 64 in a part is refused (D3 "each 1 to 64 characters"; R2.7)"""
        self.given_android_row(system_image="/".join([PART_OF_64, PART_OF_64 + "x", PART_OF_64]))

        self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_a_character_outside_the_form(self):
        """a character outside `A-Za-z0-9._-` is refused (D3 "from `A-Za-z0-9._-`"; R2.8)"""
        for image in ("android 37.0/google_apis/arm64-v8a", "android-37.0/google+apis/arm64-v8a",
                      "android-37.0/google_apis/arm64-v8é"):
            with self.subTest(image=image):
                self.given_android_row(system_image=image)

                self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)

    def test_exits_5_naming_the_row__for_a_system_image_that_is_not_text(self):
        """a number or an array is no image path (A1 "One optional text key"; D3; R2.9)"""
        for image in (37, ["android-37.0", "google_apis", "arm64-v8a"]):
            with self.subTest(image=image):
                self.given_android_row(system_image=image)

                self.assertRefusesNamingRow(self.status(), ANDROID_SLOT, AVD_1)


if __name__ == "__main__":
    unittest.main()
