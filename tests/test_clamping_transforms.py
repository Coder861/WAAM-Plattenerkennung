import unittest

import numpy as np
from workcell_geometry import SUPPORT_PLATE_TOP_Z_WOKS_M, marker_z_on_support_plate_mm

from clamping_library import Component, Fixture, LibraryError, validate_fixture
from clamping_transforms import (
    LinearMotion, Marker, Pose, component_matrix, frame_from_points,
    frame_on_surface, marker_matrix, marker_pose_in_parent, matrix_pose,
    motion_matrix, pose_matrix, marker_base_matrix,
)


class TransformTests(unittest.TestCase):
    def test_carrier_thickness_along_local_normal_and_reference_change(self):
        jaw = Component("Backe", "unused.step", motion=LinearMotion("Y", 12))
        fixture = Fixture("Träger", components=[jaw])
        fixture.marker = Marker("DICT_5X5_100", 60, 30, Pose((10, 20, 30), (0, 90, 0)), jaw.component_id, 4)
        np.testing.assert_allclose(marker_base_matrix(fixture)[:3, 3], [10, 32, 30])
        np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], [14, 32, 30], atol=1e-10)
        physical = marker_matrix(fixture)
        fixture.reference = Pose((5, -20, 8), (23, -40, 10))
        np.testing.assert_allclose(pose_matrix(fixture.reference) @ marker_matrix(fixture), physical, atol=1e-10)

    def test_hierarchy_does_not_change_existing_component_motion(self):
        base = Component("Bock", "unused.step", motion=LinearMotion("X", 100))
        jaw = Component("Backe", "unused.step", motion=LinearMotion("Y", 12), parent_component_id=base.component_id)
        fixture = Fixture("Baugruppe", components=[base, jaw])
        np.testing.assert_allclose(component_matrix(fixture, jaw)[:3, 3], [0, 12, 0])

    def test_existing_support_plate_height_added_once_at_woks_boundary(self):
        self.assertEqual(SUPPORT_PLATE_TOP_Z_WOKS_M, 0.020)
        self.assertEqual(marker_z_on_support_plate_mm(0), 20)
        self.assertEqual(marker_z_on_support_plate_mm(65), 85)

    def test_same_contact_plane_keeps_height_under_xy_origin_change(self):
        fixture = Fixture("Direkte Montage", reference=Pose((100, -40, 12), (0, 0, 90)))
        fixture.marker = Marker("DICT_5X5_100", 0, 30, Pose((120, -20, 77)))
        original_marker = pose_matrix(fixture.marker.pose_in_parent).copy()
        self.assertAlmostEqual(marker_z_on_support_plate_mm(float(marker_matrix(fixture)[2, 3])), 85)
        fixture.reference = Pose((-10, 70, 12), (0, 0, -25))
        self.assertAlmostEqual(marker_z_on_support_plate_mm(float(marker_matrix(fixture)[2, 3])), 85)
        np.testing.assert_array_equal(pose_matrix(fixture.marker.pose_in_parent), original_marker)

    def test_invalid_contact_heights_rejected(self):
        for value in (float("nan"), float("inf"), True, "65"):
            with self.assertRaises(ValueError):
                marker_z_on_support_plate_mm(value)

    def test_known_rotated_translated_point(self):
        result = pose_matrix(Pose((10, 20, 30), (0, 0, 90))) @ [2, 0, 0, 1]
        np.testing.assert_allclose(result, (10, 22, 30, 1), atol=1e-10)

    def test_rotation_order_rx_then_ry_then_rz(self):
        # Rx(90): +Y→+Z, Ry(90): +Z→+X, Rz(90): +X→+Y.
        result = pose_matrix(Pose(rotation_deg=(90, 90, 90))) @ [0, 1, 0, 1]
        np.testing.assert_allclose(result, (0, 1, 0, 1), atol=1e-10)

    def test_euler_roundtrip_including_gimbal_lock(self):
        for angles in ((23, 42, -128), (20, 90, 30), (20, -90, 30), (180, 0, -90)):
            matrix = pose_matrix(Pose((1, 2, 3), angles))
            np.testing.assert_allclose(pose_matrix(matrix_pose(matrix)), matrix, atol=1e-10)

    def test_motion_is_along_cad_axis_not_changed_reference_axis(self):
        component = Component("Backe", "unused.step", motion=LinearMotion("Y", 5))
        fixture = Fixture("Test", components=[component], reference=Pose((10, 20, 0), (0, 0, 90)))
        result = component_matrix(fixture, component) @ [10, 20, 0, 1]
        np.testing.assert_allclose(result, (5, 0, 0, 1), atol=1e-10)

    def test_bound_marker_follows_only_its_component(self):
        jaw = Component("Backe", "unused.step", motion=LinearMotion("Z", 7))
        base = Component("Bock", "unused.step", motion=LinearMotion("X", 100))
        fixture = Fixture("Test", components=[jaw, base], reference=Pose((10, 0, 5)))
        fixture.marker = Marker("DICT_5X5_100", 63, 30, Pose((10, 20, 30)), jaw.component_id)
        np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], (0, 20, 32))
        base.motion.offset_mm = 200
        np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], (0, 20, 32))
        jaw.motion.offset_mm = 10
        np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], (0, 20, 35))

    def test_reference_change_preserves_physical_marker_position(self):
        fixture = Fixture("Test", reference=Pose((2, 3, 4)))
        fixture.marker = Marker("DICT_5X5_100", 10, 30, Pose((10, 20, 30), (15, -23, 70)))
        expected = pose_matrix(fixture.reference) @ marker_matrix(fixture)
        fixture.reference = Pose((-12, 7, 5), (90, 10, -45))
        np.testing.assert_allclose(pose_matrix(fixture.reference) @ marker_matrix(fixture), expected, atol=1e-10)

    def test_marker_edit_converts_current_fixture_pose_to_unmoved_parent(self):
        jaw = Component("Backe", "unused.step", motion=LinearMotion("Y", 12))
        fixture = Fixture("Test", components=[jaw], reference=Pose((10, 20, 30), (0, 0, 90)))
        wanted = Pose((5, 6, 7), (10, 20, 30))
        stored = marker_pose_in_parent(fixture, wanted, jaw.component_id)
        fixture.marker = Marker("DICT_5X5_100", 0, 30, stored, jaw.component_id)
        np.testing.assert_allclose(marker_matrix(fixture), pose_matrix(wanted), atol=1e-10)

    def test_limits_and_nonfinite_values_rejected(self):
        for motion in (LinearMotion("X", 11, 0, 10), LinearMotion("Q", 0), LinearMotion("Y", float("nan")), LinearMotion("Z", 0, 1, -1), LinearMotion("X", 0, None, 10)):
            with self.assertRaises(ValueError):
                motion_matrix(motion)

    def test_three_points_define_right_handed_frame(self):
        frame = frame_from_points([(10, 20, 5), (10, 22, 5), (8, 20, 5)])
        expected = pose_matrix(Pose((10, 20, 5), (0, 0, 90)))
        np.testing.assert_allclose(pose_matrix(frame), expected, atol=1e-10)
        with self.assertRaises(ValueError):
            frame_from_points([(0, 0, 0), (1, 0, 0), (2, 0, 0)])

    def test_surface_frame_handles_side_face(self):
        transform = pose_matrix(frame_on_surface((1, 2, 3), (1, 0, 0)))
        np.testing.assert_allclose(transform[:3, 2], (1, 0, 0), atol=1e-10)
        self.assertAlmostEqual(np.linalg.det(transform[:3, :3]), 1)

    def test_reference_support_cannot_move_and_parent_cannot_disappear(self):
        base = Component("Bock", "unused.step", motion=LinearMotion())
        fixture = Fixture("Test", components=[base], reference=Pose(), reference_component_id=base.component_id)
        with self.assertRaises(LibraryError):
            validate_fixture(fixture)
        base.motion = None
        fixture.marker = Marker("DICT_5X5_100", 0, 30, Pose(), "missing")
        with self.assertRaises(LibraryError):
            validate_fixture(fixture)


if __name__ == "__main__":
    unittest.main()
