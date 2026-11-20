"""Persistenz, Transportierbarkeit, Integrität und Konflikte der Bibliothek."""

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from clamping_library import Component, Fixture, LibraryConflictError, LibraryError, LibraryStore, SCHEMA_VERSION
from clamping_transforms import LinearMotion, Marker, Pose, marker_matrix, pose_matrix
import numpy as np


class LibraryTests(unittest.TestCase):
    def test_hierarchy_and_carrier_thickness_roundtrip_and_duplicate(self):
        fixture = self.fixture()
        base, jaw = fixture.components
        jaw.parent_component_id = base.component_id
        fixture.marker = Marker("DICT_5X5_100", 60, 25, Pose((1, 2, 65)), jaw.component_id, 3.5)
        self.store.save([fixture])
        loaded = self.store.load()[0]
        self.assertEqual(loaded.components[1].parent_component_id, base.component_id)
        self.assertEqual(loaded.marker.thickness_mm, 3.5)
        np.testing.assert_allclose(marker_matrix(loaded)[:3, 3], [1, 2, 68.5])
        duplicate = loaded.duplicate()
        self.assertEqual(duplicate.components[1].parent_component_id, duplicate.components[0].component_id)
        self.assertEqual(duplicate.marker.thickness_mm, 3.5)

    def test_schema_four_keeps_geometry_and_adds_only_organizational_hierarchy(self):
        fixture = self.fixture()
        fixture.components[1].motion = LinearMotion("Y", 12)
        fixture.marker = Marker("DICT_5X5_100", 60, 25, Pose((1, 2, 65)))
        self.store.save([fixture])
        data = json.loads(self.store.path.read_bytes())
        data["schema_version"] = 4
        data.pop("marker_pose_origin")
        entry = data["fixtures"][0]
        entry["marker"].pop("thickness_mm")
        for part in entry["components"]:
            part.pop("parent_component_id")
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        before = self.store.path.read_bytes()
        loaded = self.store.load()[0]
        self.assertEqual(before, self.store.path.read_bytes())
        self.assertEqual(loaded.marker.thickness_mm, 0)
        self.assertEqual(loaded.components[1].parent_component_id, loaded.components[0].component_id)
        np.testing.assert_allclose(marker_matrix(loaded), marker_matrix(fixture))

    def test_cycles_missing_parent_and_invalid_thickness_preserve_library(self):
        fixture = self.fixture()
        self.store.save([fixture])
        before = self.store.path.read_bytes()
        base, jaw = fixture.components
        for parent in (jaw.component_id, "missing"):
            base.parent_component_id = parent
            jaw.parent_component_id = base.component_id
            with self.assertRaises(LibraryError):
                self.store.save([fixture])
            self.assertEqual(self.store.path.read_bytes(), before)
        base.parent_component_id = None
        for thickness in (-1, True, "3", float("nan"), float("inf")):
            fixture.marker = Marker("DICT_5X5_100", 60, 25, Pose(), thickness_mm=thickness)
            with self.assertRaises(ValueError):
                self.store.save([fixture])
            self.assertEqual(self.store.path.read_bytes(), before)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "part.step"
        self.source.write_bytes(b"test geometry bytes")
        self.store = LibraryStore(self.root / "library" / "library.json")
        self.store.load()

    def fixture(self):
        return Fixture("Spannbock", notes="Zwei Komponenten", components=[Component("Bock", self.source), Component("Backe", self.source)])

    def test_group_roundtrip_and_portable_sources(self):
        fixture = self.fixture()
        saved = self.store.save([fixture])
        self.assertEqual(fixture.components[0].path, self.source)
        self.assertEqual(len(saved[0].components), 2)
        self.assertEqual(saved[0].components[0].path, saved[0].components[1].path)
        self.assertEqual(len(list((self.store.root / "geometries").iterdir())), 1)
        relocated = self.root / "moved"
        shutil.copytree(self.store.root, relocated)
        self.source.unlink()
        loaded = LibraryStore(relocated / "library.json").load()
        self.assertEqual(loaded[0].type_id, fixture.type_id)
        self.assertEqual(loaded[0].notes, fixture.notes)
        self.assertTrue(loaded[0].components[0].path.is_relative_to(relocated))
        self.assertEqual(loaded[0].components[0].path.read_bytes(), b"test geometry bytes")

    def test_duplicate_has_independent_ids_and_components(self):
        original = self.fixture()
        duplicate = original.duplicate()
        duplicate.components.pop()
        self.assertNotEqual(original.type_id, duplicate.type_id)
        self.assertNotEqual(original.components[0].component_id, duplicate.components[0].component_id)
        self.assertEqual(len(original.components), 2)

    def test_external_write_is_not_overwritten(self):
        self.store.save([self.fixture()])
        other = LibraryStore(self.store.path)
        fixtures = other.load()
        fixtures[0].name = "Extern geändert"
        other.save(fixtures)
        before = self.store.path.read_bytes()
        with self.assertRaises(LibraryConflictError):
            self.store.save([])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_changed_source_does_not_replace_saved_library(self):
        saved = self.store.save([self.fixture()])
        before = self.store.path.read_bytes()
        saved[0].components[0].path.write_bytes(b"tampered")
        with self.assertRaises(LibraryError):
            self.store.save(saved)
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_path_traversal_and_unknown_schema_rejected(self):
        self.store.save([self.fixture()])
        data = json.loads(self.store.path.read_bytes())
        data["fixtures"][0]["components"][0]["source"] = "../part.step"
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(LibraryError):
            self.store.load()
        data["schema_version"] = 999
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(LibraryError):
            self.store.load()

    def test_invalid_save_preserves_file_and_releases_lock(self):
        self.store.save([self.fixture()])
        before = self.store.path.read_bytes()
        invalid = self.fixture()
        invalid.name = " "
        with self.assertRaises(LibraryError):
            self.store.save([invalid])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertFalse(self.store.path.with_suffix(".json.lock").exists())

    def test_motion_reference_and_marker_roundtrip(self):
        fixture = self.fixture()
        fixture.components[1].motion = LinearMotion("Y", 5, -10, 25)
        fixture.reference = Pose((10, -20, 30), (10, 20, 30))
        fixture.reference_component_id = fixture.components[0].component_id
        fixture.marker = Marker("DICT_5X5_100", 63, 25, Pose((1, 2, 3), (0, 90, 0)), fixture.components[1].component_id)
        expected = marker_matrix(fixture)
        self.store.save([fixture])
        loaded = self.store.load()[0]
        self.assertEqual(loaded.components[1].motion, fixture.components[1].motion)
        self.assertEqual(loaded.reference_component_id, fixture.reference_component_id)
        np.testing.assert_allclose(marker_matrix(loaded), expected, atol=1e-10)
        self.assertEqual(json.loads(self.store.path.read_bytes())["schema_version"], SCHEMA_VERSION)

    def test_schema_one_migration_only_writes_on_save(self):
        self.store.save([self.fixture()])
        data = json.loads(self.store.path.read_bytes())
        data["schema_version"] = 1
        for fixture in data["fixtures"]:
            for key in ("reference_in_cad", "reference_component_id", "marker"):
                fixture.pop(key)
            for component in fixture["components"]:
                component.pop("motion")
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        before = self.store.path.read_bytes()
        loaded = self.store.load()
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertIsNone(loaded[0].reference)
        self.assertIsNone(loaded[0].marker)
        self.assertTrue(all(c.motion is None for c in loaded[0].components))
        self.store.save(loaded)
        self.assertEqual(json.loads(self.store.path.read_bytes())["schema_version"], SCHEMA_VERSION)

    def test_schema_two_preserved_until_save_and_preview_defaults_inactive(self):
        fixture = self.fixture()
        fixture.reference = Pose((1, 2, 3), (0, 0, 25))
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose((5, 6, 40)))
        self.store.save([fixture])
        data = json.loads(self.store.path.read_bytes())
        data["schema_version"] = 2
        data["fixtures"][0].pop("image_test")
        data["fixtures"][0].pop("derived_marker_height")
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        before = self.store.path.read_bytes()
        loaded = self.store.load()[0]
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(loaded.reference, fixture.reference)
        self.assertFalse(loaded.use_for_image_test)
        self.assertIsNone(loaded.mounting_surface)
        np.testing.assert_allclose(marker_matrix(loaded), marker_matrix(fixture))

    def test_image_test_mounting_and_derived_height_persist(self):
        fixture = self.fixture()
        fixture.reference = Pose()
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose((0, 0, 65)))
        fixture.mounting_surface = "support_plate"
        fixture.use_for_image_test = True
        self.store.save([fixture])
        loaded = self.store.load()[0]
        self.assertTrue(loaded.use_for_image_test)
        self.assertEqual(loaded.mounting_surface, "support_plate")
        height = json.loads(self.store.path.read_bytes())["fixtures"][0]["derived_marker_height"]
        self.assertEqual(height["marker_center_z_woks_mm"], 85)
        self.assertFalse(loaded.duplicate().use_for_image_test)
        loaded.mounting_surface = "substrate"
        self.store.save([loaded])
        height = json.loads(self.store.path.read_bytes())["fixtures"][0]["derived_marker_height"]
        self.assertIsNone(height["marker_center_z_woks_mm"])
        self.assertTrue(height["requires_substrate_thickness"])

    def test_duplicate_remaps_marker_and_support_parents(self):
        fixture = self.fixture()
        fixture.reference = Pose()
        fixture.reference_component_id = fixture.components[0].component_id
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose(), fixture.components[1].component_id)
        duplicate = fixture.duplicate()
        self.assertEqual(duplicate.reference_component_id, duplicate.components[0].component_id)
        self.assertEqual(duplicate.marker.parent_component_id, duplicate.components[1].component_id)
        self.assertNotEqual(duplicate.marker.parent_component_id, fixture.marker.parent_component_id)

    def test_schema_three_loads_without_offset_or_automatic_rewrite(self):
        fixture = self.fixture()
        fixture.reference = Pose()
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose((0, 0, 65)))
        fixture.mounting_surface = "support_plate"
        fixture.use_for_image_test = True
        self.store.save([fixture])
        data = json.loads(self.store.path.read_bytes())
        data["schema_version"] = 3
        data["fixtures"][0]["image_test"].pop("offset_mm")
        self.store.path.write_text(json.dumps(data), encoding="utf-8")
        before = self.store.path.read_bytes()
        loaded = self.store.load()[0]
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(loaded.mounting_offset_mm, 0)
        self.assertTrue(loaded.use_for_image_test)
        self.assertEqual(loaded.reference, fixture.reference)

    def test_offset_roundtrip_and_invalid_offset_preserves_saved_data(self):
        fixture = self.fixture()
        fixture.reference = Pose()
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose((0, 0, 65)))
        fixture.mounting_surface = "support_plate_offset"
        fixture.mounting_offset_mm = 12.5
        fixture.use_for_image_test = True
        self.store.save([fixture])
        loaded = self.store.load()[0]
        self.assertEqual(loaded.mounting_offset_mm, 12.5)
        self.assertEqual(loaded.mounting_surface, "support_plate_offset")
        self.assertEqual(loaded.duplicate().mounting_offset_mm, 12.5)
        height = json.loads(self.store.path.read_bytes())["fixtures"][0]["derived_marker_height"]
        self.assertEqual(height["marker_center_z_woks_mm"], 97.5)
        before = self.store.path.read_bytes()
        loaded.mounting_offset_mm = float("nan")
        with self.assertRaises(ValueError):
            self.store.save([loaded])
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertFalse(self.store.path.with_suffix(".json.lock").exists())

    def test_invalid_marker_cannot_overwrite_library(self):
        self.store.save([self.fixture()])
        before = self.store.path.read_bytes()
        fixture = self.fixture()
        for marker in (Marker("DICT_5X5_100", 100, 30, Pose()), Marker("unknown", 0, 30, Pose()), Marker("DICT_5X5_100", 0, 0, Pose())):
            fixture.marker = marker
            with self.assertRaises(ValueError):
                self.store.save([fixture])
            self.assertEqual(self.store.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
