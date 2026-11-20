"""Montagebezug für den Bildtest; Editor mm, WOKS-Z aus benannter Auflage.

Keine gemessene Backenstellung und keine freie 3D-Pose. F-XY liegt auf der
Auflage, F-+Z zeigt nach oben; die bedruckte Markerfläche muss parallel sein.
"""

import math
import numpy as np

from clamping_transforms import marker_matrix
from workcell_geometry import SUPPORT_PLATE_TOP_Z_WOKS_MM


MOUNTING_SURFACES = {
    "support_plate": "Direkt auf der Spannplatte",
    "substrate": "Auf der Substratoberseite",
    "support_plate_offset": "Offset von Spannplatte",
}


def substrate_mm(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("Die Substratdicke muss eine endliche, nicht negative Zahl in mm sein.")
    return float(value)


def validate_mounting_offset(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("Der Auflage-Offset muss eine endliche Zahl in mm sein.")
    return float(value)


def mounting_z_mm(fixture, thickness_mm):
    thickness_mm = substrate_mm(thickness_mm)
    if fixture.mounting_surface not in MOUNTING_SURFACES:
        raise ValueError("Zuerst die Auflage für den Bildtest festlegen.")
    offset = validate_mounting_offset(fixture.mounting_offset_mm)
    if fixture.mounting_surface == "substrate":
        return SUPPORT_PLATE_TOP_Z_WOKS_MM + thickness_mm
    if fixture.mounting_surface == "support_plate_offset":
        return SUPPORT_PLATE_TOP_Z_WOKS_MM + offset
    return SUPPORT_PLATE_TOP_Z_WOKS_MM


def validate_image_test_fixture(fixture):
    """Prüft nur unterstützte Konfiguration, nicht deren reale Messgenauigkeit."""
    if fixture.reference is None:
        raise ValueError("Zuerst Auflage & Ursprung festlegen.")
    if fixture.marker is None or not fixture.components:
        raise ValueError("Marker und mindestens eine Geometriekomponente werden benötigt.")
    if fixture.mounting_surface not in MOUNTING_SURFACES:
        raise ValueError("Auflage auf Spannplatte, Substrat oder mit Offset auswählen.")
    validate_mounting_offset(fixture.mounting_offset_mm)
    if fixture.marker.dictionary != "DICT_5X5_100":
        raise ValueError("Der erste Bildtest unterstützt ausschließlich DICT_5X5_100.")
    transform = marker_matrix(fixture)
    if not np.allclose(transform[:3, 2], [0, 0, 1], rtol=0, atol=1e-7):
        raise ValueError("Der Bildtest benötigt eine waagerechte Markerfläche mit +Z nach oben; geneigte/umgedrehte Marker sind nicht unterstützt.")
    if transform[2, 3] < 0:
        raise ValueError("Der Marker liegt unterhalb der gewählten Kontaktfläche. Auflagebezug prüfen.")


def marker_height_data(fixture):
    """Abgeleitete Anzeige, keine zweite editierbare Quelle der Markerhöhe.

    Bei Substratauflage ist das absolute Z erst mit der Aufnahmedicke bekannt.
    Laufzeit rechnet stets neu aus Markerpose und Montagebezug.
    """
    if fixture.reference is None or fixture.marker is None:
        return None
    height = float(marker_matrix(fixture)[2, 3])
    absolute = None
    if fixture.mounting_surface in ("support_plate", "support_plate_offset"):
        absolute = mounting_z_mm(fixture, 0) + height
    return {
        "above_contact_mm": height,
        "marker_thickness_mm": fixture.marker.thickness_mm,
        "support_plate_top_z_woks_mm": SUPPORT_PLATE_TOP_Z_WOKS_MM,
        "marker_center_z_woks_mm": absolute,
        "mounting_offset_mm": validate_mounting_offset(fixture.mounting_offset_mm) if fixture.mounting_surface == "support_plate_offset" else 0.0,
        "requires_substrate_thickness": fixture.mounting_surface == "substrate",
    }
