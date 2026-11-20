"""Koordinaten des Editors in mm; Spaltenvektoren, aktive Rotation Rz @ Ry @ Rx.

G: unveränderte gemeinsame CAD-Quellkoordinaten. F: vom Benutzer definierter
Auflage-/Spannmittelbezug. M: Markermitte, +X rechts, +Y oben, +Z aus der
bedruckten Fläche. T_Ziel_from_Quelle bildet Quelle nach Ziel ab.
Die Komponentenbewegung ist eine Translation entlang einer festen G-Achse.
Keine dieser Transformationen legt bereits die Lage im WOKS fest.
"""

from dataclasses import dataclass
import math

import numpy as np


@dataclass
class Pose:
    position_mm: tuple = (0.0, 0.0, 0.0)
    rotation_deg: tuple = (0.0, 0.0, 0.0)


@dataclass
class LinearMotion:
    axis: str = "X"
    offset_mm: float = 0.0
    minimum_mm: float | None = None
    maximum_mm: float | None = None


@dataclass
class Marker:
    dictionary: str
    marker_id: int
    width_mm: float
    pose_in_parent: Pose
    parent_component_id: str | None = None
    thickness_mm: float = 0.0


def finite_vector(value):
    raw = np.asarray(value)
    if raw.shape != (3,) or raw.dtype.kind not in "iuf":
        raise ValueError("Koordinaten und Winkel müssen numerisch sein.")
    array = np.asarray(value, dtype=float)
    if array.shape != (3,) or not np.isfinite(array).all():
        raise ValueError("Es werden drei endliche Koordinaten benötigt.")
    return array


def pose_matrix(pose):
    """T_parent_from_local, Translation in mm, Eulerwinkel in Grad."""
    position = finite_vector(pose.position_mm)
    x, y, z = np.deg2rad(finite_vector(pose.rotation_deg))
    cx, cy, cz, sx, sy, sz = math.cos(x), math.cos(y), math.cos(z), math.sin(x), math.sin(y), math.sin(z)
    result = np.eye(4)
    result[:3, :3] = np.array([
        [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx],
        [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx],
        [-sy, cy * sx, cy * cx],
    ])
    result[:3, 3] = position
    return result


def matrix_pose(matrix):
    matrix = np.asarray(matrix, dtype=float)
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError("Ungültige Transformationsmatrix.")
    r = matrix[:3, :3]
    if not np.allclose(r.T @ r, np.eye(3), atol=1e-8) or not np.isclose(np.linalg.det(r), 1) or not np.allclose(matrix[3], [0, 0, 0, 1]):
        raise ValueError("Die Transformation muss eine starre, rechtshändige Bewegung sein.")
    y = math.atan2(-r[2, 0], math.hypot(r[0, 0], r[1, 0]))
    if abs(math.cos(y)) > 1e-8:
        x, z = math.atan2(r[2, 1], r[2, 2]), math.atan2(r[1, 0], r[0, 0])
    else:
        x, z = math.atan2(-r[1, 2], r[1, 1]), 0.0
    return Pose(tuple(float(v) for v in matrix[:3, 3]), tuple(float(v) for v in np.rad2deg([x, y, z])))


def motion_matrix(motion):
    result = np.eye(4)
    if motion is None:
        return result
    if motion.axis not in ("X", "Y", "Z") or isinstance(motion.offset_mm, bool) or not isinstance(motion.offset_mm, (int, float)) or not math.isfinite(motion.offset_mm):
        raise ValueError("Ungültige Verschiebeachse oder Wegangabe.")
    lower, upper = motion.minimum_mm, motion.maximum_mm
    if (lower is None) != (upper is None):
        raise ValueError("Weggrenzen müssen gemeinsam angegeben werden.")
    if lower is not None:
        if not math.isfinite(lower) or not math.isfinite(upper) or lower > upper or not lower <= motion.offset_mm <= upper:
            raise ValueError("Der Weg muss innerhalb der gültigen Min-/Max-Grenzen liegen.")
    result["XYZ".index(motion.axis), 3] = motion.offset_mm
    return result


def fixture_from_cad(fixture):
    return np.linalg.inv(pose_matrix(fixture.reference or Pose()))


def component_matrix(fixture, component):
    """T_F_from_component = T_F_from_G @ translation_G(q)."""
    return fixture_from_cad(fixture) @ motion_matrix(component.motion)


def marker_parent_matrix(fixture, parent_component_id):
    if parent_component_id is None:
        return np.eye(4)
    component = next((c for c in fixture.components if c.component_id == parent_component_id), None)
    if component is None:
        raise ValueError("Die Marker-Trägerkomponente fehlt.")
    return motion_matrix(component.motion)


def marker_base_matrix(fixture):
    """T_F_from_B; B = Mitte der unteren Trägerfläche, +Z zur Druckfläche."""
    marker = fixture.marker
    return fixture_from_cad(fixture) @ marker_parent_matrix(fixture, marker.parent_component_id) @ pose_matrix(marker.pose_in_parent)


def marker_matrix(fixture):
    """T_F_from_M der bedruckten Fläche = T_F_from_B @ T_B_from_M (mm).

    Die Trägerdicke wirkt entlang der lokalen Normale, nicht pauschal in F-Z.
    Altdefinitionen besitzen Dicke 0 und behalten damit ihre bisherige Pose.
    """
    result = marker_base_matrix(fixture)
    result[:3, 3] += result[:3, 2] * fixture.marker.thickness_mm
    return result


def marker_pose_in_parent(fixture, pose_in_fixture, parent_component_id):
    return matrix_pose(np.linalg.inv(marker_parent_matrix(fixture, parent_component_id)) @ pose_matrix(fixture.reference or Pose()) @ pose_matrix(pose_in_fixture))


def frame_from_points(points):
    """Drei Auflagepunkte in G: P1 Ursprung, P1→P2 +X, Kreuzprodukt bestimmt +Z."""
    a, b, c = [finite_vector(point) for point in points]
    x, other = b - a, c - a
    scale = max(np.linalg.norm(x), np.linalg.norm(other))
    if scale == 0 or np.linalg.norm(x) <= scale * 1e-10:
        raise ValueError("Auflagepunkte müssen verschieden sein.")
    x = x / np.linalg.norm(x)
    z = np.cross(x, other)
    if np.linalg.norm(z) <= scale * 1e-10:
        raise ValueError("Die Auflagepunkte dürfen nicht auf einer Geraden liegen.")
    z = z / np.linalg.norm(z)
    result = np.eye(4)
    result[:3, :3] = np.column_stack([x, np.cross(z, x), z])
    result[:3, 3] = a
    return matrix_pose(result)


def frame_on_surface(point, normal):
    """Marker-Z aus der Oberfläche; X ist projiziertes F-X (ersatzweise F-Y)."""
    z = finite_vector(normal)
    if np.linalg.norm(z) <= 1e-10:
        raise ValueError("Keine gültige Flächennormale.")
    z = z / np.linalg.norm(z)
    hint = np.array([1, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1, 0])
    x = hint - z * np.dot(z, hint)
    x /= np.linalg.norm(x)
    result = np.eye(4)
    result[:3, :3] = np.column_stack([x, np.cross(z, x), z])
    result[:3, 3] = finite_vector(point)
    return matrix_pose(result)
