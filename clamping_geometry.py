"""Geometrie für die Spannmittelvorschau; alle Vorschaukoordinaten sind mm.

STEP wird über dessen deklarierte Einheit nach mm konvertiert. STL benötigt
eine ausdrücklich gewählte Einheit. CAD-Ursprünge bleiben erhalten: keine
Zentrierung und kein separates Ausrichten der importierten Komponenten.
"""

from dataclasses import dataclass
import hashlib
from importlib.metadata import version
import os
from pathlib import Path
import tempfile

import numpy as np
import pyvista as pv

from clamping_library import file_digest


STL_UNITS_TO_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "inch": 25.4}
SUPPORTED_SUFFIXES = {".step", ".stp", ".stl"}


@dataclass
class PreviewPart:
    path: Path
    mesh: pv.PolyData
    bounds_mm: tuple[float, ...]
    unit_description: str
    edges: pv.PolyData | None = None
    source_sha256: str | None = None
    stl_unit: str | None = None

    @property
    def dimensions_mm(self):
        return tuple(self.bounds_mm[i + 1] - self.bounds_mm[i] for i in (0, 2, 4))


def _cad_edges(shape):
    points, lines = [], []
    for edge in shape.Edges():
        if edge.Length() <= 1e-10:
            continue
        samples, _ = edge.sample(2 if edge.geomType() == "LINE" else 0.05)
        values = [v.toTuple() for v in samples]
        if len(values) < 2:
            continue
        indices = list(range(len(points), len(points) + len(values)))
        if edge.IsClosed():
            indices.append(indices[0])
        lines.extend([len(indices), *indices])
        points.extend(values)
    return pv.PolyData(np.asarray(points, dtype=float).reshape(-1, 3), lines=np.asarray(lines, dtype=np.int64))


def _valid_mesh(mesh):
    return mesh.n_points > 0 and mesh.n_cells > 0 and np.isfinite(mesh.points).all()


def load_preview_part(path, *, stl_unit=None, cache_dir=None):
    """Lädt eine Komponente in ihren gemeinsamen CAD-Koordinaten nach mm.

    Das erzeugte Mesh ist eine tessellierte Vorschau, kein Messnachweis.
    Die Quelldatei wird weder geändert noch neu gespeichert.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError(f"Geometriedatei fehlt: {path}")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError("Unterstützte Formate: STEP, STP und STL.")
    if suffix == ".stl" and stl_unit not in STL_UNITS_TO_MM:
        raise ValueError("Für STL muss die Quellmaßeinheit ausdrücklich gewählt werden.")
    stl_unit = stl_unit if suffix == ".stl" else None
    digest = file_digest(path)
    # Die Vorschau hängt auch von Einheit, Importversion und Tessellierung ab.
    cache_key = hashlib.sha256(
        f"preview-v3:{digest}:{suffix}:{stl_unit}:{version('cadquery')}:{pv.__version__}".encode()
    ).hexdigest()
    cache_path = Path(cache_dir) / f"{cache_key}.vtp" if cache_dir is not None else None
    if cache_path is not None and cache_path.exists():
        try:
            mesh = pv.read(cache_path)
            bounds = tuple(float(v) for v in mesh.field_data["source_bounds_mm"])
            edges = pv.PolyData(mesh.field_data["cad_edge_points"], lines=mesh.field_data["cad_edge_lines"])
            if str(mesh.field_data["cache_key"][0]) != cache_key or not _valid_mesh(mesh) or len(bounds) != 6 or not np.isfinite(bounds).all() or not np.isfinite(edges.points).all():
                raise ValueError("Ungültiger Vorschau-Cache.")
            description = "STEP-Dateieinheit → mm" if suffix != ".stl" else f"STL: {stl_unit} → mm"
            return PreviewPart(path, mesh, bounds, description, edges, digest, stl_unit)
        except Exception:
            # Cache ist entbehrlich: Quelle erneut importieren statt beschädigt darstellen.
            pass

    if suffix in {".step", ".stp"}:
        # Schweren CAD-Import erst bei Bedarf laden, nicht beim GUI-Aufbau.
        import cadquery as cq

        workplane = cq.importers.importStep(str(path), unit="MM")
        shapes = workplane.vals()
        if not shapes:
            raise ValueError("Die STEP-Datei enthält keine lesbare Geometrie.")
        shape = cq.Compound.makeCompound(shapes)
        vertices, triangles = shape.tessellate(0.05, 0.1)
        if not vertices or not triangles:
            raise ValueError("Für die STEP-Geometrie konnte kein Vorschau-Mesh erzeugt werden.")
        points = np.asarray([v.toTuple() for v in vertices], dtype=np.float64)
        cells = np.column_stack((np.full(len(triangles), 3), triangles))
        mesh = pv.PolyData(points, cells.ravel())
        edges = _cad_edges(shape)
        box = shape.BoundingBox()
        bounds = (box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax)
        description = "STEP-Dateieinheit → mm"
    else:
        mesh = pv.read(path).triangulate()
        mesh.points = np.asarray(mesh.points, dtype=np.float64) * STL_UNITS_TO_MM[stl_unit]
        bounds = tuple(mesh.bounds)
        description = f"STL: {stl_unit} → mm"
        edges = mesh.clean().extract_feature_edges(
            feature_angle=30, boundary_edges=True, non_manifold_edges=True,
            feature_edges=True, manifold_edges=False,
        )

    if mesh.n_points == 0 or mesh.n_cells == 0 or not np.isfinite(mesh.points).all():
        raise ValueError("Die Datei enthält keine gültige endliche Oberflächengeometrie.")
    if not np.isfinite(bounds).all():
        raise ValueError("Die Geometrie enthält ungültige Grenzen.")
    if file_digest(path) != digest:
        raise ValueError("Die Geometriedatei wurde während des Imports verändert. Bitte erneut laden.")
    if cache_path is not None:
        temporary = None
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cached = mesh.copy()
            cached.field_data["source_bounds_mm"] = np.asarray(bounds)
            cached.field_data["cache_key"] = [cache_key]
            cached.field_data["cad_edge_points"] = edges.points
            cached.field_data["cad_edge_lines"] = edges.lines
            with tempfile.NamedTemporaryFile(dir=cache_path.parent, suffix=".vtp", delete=False) as handle:
                temporary = Path(handle.name)
            cached.save(temporary)
            os.replace(temporary, cache_path)
        except (OSError, ValueError):
            pass  # Schreibgeschützter Cache verhindert keinen Geometrieimport.
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return PreviewPart(path, mesh, tuple(bounds), description, edges, digest, stl_unit)
