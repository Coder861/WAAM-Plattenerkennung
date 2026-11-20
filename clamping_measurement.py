"""Abstände in gemeinsamen CAD-Koordinaten/mm und Qt→VTK-Bildkoordinaten."""

import numpy as np


def point_distance(start, end):
    start, end = np.asarray(start, dtype=float), np.asarray(end, dtype=float)
    if start.shape != (3,) or end.shape != (3,) or not np.isfinite([start, end]).all():
        raise ValueError("Eine Messung benötigt zwei endliche 3D-Punkte.")
    delta = end - start
    return float(np.linalg.norm(delta)), tuple(float(value) for value in delta)


def qt_to_vtk_position(x, y, widget_size, render_size):
    """Qt: logische Pixel, Ursprung oben links; VTK: Renderpixel, unten links.

    Tatsächliche Größen verwenden, damit Windows-Anzeigeskalierung/HiDPI den
    Messstrahl nicht verschiebt. Dies verändert keine CAD-Messkoordinaten.
    """
    width, height = widget_size
    render_width, render_height = render_size
    if min(width, height, render_width, render_height) <= 0:
        raise ValueError("Ungültige Größe der 3D-Ansicht.")
    if not 0 <= x < width or not 0 <= y < height:
        raise ValueError("Messklick außerhalb der 3D-Ansicht.")
    return int(x * render_width / width), render_height - 1 - int(y * render_height / height)
