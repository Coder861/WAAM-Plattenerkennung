"""Unabhängig bekannte Kamerageometrie, echte Markerbilder und Datenfehler."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from clamping_image_test import (
    camera_projection, compile_definitions, detect_library_markers,
    draw_model_overlay, instance_from_corners, load_definitions,
    model_lines_in_fixture_m, project_segments,
)
from clamping_library import Component, Fixture, LibraryStore
from clamping_mounting import marker_height_data
from clamping_transforms import LinearMotion, Marker, Pose, marker_matrix


K = np.array([[1500., 0, 800], [0, 1500., 650], [0, 0, 1]])
eye = np.array([0.1, -0.35, 1.2])
forward = -eye / np.linalg.norm(eye)
right = np.cross(forward, [0, 1, 0])
right /= np.linalg.norm(right)
R = np.array([right, np.cross(forward, right), forward])
t = -R @ eye
rvec, _ = cv2.Rodrigues(R)


def homography(z):
    matrix = K @ np.column_stack([R[:, :2], t + z * R[:, 2]])
    return matrix, np.linalg.inv(matrix)


def project(points):
    result, _ = cv2.projectPoints(np.asarray(points, dtype=float), rvec, t, K, None)
    return result.reshape(-1, 2)


def fixture(marker_id=60, marker_height=65, surface="support_plate"):
    return Fixture("Testtyp", components=[Component("Bock", Path("unused.step"))],
                   reference=Pose(), marker=Marker("DICT_5X5_100", marker_id, 40, Pose((25, 40, marker_height), (0, 0, 90))),
                   mounting_surface=surface, use_for_image_test=True)


def marker_corners_world(definition, origin, angle):
    theta = np.deg2rad(angle)
    ca, sa = np.cos(theta), np.sin(theta)
    world_from_fixture = np.eye(4)
    world_from_fixture[:3, :3] = [[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]]
    world_from_fixture[:3, 3] = origin
    world_from_marker = world_from_fixture @ definition.marker_in_fixture_m
    half = definition.fixture.marker.width_mm / 2000
    corners = np.array([[-half, half, 0, 1], [half, half, 0, 1], [half, -half, 0, 1], [-half, -half, 0, 1]])
    return (world_from_marker @ corners.T).T[:, :3], world_from_fixture


def paste_marker(image, marker_id, corners):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    texture = cv2.aruco.generateImageMarker(dictionary, marker_id, 240)
    mapping = cv2.getPerspectiveTransform(np.float32([[0, 0], [239, 0], [239, 239], [0, 239]]), np.asarray(corners, dtype=np.float32))
    rendered = cv2.warpPerspective(texture, mapping, (image.shape[1], image.shape[0]), flags=cv2.INTER_NEAREST, borderValue=255)
    np.minimum(image, rendered, out=image)


class ImageTestTests(unittest.TestCase):
    def test_carrier_thickness_combines_once_with_each_mounting_height(self):
        for surface, expected in (("support_plate", .0885), ("substrate", .0985), ("support_plate_offset", .101)):
            item = fixture(surface=surface)
            item.marker.thickness_mm = 3.5
            item.mounting_offset_mm = 12.5
            definitions, _ = compile_definitions([item], 10)
            definition = next(iter(definitions.values()))
            self.assertAlmostEqual(definition.marker_z_m, expected)
            self.assertEqual(marker_height_data(item)["above_contact_mm"], 68.5)

    def test_full_wrapper_uses_carrier_thickness_from_saved_library(self):
        import visionPipeline as pipeline
        from clamping_image_scene import create_scene

        with tempfile.TemporaryDirectory() as directory:
            image, info, calibration, library_path, expected = create_scene(directory, "support_plate_offset", 12.5, 3.5)
            _, result = pipeline.runFixtureLibraryPreview(image, info, calibration, 123, library_path)
            self.assertEqual(result["clamp_count"], 1)
            instance = result["instances"][0]
            self.assertAlmostEqual(instance["marker_z_woks_m"], .101)
            self.assertEqual(instance["marker_thickness_mm"], 3.5)
            self.assertIn("Trägerdicke: 3.500 mm", result["report"])
            np.testing.assert_allclose(np.asarray(instance["T_woks_from_fixture_m"])[:3, 3], expected[:3, 3], atol=.002)

    def test_mounting_heights_and_no_implicit_activation(self):
        direct, substrate = fixture(), fixture(61, surface="substrate")
        definitions, _ = compile_definitions([direct, substrate], 12)
        self.assertAlmostEqual(definitions[("DICT_5X5_100", 60)].marker_z_m, .085)
        self.assertAlmostEqual(definitions[("DICT_5X5_100", 61)].marker_z_m, .097)
        self.assertIsNone(marker_height_data(substrate)["marker_center_z_woks_mm"])
        direct.use_for_image_test = False
        definitions, inactive = compile_definitions([direct], 12)
        self.assertEqual(definitions, {})
        self.assertEqual(inactive, [direct.name])

    def test_signed_support_offset_changes_only_world_mounting_plane(self):
        item = fixture(surface="support_plate_offset")
        item.mounting_offset_mm = 12.5
        local_marker = marker_matrix(item).copy()
        definitions, _ = compile_definitions([item], 123)
        definition = next(iter(definitions.values()))
        self.assertAlmostEqual(definition.base_z_m, .0325)
        self.assertAlmostEqual(definition.marker_z_m, .0975)
        self.assertEqual(marker_height_data(item)["marker_center_z_woks_mm"], 97.5)
        corners, expected = marker_corners_world(definition, [.1, -.08, .0325], 30)
        instance = instance_from_corners(definition, project(corners), homography(.0975)[1])
        np.testing.assert_allclose(instance["T_woks_from_fixture_m"], expected, atol=1e-12)
        self.assertEqual(instance["mounting_offset_mm"], 12.5)
        np.testing.assert_array_equal(marker_matrix(item), local_marker)
        item.mounting_offset_mm = -5
        definitions, _ = compile_definitions([item], 123)
        self.assertAlmostEqual(next(iter(definitions.values())).marker_z_m, .080)
        item.mounting_surface = "substrate"
        definitions, _ = compile_definitions([item], 10)
        self.assertAlmostEqual(next(iter(definitions.values())).marker_z_m, .095)
        item.mounting_surface = "support_plate"
        definitions, _ = compile_definitions([item], 10)
        self.assertAlmostEqual(next(iter(definitions.values())).marker_z_m, .085)

    def test_invalid_mounting_offsets_are_rejected(self):
        for value in (True, float("nan"), float("inf"), "12"):
            item = fixture(surface="support_plate_offset")
            item.mounting_offset_mm = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                compile_definitions([item], 10)

    def test_exact_pose_with_marker_offset_rotation_and_perspective(self):
        definitions, _ = compile_definitions([fixture()], 10)
        definition = next(iter(definitions.values()))
        corners, expected = marker_corners_world(definition, [0.1, -.08, .02], 30)
        pixels = project(corners)
        instance = instance_from_corners(definition, pixels, homography(.085)[1])
        np.testing.assert_allclose(instance["T_woks_from_fixture_m"], expected, atol=1e-12)
        self.assertAlmostEqual(instance["marker_width_observed_mm"], 40, places=9)
        self.assertAlmostEqual(instance["marker_angle_z_deg"], 120, places=9)
        self.assertAlmostEqual(instance["fixture_angle_z_deg"], 30, places=9)
        image_mean = homography(.085)[1] @ [*pixels.mean(axis=0), 1]
        naive_center = image_mean[:2] / image_mean[2]
        self.assertGreater(np.linalg.norm(naive_center - corners[:, :2].mean(axis=0)), 1e-5)

    def test_actual_detector_multiple_heights_repeated_type_and_unknown_id(self):
        definitions, _ = compile_definitions([fixture(), fixture(61, 120)], 10)
        image = np.full((1300, 1600), 255, dtype=np.uint8)
        expected = []
        for marker_id, origin, angle in ((60, [-.23, .13, .02], 0), (60, [.10, .13, .02], 20), (61, [-.05, -.17, .02], -20)):
            definition = definitions[("DICT_5X5_100", marker_id)]
            corners, transform = marker_corners_world(definition, origin, angle)
            paste_marker(image, marker_id, project(corners))
            expected.append((marker_id, transform))
        corners, _ = marker_corners_world(definitions[("DICT_5X5_100", 60)], [.28, -.2, .02], 0)
        paste_marker(image, 62, project(corners))
        callback = Mock(side_effect=homography)
        instances, unknown, rejected = detect_library_markers(image, definitions, callback)
        self.assertEqual(len(instances), 3)
        self.assertEqual(unknown, [62])  # Keine alte LUT-/Ersatzgeometrie.
        self.assertEqual(rejected, [])
        self.assertEqual(callback.call_count, 2)  # Eine Matrix je Höhe, keine je Instanz nötig.
        self.assertEqual(len({i["instance_id"] for i in instances}), 3)
        for marker_id, transform in expected:
            candidates = [i for i in instances if i["aruco_id"] == marker_id]
            closest = min(candidates, key=lambda i: np.linalg.norm(np.asarray(i["T_woks_from_fixture_m"])[:2, 3] - transform[:2, 3]))
            np.testing.assert_allclose(np.asarray(closest["T_woks_from_fixture_m"])[:3, 3], transform[:3, 3], atol=.0015)

    def test_incomplete_tilted_inverted_and_ambiguous_definitions_rejected(self):
        cases = []
        for field, value in (("reference", None), ("mounting_surface", None), ("marker", None), ("components", [])):
            item = fixture()
            setattr(item, field, value)
            cases.append(item)
        for pose in (Pose((0, 0, 30), (10, 0, 0)), Pose((0, 0, 30), (180, 0, 0)), Pose((0, 0, -1))):
            item = fixture()
            item.marker.pose_in_parent = pose
            cases.append(item)
        for item in cases:
            with self.subTest(item=item), self.assertRaises(ValueError):
                compile_definitions([item], 10)
        with self.assertRaisesRegex(ValueError, "Mehrdeutige"):
            compile_definitions([fixture(), fixture()], 10)
        for thickness in (True, -1, float("nan")):
            with self.assertRaises(ValueError):
                compile_definitions([fixture()], thickness)

    def test_camera_projection_matches_independent_opencv_projection(self):
        projection = camera_projection(homography)
        points = np.array([[.1, .2, 0], [.1, .2, .15], [-.3, .1, .05]])
        homogeneous = np.column_stack([points, np.ones(len(points))]) @ projection.T
        np.testing.assert_allclose(homogeneous[:, :2] / homogeneous[:, 2, None], project(points), atol=1e-10)
        self.assertGreater(np.linalg.norm(project(points[:2])[0] - project(points[:2])[1]), 5)
        lines = project_segments(np.array([[points[0], points[1]]]), np.eye(4), projection, (1300, 1600, 3))
        self.assertEqual(len(lines), 1)
        np.testing.assert_allclose(lines[0], np.rint(project(points[:2])), atol=0)

    def test_model_overlay_preserves_source_and_moves_only_jaw(self):
        import pyvista as pv
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "box.stl"
            pv.Box(bounds=(0, 100, 0, 80, 0, 20)).triangulate().save(source)
            item = fixture()
            item.components = [Component("Bock", source, "mm"), Component("Backe", source, "mm", motion=LinearMotion("Y", 12))]
            store = LibraryStore(root / "library" / "library.json")
            store.load()
            item = store.save([item])[0]
            definitions, _, _ = load_definitions(store.path, 10)
            lines = model_lines_in_fixture_m(item, root / "cache")
            self.assertGreater(len(lines), 0)
            before = source.read_bytes()
            self.assertAlmostEqual(float(lines[:, :, 1].max()), .092)
            definition = next(iter(definitions.values()))
            corners, _ = marker_corners_world(definition, [0, 0, .02], 0)
            instance = instance_from_corners(definition, project(corners), homography(definition.marker_z_m)[1])
            frame = np.full((1300, 1600, 3), 255, np.uint8)
            output = draw_model_overlay(frame, [instance], definitions, camera_projection(homography), root / "cache")
            self.assertTrue(np.any(output != frame))
            self.assertTrue(np.all(frame == 255))
            self.assertEqual(source.read_bytes(), before)
            item.components[1].path.write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "Prüfsumme"):
                load_definitions(store.path, 10)

    def test_marker_on_moving_component_uses_saved_configuration(self):
        item = fixture()
        item.components[0].motion = LinearMotion("Z", 12)
        item.marker.parent_component_id = item.components[0].component_id
        definitions, _ = compile_definitions([item], 10)
        self.assertAlmostEqual(next(iter(definitions.values())).marker_z_m, .097)

    def test_no_active_types_produces_actionable_error_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "library.json"
            with self.assertRaisesRegex(ValueError, "Keine Spannmittel"):
                load_definitions(path, 10)
            self.assertFalse(path.exists())

    def test_full_wrapper_with_actual_charuco_and_aruco_image_restores_state(self):
        import visionPipeline as pipeline
        from clamping_image_scene import create_scene

        with tempfile.TemporaryDirectory() as directory:
            image, info, calibration, library_path, expected = create_scene(directory)
            names = ("camera_matrix", "dist_coeffs", "img_undistort", "charuco_rvec", "charuco_tvec")
            previous = {name: getattr(pipeline, name) for name in names}
            output, result = pipeline.runFixtureLibraryPreview(image, info, calibration, 10, library_path)
            self.assertEqual(result["clamp_count"], 1)
            self.assertIn("keine CAD-/Automatik-Ausgabe", result["report"])
            np.testing.assert_allclose(np.asarray(result["instances"][0]["T_woks_from_fixture_m"])[:3, 3], expected[:3, 3], atol=.002)
            self.assertTrue(np.any(output != image))
            for name in names:
                self.assertIs(getattr(pipeline, name), previous[name])
            with patch.object(pipeline, "getCharucoPose", side_effect=RuntimeError("board missing")):
                with self.assertRaisesRegex(RuntimeError, "board missing"):
                    pipeline.runFixtureLibraryPreview(image, info, calibration, 10, library_path)
            for name in names:
                self.assertIs(getattr(pipeline, name), previous[name])
            np.savez(calibration, camera_matrix=K, dist_coeffs=np.zeros(5), resolution=["800x650"])
            with self.assertRaisesRegex(ValueError, "Keine automatische Skalierung"):
                pipeline.runFixtureLibraryPreview(image, info, calibration, 10, library_path)

    def test_full_wrapper_uses_offset_from_saved_library(self):
        import visionPipeline as pipeline
        from clamping_image_scene import create_scene

        with tempfile.TemporaryDirectory() as directory:
            image, info, calibration, library_path, expected = create_scene(directory, "support_plate_offset", 12.5)
            output, result = pipeline.runFixtureLibraryPreview(image, info, calibration, 123, library_path)
            self.assertEqual(result["clamp_count"], 1)
            instance = result["instances"][0]
            self.assertAlmostEqual(instance["marker_z_woks_m"], .0975)
            np.testing.assert_allclose(np.asarray(instance["T_woks_from_fixture_m"])[:3, 3], expected[:3, 3], atol=.002)
            self.assertIn("Offset von Spannplatte (+12.500 mm)", result["report"])
            self.assertEqual(output.shape, image.shape)


if __name__ == "__main__":
    unittest.main()
