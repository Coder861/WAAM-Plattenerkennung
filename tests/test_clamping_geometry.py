"""Unabhängige Prüfungen der Importmaße und erhaltenen CAD-Koordinaten."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cadquery as cq
import numpy as np
import pyvista as pv

from clamping_geometry import load_preview_part


class GeometryImportTests(unittest.TestCase):
    def test_step_components_keep_shared_coordinates(self):
        with tempfile.TemporaryDirectory() as directory:
            expected_bounds = (
                (10, 20, -20, 0, 30, 60),
                (-50, -46, 30, 35, 5, 11),
            )
            parts = []
            for index, (size, offset) in enumerate((
                ((10, 20, 30), (10, -20, 30)),
                ((4, 5, 6), (-50, 30, 5)),
            )):
                shape = cq.Workplane().box(*size, centered=False).translate(offset)
                path = Path(directory) / f"part_{index}.step"
                cq.exporters.export(shape, str(path))
                part = load_preview_part(path)
                parts.append(part)
                np.testing.assert_allclose(part.bounds_mm, expected_bounds[index], atol=1e-5)
                np.testing.assert_allclose(part.mesh.bounds, expected_bounds[index], atol=1e-5)
            # Auch die relative Lage darf nicht durch individuelle Zentrierung verschwinden.
            np.testing.assert_allclose(
                parts[1].mesh.center - np.asarray(parts[0].mesh.center),
                (-63, 42.5, -37), atol=1e-5,
            )

    def test_step_declared_inches_are_converted_to_mm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "inches.step"
            shape = cq.Workplane().box(25.4, 50.8, 76.2, centered=False)
            shape.val().exportStep(str(path), unit="MM", outputUnit="INCH")
            part = load_preview_part(path)
            np.testing.assert_allclose(part.dimensions_mm, (25.4, 50.8, 76.2), atol=1e-5)

    def test_stl_requires_explicit_units_and_scales_origin_too(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "centimeters.stl"
            pv.Box(bounds=(1, 2, -2, 0, 3, 6)).triangulate().save(path)
            with self.assertRaises(ValueError):
                load_preview_part(path)
            part = load_preview_part(path, stl_unit="cm")
            np.testing.assert_allclose(part.mesh.bounds, (10, 20, -20, 0, 30, 60))

    def test_multibody_step_keeps_all_components(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "compound.step"
            one = cq.Workplane().box(2, 2, 2, centered=False).val()
            two = cq.Workplane().box(3, 3, 3, centered=False).translate((10, 0, 0)).val()
            cq.exporters.export(cq.Compound.makeCompound([one, two]), str(path))
            part = load_preview_part(path)
            np.testing.assert_allclose(part.mesh.bounds, (0, 13, 0, 3, 0, 3), atol=1e-5)

    def test_cad_edges_and_cache_roundtrip_without_reimport(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "box.step"
            cq.exporters.export(cq.Workplane().box(10, 20, 30), str(path))
            first = load_preview_part(path, cache_dir=root / "cache")
            self.assertEqual(first.edges.n_cells, 12)
            self.assertEqual(len(list((root / "cache").glob("*.vtp"))), 1)
            with patch("cadquery.importers.importStep", side_effect=AssertionError("STEP reimported")):
                cached = load_preview_part(path, cache_dir=root / "cache")
            np.testing.assert_allclose(cached.mesh.points, first.mesh.points)
            np.testing.assert_allclose(cached.edges.points, first.edges.points)
            np.testing.assert_array_equal(cached.edges.lines, first.edges.lines)

    def test_cache_changes_with_stl_unit_and_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "box.stl"
            pv.Box(bounds=(0, 1, 0, 1, 0, 1)).triangulate().save(path)
            millimeters = load_preview_part(path, stl_unit="mm", cache_dir=root / "cache")
            centimeters = load_preview_part(path, stl_unit="cm", cache_dir=root / "cache")
            self.assertEqual(millimeters.dimensions_mm, (1, 1, 1))
            self.assertEqual(centimeters.dimensions_mm, (10, 10, 10))
            pv.Box(bounds=(0, 2, 0, 2, 0, 2)).triangulate().save(path)
            changed = load_preview_part(path, stl_unit="mm", cache_dir=root / "cache")
            self.assertEqual(changed.dimensions_mm, (2, 2, 2))
            self.assertNotEqual(millimeters.source_sha256, changed.source_sha256)


if __name__ == "__main__":
    unittest.main()
