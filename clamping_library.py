"""Versionierte Spannmittelbibliothek ohne GUI-/CAD-Laufzeitabhängigkeiten.

Typen enthalten mehrere Komponenten im gemeinsamen CAD-System (mm).
Originaldateien werden als unveränderliche, nach Inhalt benannte Assets kopiert.
Montage- und Bildtestangaben sind optional; alte Definitionen bleiben Entwürfe.
"""

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import uuid

from clamping_transforms import LinearMotion, Marker, Pose, motion_matrix, pose_matrix
from clamping_mounting import MOUNTING_SURFACES, marker_height_data, validate_mounting_offset


SCHEMA_VERSION = 5


def new_id():
    return uuid.uuid4().hex


def file_digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@dataclass
class Component:
    name: str
    path: Path
    stl_unit: str | None = None
    source_sha256: str | None = None
    component_id: str = field(default_factory=new_id)
    motion: LinearMotion | None = None
    parent_component_id: str | None = None  # Organisatorisch; keine vererbte CAD-Bewegung.


@dataclass
class Fixture:
    name: str
    notes: str = ""
    components: list[Component] = field(default_factory=list)
    type_id: str = field(default_factory=new_id)
    reference: Pose | None = None
    reference_component_id: str | None = None
    marker: Marker | None = None
    mounting_surface: str | None = None
    use_for_image_test: bool = False
    mounting_offset_mm: float = 0.0

    def duplicate(self):
        result = deepcopy(self)
        result.type_id = new_id()
        result.name += " (Kopie)"
        result.use_for_image_test = False
        remap = {}
        for component in result.components:
            old_id = component.component_id
            component.component_id = new_id()
            remap[old_id] = component.component_id
        for component in result.components:
            if component.parent_component_id:
                component.parent_component_id = remap[component.parent_component_id]
        if result.reference_component_id:
            result.reference_component_id = remap[result.reference_component_id]
        if result.marker and result.marker.parent_component_id:
            result.marker.parent_component_id = remap[result.marker.parent_component_id]
        return result


class LibraryError(ValueError):
    pass


class LibraryConflictError(LibraryError):
    pass


def _identifier(value):
    if not isinstance(value, str) or len(value) != 32 or any(c not in "0123456789abcdef" for c in value):
        raise LibraryError("Ungültige interne Typ-/Komponentenkennung.")
    return value


def _text(value, label, *, required=False):
    if not isinstance(value, str) or (required and not value.strip()):
        raise LibraryError(f"{label} muss ein gültiger Text sein.")
    return value


def _pose(data):
    if data is None:
        return None
    result = Pose(tuple(data["position_mm"]), tuple(data["rotation_deg"]))
    pose_matrix(result)
    return result


def _motion(data):
    if data is None:
        return None
    result = LinearMotion(data["axis"], data["offset_mm"], data.get("minimum_mm"), data.get("maximum_mm"))
    motion_matrix(result)
    return result


def _pose_data(pose):
    return None if pose is None else {"position_mm": list(pose.position_mm), "rotation_deg": list(pose.rotation_deg)}


def validate_fixture(fixture):
    validate_mounting_offset(fixture.mounting_offset_mm)
    if fixture.mounting_surface is not None and fixture.mounting_surface not in MOUNTING_SURFACES:
        raise LibraryError("Unbekannter Montagebezug.")
    if type(fixture.use_for_image_test) is not bool:
        raise LibraryError("Bildtest-Aktivierung muss boolesch sein.")
    ids = {c.component_id for c in fixture.components}
    if len(ids) != len(fixture.components):
        raise LibraryError("Doppelte Komponentenkennung.")
    parents = {c.component_id: c.parent_component_id for c in fixture.components}
    for component in fixture.components:
        seen = {component.component_id}
        parent = component.parent_component_id
        while parent is not None:
            if parent not in ids:
                raise LibraryError("Die übergeordnete Komponente fehlt.")
            if parent in seen:
                raise LibraryError("Die Komponentenhierarchie darf keinen Kreis enthalten.")
            seen.add(parent)
            parent = parents[parent]
    if fixture.reference is not None:
        pose_matrix(fixture.reference)
    if fixture.reference_component_id is not None:
        if fixture.reference is None or fixture.reference_component_id not in ids:
            raise LibraryError("Die Auflage-Trägerkomponente fehlt.")
    for component in fixture.components:
        motion_matrix(component.motion)
        if component.component_id == fixture.reference_component_id and component.motion is not None:
            raise LibraryError("Die gewählte Auflagekomponente muss fest bleiben.")
    if fixture.marker is not None:
        from clamping_markers import validate_marker
        validate_marker(fixture.marker)
        if fixture.marker.pose_in_parent is None:
            raise LibraryError("Die Markerpose fehlt.")
        pose_matrix(fixture.marker.pose_in_parent)
        if fixture.marker.parent_component_id is not None and fixture.marker.parent_component_id not in ids:
            raise LibraryError("Die Marker-Trägerkomponente fehlt.")


class LibraryStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.root = self.path.parent
        self.expected_digest = None

    def _asset_path(self, relative):
        if not isinstance(relative, str) or "\\" in relative:
            raise LibraryError("Ungültiger Geometriepfad.")
        posix = PurePosixPath(relative)
        if posix.is_absolute() or ".." in posix.parts or not posix.parts or posix.parts[0] != "geometries":
            raise LibraryError("Geometriepfad muss innerhalb der Bibliothek liegen.")
        result = (self.root / relative).resolve()
        if not result.is_relative_to(self.root) or result.suffix.lower() not in {".step", ".stp", ".stl"}:
            raise LibraryError("Ungültige Geometrie außerhalb der Bibliothek.")
        return result

    def load(self):
        if not self.path.exists():
            self.expected_digest = None
            return []
        raw = self.path.read_bytes()
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] not in (1, 2, 3, 4, SCHEMA_VERSION):
                raise LibraryError("Nicht unterstützte Bibliotheksversion.")
            if data.get("unit") != "mm" or not isinstance(data.get("fixtures"), list):
                raise LibraryError("Bibliothek benötigt die Einheit mm und eine Spannmittelliste.")
            if data["schema_version"] >= 5 and data.get("marker_pose_origin") != "carrier_contact_center":
                raise LibraryError("Unbekannter Bezug der Marker-Trägerpose.")
            ids = set()
            result = []
            for entry in data["fixtures"]:
                type_id = _identifier(entry["type_id"])
                if type_id in ids:
                    raise LibraryError("Doppelte Typkennung in der Bibliothek.")
                ids.add(type_id)
                fixture = Fixture(_text(entry["name"], "Name", required=True), _text(entry.get("notes", ""), "Notizen"), type_id=type_id)
                if data["schema_version"] >= 2:
                    if data.get("rotation_convention") != "Rz@Ry@Rx;degrees" or data.get("motion_axis_frame") != "CAD":
                        raise LibraryError("Nicht unterstützte Koordinatenkonvention.")
                    fixture.reference = _pose(entry.get("reference_in_cad"))
                    fixture.reference_component_id = entry.get("reference_component_id")
                    marker = entry.get("marker")
                    if marker is not None:
                        fixture.marker = Marker(marker["dictionary"], marker["marker_id"], marker["width_mm"], _pose(marker["pose_in_parent"]), marker.get("parent_component_id"), marker.get("thickness_mm", 0.0))
                if data["schema_version"] >= 3:
                    image_test = entry.get("image_test", {})
                    if not isinstance(image_test, dict):
                        raise LibraryError("Ungültige Bildtest-Konfiguration.")
                    fixture.mounting_surface = image_test.get("mounting_surface")
                    fixture.use_for_image_test = image_test.get("enabled", False)
                    fixture.mounting_offset_mm = image_test.get("offset_mm", 0.0)
                component_ids = set()
                if not isinstance(entry["components"], list):
                    raise LibraryError("Ungültige Komponentenliste.")
                for item in entry["components"]:
                    component_id = _identifier(item["component_id"])
                    if component_id in component_ids:
                        raise LibraryError("Doppelte Komponentenkennung.")
                    component_ids.add(component_id)
                    digest = item["source_sha256"]
                    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                        raise LibraryError("Ungültige Geometrie-Prüfsumme.")
                    path = self._asset_path(item["source"])
                    unit = item.get("stl_unit")
                    if (path.suffix.lower() == ".stl" and unit not in {"mm", "cm", "m", "inch"}) or (path.suffix.lower() != ".stl" and unit is not None):
                        raise LibraryError("Ungültige STL-Maßeinheit.")
                    component = Component(
                        _text(item["name"], "Komponentenname", required=True), path, unit, digest, component_id,
                    )
                    if data["schema_version"] >= 2:
                        component.motion = _motion(item.get("motion"))
                    component.parent_component_id = item.get("parent_component_id")
                    fixture.components.append(component)
                if data["schema_version"] < 5:
                    # Ein eindeutiger fester Grundkörper ordnet alte bewegliche
                    # Teile nur organisatorisch ein; Posen/Wege bleiben gleich.
                    fixed = [c for c in fixture.components if c.motion is None]
                    if len(fixed) == 1:
                        for component in fixture.components:
                            if component.motion is not None and component.parent_component_id is None:
                                component.parent_component_id = fixed[0].component_id
                validate_fixture(fixture)
                result.append(fixture)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise LibraryError(f"Bibliothek ist beschädigt oder unvollständig: {exc}") from exc
        self.expected_digest = hashlib.sha256(raw).hexdigest()
        return result

    def _copy_asset(self, component):
        source = Path(component.path).resolve()
        digest = file_digest(source)
        if component.source_sha256 is not None and component.source_sha256 != digest:
            raise LibraryError(f"Quelldatei wurde seit dem Import verändert: {component.name}. Bitte neu importieren.")
        destination = self.root / "geometries" / f"{digest}{source.suffix.lower()}"
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if file_digest(destination) != digest:
                raise LibraryError(f"Gespeicherte Geometrie beschädigt: {component.name}")
        else:
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as handle:
                    temporary = Path(handle.name)
                shutil.copyfile(source, temporary)
                if file_digest(temporary) != digest:
                    raise LibraryError("Die Quelldatei wurde während des Kopierens verändert.")
                os.replace(temporary, destination)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        component.path = destination
        component.source_sha256 = digest
        return destination.relative_to(self.root).as_posix()

    def save(self, fixtures):
        """Speichert alle Typen atomar; fremde Änderungen werden nicht überschrieben.

        Liefert erst nach erfolgreichem Speichern die verwalteten Dateipfade zurück.
        Gelöschte Typen entfernen keine eventuell gemeinsam genutzten CAD-Assets.
        """
        self.root.mkdir(parents=True, exist_ok=True)
        lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        try:
            descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise LibraryConflictError("Bibliothek wird gerade gespeichert oder eine alte Sperrdatei ist vorhanden.") from exc
        temporary = None
        try:
            os.close(descriptor)
            current = file_digest(self.path) if self.path.exists() else None
            if current != self.expected_digest:
                raise LibraryConflictError("Bibliothek wurde extern verändert. Änderungen sichern und Bibliothek neu öffnen.")
            saved = deepcopy(fixtures)
            data = {"schema_version": SCHEMA_VERSION, "unit": "mm", "rotation_convention": "Rz@Ry@Rx;degrees", "motion_axis_frame": "CAD", "marker_pose_origin": "carrier_contact_center", "revision": new_id(), "fixtures": []}
            for fixture in saved:
                validate_fixture(fixture)
                _identifier(fixture.type_id)
                _text(fixture.name, "Spannmittelname", required=True)
                _text(fixture.notes, "Notizen")
                components = []
                for part in fixture.components:
                    _identifier(part.component_id)
                    _text(part.name, "Komponentenname", required=True)
                    components.append({
                        "component_id": part.component_id, "name": part.name,
                        "parent_component_id": part.parent_component_id,
                        "source": self._copy_asset(part), "source_sha256": part.source_sha256,
                        "stl_unit": part.stl_unit,
                        "motion": None if part.motion is None else {
                            "axis": part.motion.axis, "offset_mm": part.motion.offset_mm,
                            "minimum_mm": part.motion.minimum_mm, "maximum_mm": part.motion.maximum_mm,
                        },
                    })
                marker = fixture.marker
                data["fixtures"].append({
                    "type_id": fixture.type_id, "name": fixture.name, "notes": fixture.notes, "components": components,
                    "reference_in_cad": _pose_data(fixture.reference), "reference_component_id": fixture.reference_component_id,
                    "image_test": {"enabled": fixture.use_for_image_test, "mounting_surface": fixture.mounting_surface, "offset_mm": fixture.mounting_offset_mm},
                    "derived_marker_height": marker_height_data(fixture),
                    "marker": None if marker is None else {
                        "dictionary": marker.dictionary, "marker_id": marker.marker_id, "width_mm": marker.width_mm,
                        "thickness_mm": marker.thickness_mm,
                        "pose_in_parent": _pose_data(marker.pose_in_parent), "parent_component_id": marker.parent_component_id,
                    },
                })
            # Dasselbe Schema validieren, bevor die vorhandene Bibliothek ersetzt wird.
            type_ids = [fixture.type_id for fixture in saved]
            if len(set(type_ids)) != len(type_ids):
                raise LibraryError("Doppelte Typkennung.")
            raw = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            with tempfile.NamedTemporaryFile(dir=self.root, suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            validator = LibraryStore(temporary)
            validator.load()
            os.replace(temporary, self.path)
            self.expected_digest = hashlib.sha256(raw).hexdigest()
            return saved
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            lock_path.unlink(missing_ok=True)
