"""Schritt 6a: Bibliotheksmarker auf bekannten horizontalen Ebenen, ohne CAD-Ausgabe.

Alle Laufzeitpunkte/Translationen sind Meter. Editor-/CAD-mm werden genau
einmal beim Aufbau der Definition bzw. der Modelllinien konvertiert.
Keine Alt-Lookups, Maskierung oder freie 6D-Pose; Backenwege sind manuell.
"""

from dataclasses import dataclass
import math
from pathlib import Path
import uuid

import cv2
import numpy as np

from clamping_library import LibraryStore, file_digest, validate_fixture
from clamping_mounting import MOUNTING_SURFACES, mounting_z_mm, validate_image_test_fixture
from clamping_transforms import component_matrix, marker_matrix


@dataclass
class ImageTestDefinition:
    fixture: object
    marker_in_fixture_m: np.ndarray
    base_z_m: float
    marker_z_m: float


def compile_definitions(fixtures, thickness_mm):
    definitions, inactive = {}, []
    for fixture in fixtures:
        if not fixture.use_for_image_test:
            inactive.append(fixture.name)
            continue
        try:
            validate_fixture(fixture)
            validate_image_test_fixture(fixture)
            base = mounting_z_mm(fixture, thickness_mm) / 1000.0
        except ValueError as exc:
            raise ValueError(f"{fixture.name}: {exc}") from exc
        key = (fixture.marker.dictionary, fixture.marker.marker_id)
        if key in definitions:
            raise ValueError(f"Mehrdeutige aktive Zuordnung {key}: {definitions[key].fixture.name} / {fixture.name}.")
        transform = marker_matrix(fixture).copy()
        transform[:3, 3] /= 1000.0
        definitions[key] = ImageTestDefinition(fixture, transform, base, base + float(transform[2, 3]))
    return definitions, inactive


def load_definitions(path, thickness_mm):
    store = LibraryStore(path)
    definitions, inactive = compile_definitions(store.load(), thickness_mm)
    if not definitions:
        raise ValueError("Keine Spannmittel für den Bildtest aktiv. Im Editor unter ‚Auflage & Ursprung‘ den Montagebezug wählen, ‚Für den Bildtest verwenden‘ übernehmen und die Bibliothek speichern.")
    for definition in definitions.values():
        for component in definition.fixture.components:
            if not Path(component.path).is_file() or file_digest(component.path) != component.source_sha256:
                raise ValueError(f"{definition.fixture.name}: Geometriedatei fehlt oder stimmt nicht mit der gespeicherten Prüfsumme überein: {component.name}.")
    return definitions, inactive, store.expected_digest


def instance_from_corners(definition, corners_px, inverse_homography):
    """Bild→W-XY auf z_marker; T_W_from_F unter bekannter flacher Montage.

    P0→P1 ist Marker-+X; Mittelpunkt erst NACH Rückprojektion bilden.
    T_W_from_F = T_W_from_M @ inverse(T_F_from_M), hier als ebene
    Platzierung mit bekanntem Auflage-Z ausgewertet. Keine 180°-Alt-Korrektur.
    """
    corners = np.asarray(corners_px, dtype=float).reshape(4, 2)
    if not np.isfinite(corners).all():
        raise ValueError("Nicht endliche Markerecken.")
    homogeneous = (np.asarray(inverse_homography) @ np.column_stack([corners, np.ones(4)]).T).T
    if not np.isfinite(homogeneous).all() or np.any(np.abs(homogeneous[:, 2]) < 1e-12):
        raise ValueError("Markerecken lassen sich nicht auf die vorgegebene Ebene zurückrechnen.")
    xy = homogeneous[:, :2] / homogeneous[:, 2, None]
    direction = xy[1] - xy[0]
    if np.linalg.norm(direction) < 1e-12:
        raise ValueError("Markerkante besitzt keine gültige Länge.")
    marker_angle = math.atan2(direction[1], direction[0])
    mount = definition.marker_in_fixture_m
    fixture_angle = marker_angle - math.atan2(mount[1, 0], mount[0, 0])
    ca, sa = math.cos(fixture_angle), math.sin(fixture_angle)
    transform = np.array([[ca, -sa, 0, 0], [sa, ca, 0, 0], [0, 0, 1, definition.base_z_m], [0, 0, 0, 1]], dtype=float)
    center = xy.mean(axis=0)
    transform[:2, 3] = center - (transform[:3, :3] @ mount[:3, 3])[:2]
    marker_pose = transform @ mount
    sides = np.linalg.norm(np.roll(xy, -1, axis=0) - xy, axis=1)
    fixture = definition.fixture
    return {
        "instance_id": uuid.uuid4().hex, "type_id": fixture.type_id, "name": fixture.name,
        "dictionary": fixture.marker.dictionary, "aruco_id": fixture.marker.marker_id,
        "marker_center_woks_m": marker_pose[:3, 3].tolist(),
        "marker_z_woks_m": definition.marker_z_m,
        "mounting_surface": fixture.mounting_surface,
        "mounting_offset_mm": fixture.mounting_offset_mm if fixture.mounting_surface == "support_plate_offset" else 0.0,
        "marker_angle_z_deg": float(np.rad2deg(marker_angle)),
        "fixture_angle_z_deg": float(np.rad2deg(math.atan2(sa, ca))),
        "T_woks_from_fixture_m": transform.tolist(),
        "marker_width_expected_mm": fixture.marker.width_mm,
        "marker_thickness_mm": fixture.marker.thickness_mm,
        "marker_width_observed_mm": float(sides.mean() * 1000),
        "marker_side_lengths_mm": (sides * 1000).tolist(),
        "component_offsets_mm": {component.component_id: component.motion.offset_mm if component.motion else 0.0 for component in fixture.components},
        "component_settings": [{"name": component.name, "axis": component.motion.axis, "offset_mm": component.motion.offset_mm}
                               for component in fixture.components if component.motion is not None],
        "corners_px": corners.tolist(),
    }


