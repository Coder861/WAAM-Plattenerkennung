"""Validierung und echte ArUco-Textur mit bereits vorhandenem OpenCV."""

import math

import cv2


DICTIONARIES = sorted(name for name in dir(cv2.aruco) if name.startswith("DICT_") and isinstance(getattr(cv2.aruco, name), int))


def dictionary_size(name):
    if name not in DICTIONARIES:
        raise ValueError("Ein verfügbares ArUco-Dictionary auswählen.")
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, name)).bytesList.shape[0]


def validate_marker(marker):
    size = dictionary_size(marker.dictionary)
    if type(marker.marker_id) is not int or not 0 <= marker.marker_id < size:
        raise ValueError(f"Marker-ID muss zwischen 0 und {size - 1} liegen.")
    if isinstance(marker.width_mm, bool) or not isinstance(marker.width_mm, (int, float)) or not math.isfinite(marker.width_mm) or marker.width_mm <= 0:
        raise ValueError("Die reale Markerbreite muss positiv und in mm angegeben sein.")
    if isinstance(marker.thickness_mm, bool) or not isinstance(marker.thickness_mm, (int, float)) or not math.isfinite(marker.thickness_mm) or marker.thickness_mm < 0:
        raise ValueError("Die Marker-/Trägerdicke muss eine endliche, nicht negative Zahl in mm sein.")


def marker_image(marker):
    validate_marker(marker)
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, marker.dictionary))
    return cv2.aruco.generateImageMarker(dictionary, marker.marker_id, 256)
