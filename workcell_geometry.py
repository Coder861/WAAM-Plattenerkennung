"""Gemeinsamer Höhenbezug des aktuell hinterlegten Zellenaufbaus.

Übernommen aus dem bisherigen visionPipeline.SPANNPLATTE_HEIGHT = 0.020 m:
Die Oberseite der permanenten Spannplatte liegt im bestehenden WOKS-Modell
bei Z = 20 mm. Im bisherigen Aufbau entspricht dieser Wert der Plattendicke.
Das ist ein bestehender Modellwert, kein neuer Nachweis der realen Höhe.

F bezeichnet die untere Kontaktfläche des Spannmittels, lokal F-Z = 0.
Bei DIREKTER Montage auf der horizontalen Spannplattenoberseite und F-+Z
nach oben ergibt sich die WOKS-Z-Koordinate durch einmalige Addition.
Substrat, Zwischenplatten oder andere Auflagen sind hier nicht enthalten.
Quell-CAD, lokale Markerpose und Board-WOKS-Kalibrierung bleiben unverändert.
"""

import math


SUPPORT_PLATE_TOP_Z_WOKS_MM = 20.0
SUPPORT_PLATE_TOP_Z_WOKS_M = SUPPORT_PLATE_TOP_Z_WOKS_MM / 1000.0


def marker_z_on_support_plate_mm(height_above_contact_mm):
    """Markermitte im WOKS für direkte Montage; Eingang/Ausgang in mm."""
    if isinstance(height_above_contact_mm, bool) or not isinstance(height_above_contact_mm, (int, float)) or not math.isfinite(height_above_contact_mm):
        raise ValueError("Die Markerhöhe über der Kontaktfläche muss endlich und in mm angegeben sein.")
    return SUPPORT_PLATE_TOP_Z_WOKS_MM + height_above_contact_mm