def detect_library_markers(frame, definitions, homography_for_z):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    corners, ids, _ = cv2.aruco.detectMarkers(frame, dictionary, parameters=cv2.aruco.DetectorParameters())
    instances, unknown, rejected, matrices = [], set(), [], {}
    if ids is None:
        return instances, [], rejected
    for marker_corners, marker_id in zip(corners, ids.flatten()):
        key = ("DICT_5X5_100", int(marker_id))
        definition = definitions.get(key)
        if definition is None:
            unknown.add(int(marker_id))
            continue
        z = definition.marker_z_m
        if z not in matrices:
            _, matrices[z] = homography_for_z(z)
        try:
            instances.append(instance_from_corners(definition, marker_corners, matrices[z]))
        except ValueError as exc:
            rejected.append(f"ID {marker_id}: {exc}")
    return instances, sorted(unknown), rejected


def camera_projection(homography_for_z):
    """P = K[R|t] aus EXISTIERENDEN, gleich skalierten H(z) aufbauen.

    getWorkPlaneHomography liefert unnormalisiert K[r1,r2,t+z*r3].
    Daher P = [H(0).col0, H(0).col1, H(1).col2-H(0).col2, H(0).col2].
    Nur dessen unverändert skalierte Matrizen verwenden, keine gefitteten H.
    """
    h0, _ = homography_for_z(0.0)
    h1, _ = homography_for_z(1.0)
    return np.column_stack([h0[:, 0], h0[:, 1], h1[:, 2] - h0[:, 2], h0[:, 2]])


def model_lines_in_fixture_m(fixture, cache_dir):
    # Keine Qt-Abhängigkeit. Teurer Import erfolgt im Hintergrund und nur für
    # tatsächlich erkannte Typen. Derselbe geprüfte Importcache wie im Editor.
    from clamping_geometry import load_preview_part

    segments = []
    for component in fixture.components:
        part = load_preview_part(component.path, stl_unit=component.stl_unit, cache_dir=cache_dir)
        if part.source_sha256 != component.source_sha256:
            raise ValueError(f"Geometrie wurde während des Bildtests verändert: {component.name}.")
        edges = part.edges
        if edges is None or not edges.n_cells:
            continue
        points = np.asarray(edges.points, dtype=float)
        transform = component_matrix(fixture, component)
        # CAD-mm → F-mm → F-m; Drehmatrix bleibt dimensionslos.
        points = (points @ transform[:3, :3].T + transform[:3, 3]) / 1000.0
        lines, cursor = np.asarray(edges.lines), 0
        while cursor < len(lines):
            count = int(lines[cursor])
            indices = lines[cursor + 1:cursor + 1 + count]
            for a, b in zip(indices[:-1], indices[1:]):
                segments.append([points[a], points[b]])
            cursor += count + 1
    return np.asarray(segments, dtype=float).reshape(-1, 2, 3)


def project_segments(segments, transform, projection, image_shape):
    """Perspektivische Linien, vor der Kamera, auf Bildgrenzen geklippt."""
    points = segments.reshape(-1, 3) @ transform[:3, :3].T + transform[:3, 3]
    projected = (np.column_stack([points, np.ones(len(points))]) @ projection.T).reshape(-1, 2, 3)
    visible = np.isfinite(projected).all(axis=(1, 2)) & (projected[:, :, 2] > 1e-9).all(axis=1)
    projected = projected[visible]
    xy = projected[:, :, :2] / projected[:, :, 2, None]
    height, width = image_shape[:2]
    result = []
    for line in xy:
        # clipLine erwartet int32; extrem ferne Projektionen nicht überlaufen.
        if np.max(np.abs(line)) > 1e8:
            continue
        a, b = np.rint(line).astype(int)
        accepted, a, b = cv2.clipLine((0, 0, width, height), tuple(a), tuple(b))
        if accepted:
            result.append(np.asarray([a, b], dtype=np.int32))
    return result


