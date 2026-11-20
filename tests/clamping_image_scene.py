"""Synthetische Kameraszene für numerischen und nativen GUI-Test, keine Hardware."""

from pathlib import Path
import cv2
import numpy as np
import pyvista as pv

from clamping_library import Component, Fixture, LibraryStore
from clamping_transforms import Marker, Pose
import visionPipeline as pipeline


def create_scene(root, mounting_surface="support_plate", offset_mm=0.0, marker_thickness_mm=0.0):
    root = Path(root)
    source = root / "box.stl"
    pv.Box(bounds=(0, 100, 0, 80, 0, 20)).triangulate().save(source)
    item = Fixture("Synthetischer Spannbock", components=[Component("Bock", source, "mm")],
                   reference=Pose(), marker=Marker("DICT_5X5_100", 60, 40, Pose((25, 40, 65), (0, 0, 90))),
                   mounting_surface=mounting_surface, mounting_offset_mm=offset_mm, use_for_image_test=True)
    store = LibraryStore(root / "library" / "library.json")
    item.marker.thickness_mm = marker_thickness_mm
    store.load()
    store.save([item])
    # Bekannte Boardpose, unveränderte WOKS-Konstanten, hinreichend feines Raster.
    camera = np.array([[3000., 0, 1600], [0, 3000., 1300], [0, 0, 1]])
    board_t = np.array([-.045, -.12, 1.0])
    board = cv2.aruco.CharucoBoard((3, 8), .03, .0225, cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
    board_image = board.generateImage((300, 800))
    board_corners = np.array([[0, 0, 0], [.09, 0, 0], [.09, .24, 0], [0, .24, 0]])
    pixels, _ = cv2.projectPoints(board_corners, np.zeros(3), board_t, camera, None)
    mapping = cv2.getPerspectiveTransform(np.float32([[0, 0], [299, 0], [299, 799], [0, 799]]), pixels.reshape(4, 2).astype(np.float32))
    image = cv2.warpPerspective(board_image, mapping, (3200, 2600), flags=cv2.INTER_NEAREST, borderValue=255)
    theta = np.deg2rad(pipeline.WORK_ROTATION_Z_DEG)
    rotation = np.array([[-np.cos(theta), -np.sin(theta), 0], [-np.sin(theta), np.cos(theta), 0], [0, 0, -1]])
    translation = board_t + pipeline.WORK_ORIGIN_IN_CHARUCO
    wanted_marker_xy = np.linalg.solve(rotation[:2, :2], np.array([.20, -.04]) - translation[:2])
    expected = np.eye(4)
    base_z = .02 + (offset_mm / 1000 if mounting_surface == "support_plate_offset" else 0)
    expected[:3, 3] = [*(wanted_marker_xy - [.025, .04]), base_z]
    # Ground truth unabhängig von der Laufzeit-Posenrückrechnung.
    marker_in_fixture = np.array([[0, -1, 0, .025], [1, 0, 0, .04], [0, 0, 1, .065 + marker_thickness_mm / 1000], [0, 0, 0, 1]])
    corners = np.array([[-.02, .02, 0, 1], [.02, .02, 0, 1], [.02, -.02, 0, 1], [-.02, -.02, 0, 1]])
    corners = (expected @ marker_in_fixture @ corners.T).T[:, :3]
    camera_rvec, _ = cv2.Rodrigues(rotation)
    pixels, _ = cv2.projectPoints(corners, camera_rvec, translation, camera, None)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    texture = cv2.aruco.generateImageMarker(dictionary, 60, 240)
    mapping = cv2.getPerspectiveTransform(np.float32([[0, 0], [239, 0], [239, 239], [0, 239]]), pixels.reshape(4, 2).astype(np.float32))
    rendered = cv2.warpPerspective(texture, mapping, (3200, 2600), flags=cv2.INTER_NEAREST, borderValue=255)
    image = cv2.cvtColor(np.minimum(image, rendered), cv2.COLOR_GRAY2BGR)
    calibration = root / "camera.npz"
    np.savez(calibration, camera_matrix=camera, dist_coeffs=np.zeros(5), resolution=["3200x2600"])
    info = {"resolution_width": 3200, "resolution_height": 2600}
    return image, info, calibration, store.path, expected
