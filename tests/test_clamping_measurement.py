import unittest

from clamping_measurement import point_distance, qt_to_vtk_position


class MeasurementTests(unittest.TestCase):
    def test_known_spatial_distance_and_signed_components(self):
        distance, delta = point_distance((10, -20, 30), (13, -24, 42))
        self.assertEqual(distance, 13)
        self.assertEqual(delta, (3, -4, 12))

    def test_translation_does_not_change_distance(self):
        self.assertEqual(point_distance((0, 0, 0), (3, 4, 0))[0], point_distance((100, 200, 300), (103, 204, 300))[0])

    def test_invalid_points_are_rejected(self):
        for point in ((1, 2), (float("nan"), 0, 0), (0, float("inf"), 0)):
            with self.assertRaises(ValueError):
                point_distance(point, (0, 0, 0))

    def test_hidpi_and_vertical_origin(self):
        self.assertEqual(qt_to_vtk_position(0, 0, (800, 600), (800, 600)), (0, 599))
        self.assertEqual(qt_to_vtk_position(400, 300, (800, 600), (1200, 900)), (600, 449))
        self.assertEqual(qt_to_vtk_position(400, 300, (800, 600), (1600, 1200)), (800, 599))
        with self.assertRaises(ValueError):
            qt_to_vtk_position(800, 600, (800, 600), (1600, 1200))


if __name__ == "__main__":
    unittest.main()