def draw_model_overlay(frame, instances, definitions, projection, cache_dir):
    output = frame.copy()
    prepared = {}
    for index, instance in enumerate(instances):
        key = (instance["dictionary"], instance["aruco_id"])
        definition = definitions[key]
        if key not in prepared:
            prepared[key] = model_lines_in_fixture_m(definition.fixture, cache_dir)
        color = (50, 210, 255) if index % 2 == 0 else (255, 180, 80)
        lines = project_segments(prepared[key], np.asarray(instance["T_woks_from_fixture_m"]), projection, frame.shape)
        if lines:
            cv2.polylines(output, lines, False, color, 2, cv2.LINE_AA)
        axes = np.zeros((3, 2, 3))
        axes[:, 1] = np.eye(3) * .03
        for axis, axis_color in zip(axes, ((70, 70, 240), (70, 220, 70), (240, 130, 70))):
            projected_axis = project_segments(axis[None], np.asarray(instance["T_woks_from_fixture_m"]), projection, frame.shape)
            if projected_axis:
                a, b = projected_axis[0]
                cv2.arrowedLine(output, tuple(a), tuple(b), axis_color, 2, cv2.LINE_AA, tipLength=.15)
        corners = np.rint(instance["corners_px"]).astype(np.int32)
        cv2.polylines(output, [corners], True, (70, 230, 70), 2, cv2.LINE_AA)
        x, y = corners[0]
        label = f"#{index + 1} ID {instance['aruco_id']} zM={instance['marker_z_woks_m'] * 1000:.1f}mm"
        cv2.putText(output, label, (max(0, int(x)), max(18, int(y) - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
    return output


def result_text(instances, inactive, unknown, rejected, library_digest):
    lines = ["BIBLIOTHEK: BILDTEST (keine CAD-/Automatik-Ausgabe)", f"Definitionsstand SHA-256: {library_digest}",
             "Alle Bildbereiche geprüft; kein bisheriger Platten-Bildfilter.",
             "Z ist aus der Montage vorgegeben; nur XY und Drehung um Z werden bestimmt.",
             "Waagerechte Marker sind eine Vorgabe; tatsächliche Kippwinkel werden nicht bestimmt.",
             "Backenstellungen sind gespeichert/manuell, nicht aus dem Bild gemessen.",
             "Modellkonturen gelb/blau; Spannmittelachsen X rot, Y grün, Z blau (Anzeigelänge 30 mm).", ""]
    for index, instance in enumerate(instances, 1):
        marker_mm = np.asarray(instance["marker_center_woks_m"]) * 1000
        fixture_mm = np.asarray(instance["T_woks_from_fixture_m"])[:3, 3] * 1000
        lines.extend([f"#{index} {instance['name']} | ID {instance['aruco_id']}",
                      f"  Auflage: {MOUNTING_SURFACES[instance['mounting_surface']]}" + (f" ({instance['mounting_offset_mm']:+.3f} mm)" if instance["mounting_surface"] == "support_plate_offset" else ""),
                      "  Markermitte WOKS [mm]: " + ", ".join(f"{v:.3f}" for v in marker_mm),
                      "  Spannmittelursprung WOKS [mm]: " + ", ".join(f"{v:.3f}" for v in fixture_mm),
                      f"  Markerwinkel: {instance['marker_angle_z_deg']:.3f}° | Spannmittelwinkel: {instance['fixture_angle_z_deg']:.3f}°",
                      f"  Marker-/Trägerdicke: {instance['marker_thickness_mm']:.3f} mm (in Markerhöhe enthalten)",
                      f"  Markerbreite Soll: {instance['marker_width_expected_mm']:.3f} mm | rückgerechnet: {instance['marker_width_observed_mm']:.3f} mm",
                      "  Rückgerechnete Kantenlängen [mm]: " + ", ".join(f"{v:.3f}" for v in instance["marker_side_lengths_mm"]),
                      "  Die Breitenabweichung ist ein Prüfhinweis, kein Genauigkeitsnachweis."])
        for setting in instance["component_settings"]:
            lines.append(f"  Gespeicherte Stellung: {setting['name']} | CAD-{setting['axis']} = {setting['offset_mm']:.3f} mm")
        lines.append("")
    if not instances:
        lines.append("Keine aktiven Bibliotheksmarker erkannt.")
    if inactive:
        lines.append("Nicht für den Bildtest aktiv: " + ", ".join(inactive))
    if unknown:
        lines.append("Erkannte IDs ohne aktive Definition: " + ", ".join(map(str, unknown)))
    lines.extend(rejected)
    return "\n".join(lines)
