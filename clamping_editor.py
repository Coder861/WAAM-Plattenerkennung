"""Standalone-Editor: gruppierte Spannmittel, Dateibibliothek und 3D-Vorschau."""

from pathlib import Path
import numpy as np

from PySide6 import QtCore, QtGui, QtWidgets

from clamping_geometry import load_preview_part
from clamping_library import Component, Fixture, LibraryStore, file_digest, validate_fixture
from clamping_properties import ClampingProperties
from clamping_transforms import Pose, component_matrix, frame_from_points, frame_on_surface, marker_matrix, matrix_pose, pose_matrix
from clamping_viewer import ClampingViewer
from clamping_mounting import validate_image_test_fixture
from clamping_markers import marker_image
from clamping_ui import tooltip_text, wrap_tooltips
from clamping_icons import editor_icon, icon_button


PROJECT_DIR = Path(__file__).resolve().parent
TEST_FILES = ("Spannbock_Bock.STEP", "Spannbock_Spannbacke.STEP")
ITEM_DATA = QtCore.Qt.ItemDataRole.UserRole


class GeometryLoader(QtCore.QObject):
    loaded = QtCore.Signal(str, object, object)
    failed = QtCore.Signal(str)
    finished = QtCore.Signal()

    def __init__(self, jobs, cache_dir):
        super().__init__()
        self.jobs, self.cache_dir = jobs, cache_dir

    @QtCore.Slot()
    def run(self):
        try:
            for fixture_id, component in self.jobs:
                if QtCore.QThread.currentThread().isInterruptionRequested():
                    break
                try:
                    if component.source_sha256 and file_digest(component.path) != component.source_sha256:
                        raise ValueError("Quelldatei stimmt nicht mehr mit dem gespeicherten Stand überein.")
                    part = load_preview_part(component.path, stl_unit=component.stl_unit, cache_dir=self.cache_dir)
                    component.source_sha256 = part.source_sha256
                    self.loaded.emit(fixture_id, component, part)
                except Exception as exc:
                    self.failed.emit(f"{component.name}: {exc}")
        finally:
            self.finished.emit()


class ClampingManagementWindow(QtWidgets.QMainWindow):
    def __init__(self, library_path=None):
        super().__init__()
        self.store = LibraryStore(library_path or PROJECT_DIR / "clamping_library" / "library.json")
        self.fixtures = []
        self.preview_parts = {}
        self.visibility = {}
        self.current_fixture_id = None
        self.loader_thread = self.loader = None
        self.close_pending = self.dirty = self.library_error = False
        self.import_errors = []
        self.last_directory = PROJECT_DIR
        self.pick_samples = []
        self.marker_icons = {}
        self.setWindowTitle("Spannmittelverwaltung[*]")
        self.resize(1240, 860)
        self.setMinimumSize(920, 650)
        self._build_ui()
        self._load_library()

    @property
    def current_fixture(self):
        return next((f for f in self.fixtures if f.type_id == self.current_fixture_id), None)

    def _build_ui(self):
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 10)
        title = QtWidgets.QLabel("Spannmittelverwaltung")
        title.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(title)
        layout.addWidget(QtWidgets.QLabel("Spannmittelbezug, Komponenten und Marker · Längen in mm · Winkel in Grad"))
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        layout.addWidget(split, 1)
        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(0, 8, 10, 0)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Spannmittel / Komponente suchen …")
        self.search.textChanged.connect(self._filter_tree)
        left_layout.addWidget(self.search)
        self.fixture_tree = QtWidgets.QTreeWidget()
        self.fixture_tree.setColumnCount(2)
        self.fixture_tree.setHeaderLabels(["Spannmittel / Komponente", "ArUco"])
        self.fixture_tree.setIconSize(QtCore.QSize(22, 22))
        self.fixture_tree.header().setStretchLastSection(False)
        self.fixture_tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.fixture_tree.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.fixture_tree.setColumnWidth(1, 84)
        self.fixture_tree.currentItemChanged.connect(self._selection_changed)
        self.fixture_tree.itemChanged.connect(self._visibility_changed)
        left_layout.addWidget(self.fixture_tree, 1)
        actions = QtWidgets.QHBoxLayout()
        self.new_button = self._button("Neu", self.new_fixture)
        self.duplicate_button = self._button("Duplizieren", self.duplicate_fixture)
        self.delete_button = self._button("Löschen", self.delete_selected)
        for button in (self.new_button, self.duplicate_button, self.delete_button):
            actions.addWidget(button)
        left_layout.addLayout(actions)
        self.import_button = self._button("Komponenten hinzufügen …", self.choose_files)
        self.sample_button = self._button("Test-Spannbock laden", self.load_test_fixture)
        left_layout.addWidget(self.import_button)
        left_layout.addWidget(self.sample_button)
        hint = QtWidgets.QLabel("Ein Spannmittel kann aus mehreren Komponenten bestehen. Beim Auswählen wird die gesamte Gruppe angezeigt.")
        hint.setWordWrap(True)
        left_layout.addWidget(hint)
        split.addWidget(left)

        right = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        panel = QtWidgets.QWidget()
        preview_layout = QtWidgets.QVBoxLayout(panel)
        preview_layout.setContentsMargins(0, 8, 0, 0)
        toolbar = QtWidgets.QHBoxLayout()
        self.edges_checkbox = icon_button("edges_on", "Modellkanten ein-/ausblenden", checkable=True)
        self.edges_checkbox.setChecked(True)
        self.edges_checkbox.toggled.connect(lambda checked: self.edges_checkbox.setIcon(editor_icon("edges_on" if checked else "edges_off", self.edges_checkbox)))
        toolbar.addWidget(self.edges_checkbox)
        self.measure_button = icon_button("measure", "Zwei-Punkt-Messung · STRG + zwei Oberflächenklicks", checkable=True)
        toolbar.addWidget(self.measure_button)
        self.pan_button = icon_button("pan", "Ansicht verschieben (Pan) · auch mit Shift + Ziehen", checkable=True)
        self.pan_button.toggled.connect(self._set_pan_mode)
        toolbar.addWidget(self.pan_button)
        self.clear_measurement_button = icon_button("clear_measure", "Messung löschen")
        self.clear_measurement_button.clicked.connect(lambda: self.viewer.clear_measurement())
        toolbar.addWidget(self.clear_measurement_button)
        toolbar.addStretch()
        self.fit_button = icon_button("fit", "Gesamtansicht")
        self.fit_button.clicked.connect(lambda: self.viewer.reset_view())
        toolbar.addWidget(self.fit_button)
        preview_layout.addLayout(toolbar)
        self.viewer = ClampingViewer()
        self.edges_checkbox.toggled.connect(self.viewer.set_edges_visible)
        self.measure_button.toggled.connect(self._set_measurement_mode)
        self.viewer.surface_picked.connect(self._surface_picked)
        self.viewer.selection_cancelled.connect(self._cancel_pick)
        preview_layout.addWidget(self.viewer, 1)
        self.measurement_label = QtWidgets.QLabel("Messen: STRG + zwei Oberflächenklicks oder Messmodus aktivieren.")
        self.measurement_label.setWordWrap(True)
        # Ein wechselnder Messwert darf die Höhe der 3D-Ansicht nicht verändern.
        self.measurement_label.setFixedHeight(self.measurement_label.fontMetrics().lineSpacing() * 2 + 6)
        self.measurement_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.viewer.measurement_changed.connect(self.measurement_label.setText)
        preview_layout.addWidget(self.measurement_label)
        navigation_hint = QtWidgets.QLabel("Drehen: links ziehen, auch beim Messen · Pan: Shift + links / mittlere Taste · Zoom: Mausrad · Auswahl abbrechen: Esc")
        navigation_hint.setWordWrap(True)
        preview_layout.addWidget(navigation_hint)
        right.addWidget(panel)

        self.tabs = QtWidgets.QTabWidget()
        self.info_page = QtWidgets.QWidget()
        info_layout = QtWidgets.QHBoxLayout(self.info_page)
        info_layout.setContentsMargins(10, 8, 10, 8)
        general = QtWidgets.QGroupBox("Spannmittel")
        form = QtWidgets.QFormLayout(general)
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.textEdited.connect(self._name_edited)
        self.notes_edit = QtWidgets.QPlainTextEdit()
        self.notes_edit.setMaximumHeight(70)
        self.notes_edit.textChanged.connect(self._notes_edited)
        self.type_label = QtWidgets.QLabel("–")
        self.type_label.setWordWrap(True)
        self.type_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        form.addRow("Name", self.name_edit)
        form.addRow("Notizen", self.notes_edit)
        form.addRow("Typkennung", self.type_label)
        info_layout.addWidget(general, 1)
        self.geometry_info = QtWidgets.QLabel("Spannmittel anlegen oder Test-Spannbock laden.")
        self.geometry_info.setWordWrap(True)
        self.geometry_info.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        geometry = QtWidgets.QGroupBox("Geometrie")
        geometry_layout = QtWidgets.QVBoxLayout(geometry)
        geometry_layout.addWidget(self.geometry_info)
        geometry_layout.addStretch()
        info_layout.addWidget(geometry, 1)
        self.properties = ClampingProperties(self.tabs)
        self.properties.motion_changed.connect(self._apply_motion)
        self.properties.reference_changed.connect(self._apply_reference)
        self.properties.marker_changed.connect(self._apply_marker)
        self.properties.marker_live_changed.connect(self._apply_live_marker)
        self.properties.hierarchy_changed.connect(self._apply_hierarchy)
        self.properties.mounting_preview_changed.connect(self._update_mounting_preview)
        self.properties.selection_requested.connect(self._start_pick)
        self.properties.reference_flip_requested.connect(self._flip_reference)
        self.properties.image_test_changed.connect(self._apply_image_test)
        self.tabs.addTab(self.info_page, "Informationen")
        right.addWidget(self.tabs)
        right.setChildrenCollapsible(False)
        self.right_splitter = right
        right.setSizes([440, 300])
        split.addWidget(right)
        split.setSizes([340, 870])
        split.setStretchFactor(1, 1)
        bottom = QtWidgets.QHBoxLayout()
        self.state_label = QtWidgets.QLabel()
        self.state_label.setToolTip(str(self.store.path))
        bottom.addWidget(self.state_label, 1)
        self.reload_button = self._button("Neu laden / Verwerfen", self.reload_library)
        self.save_button = self._button("Bibliothek speichern", self.save_library)
        bottom.addWidget(self.reload_button)
        bottom.addWidget(self.save_button)
        layout.addLayout(bottom)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(140)
        self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        wrap_tooltips(self)
        self._update_actions()

    @staticmethod
    def _button(text, callback):
        button = QtWidgets.QPushButton(text)
        button.clicked.connect(callback)
        return button

    def _placeholder(self, title, text):
        panel = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(panel)
        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)
        layout.addStretch()
        self.tabs.addTab(panel, title)

    def _mark_dirty(self):
        self.dirty = True
        self._update_actions()

    def _update_actions(self):
        busy = self.loader_thread is not None
        editable = not busy and not self.library_error
        selected = self.current_fixture is not None
        for widget in (self.new_button, self.sample_button, self.reload_button):
            widget.setEnabled(not busy)
        self.new_button.setEnabled(editable)
        self.sample_button.setEnabled(editable)
        self.import_button.setEnabled(editable and selected)
        self.duplicate_button.setEnabled(editable and selected)
        self.delete_button.setEnabled(editable and selected)
        self.name_edit.setEnabled(editable and selected)
        self.notes_edit.setEnabled(editable and selected)
        self.save_button.setEnabled(editable and self.dirty)
        self.fixture_tree.setEnabled(not busy)
        for page in (self.properties.motion_page, self.properties.reference_page, self.properties.marker_page):
            page.setEnabled(editable and selected)
        self.progress.setVisible(busy)
        self.setWindowModified(self.dirty)
        self.state_label.setText("Ungespeicherte Änderungen" if self.dirty else f"Bibliothek: {self.store.path.name}")

    def _refresh_tree(self, select_id=None):
        self.fixture_tree.blockSignals(True)
        self.fixture_tree.clear()
        selected = None
        for fixture in self.fixtures:
            root = QtWidgets.QTreeWidgetItem([fixture.name])
            root.setData(0, ITEM_DATA, (fixture.type_id, None))
            root.setToolTip(0, tooltip_text(fixture.name))
            self._set_marker_badge(root, fixture)
            root.setFlags(root.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable | QtCore.Qt.ItemFlag.ItemIsAutoTristate)
            root.setCheckState(0, QtCore.Qt.CheckState.Checked)
            self.fixture_tree.addTopLevelItem(root)
            for component in fixture.components:
                child = QtWidgets.QTreeWidgetItem([component.name])
                child.setData(0, ITEM_DATA, (fixture.type_id, component.component_id))
                child.setToolTip(0, tooltip_text(str(component.path)))
                child.setFlags(child.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0, QtCore.Qt.CheckState.Checked if self.visibility.get((fixture.type_id, component.component_id), True) else QtCore.Qt.CheckState.Unchecked)
                root.addChild(child)
            root.setExpanded(True)
            if fixture.type_id == select_id:
                selected = root
        self.fixture_tree.setCurrentItem(selected)
        self.fixture_tree.blockSignals(False)
        self._filter_tree(self.search.text())
        self._fill_fields()

    def _set_marker_badge(self, item, fixture):
        marker = fixture.marker
        if marker is None:
            item.setText(1, "—")
            item.setIcon(1, QtGui.QIcon())
            item.setToolTip(1, tooltip_text("Noch kein ArUco-Marker definiert. In Schritt 1 Dictionary, ID und Breite übernehmen."))
            return
        key = (marker.dictionary, marker.marker_id)
        if key not in self.marker_icons:
            pixels = marker_image(marker)
            image = QtGui.QImage(pixels.data, pixels.shape[1], pixels.shape[0], pixels.strides[0], QtGui.QImage.Format.Format_Grayscale8).copy()
            code = QtGui.QPixmap.fromImage(image).scaled(18, 18, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.FastTransformation)
            icon = QtGui.QPixmap(22, 22)
            icon.fill(QtCore.Qt.GlobalColor.white)
            painter = QtGui.QPainter(icon)
            painter.drawPixmap(2, 2, code)
            painter.end()
            self.marker_icons[key] = QtGui.QIcon(icon)
        item.setText(1, str(marker.marker_id))
        item.setIcon(1, self.marker_icons[key])
        item.setToolTip(1, tooltip_text(f"{marker.dictionary} · ID {marker.marker_id} · Breite {marker.width_mm:g} mm\nSymbol zur Orientierung; kein Druckmaßstab."))

    def _update_marker_badge(self, fixture):
        self.fixture_tree.blockSignals(True)
        try:
            for index in range(self.fixture_tree.topLevelItemCount()):
                item = self.fixture_tree.topLevelItem(index)
                if item.data(0, ITEM_DATA)[0] == fixture.type_id:
                    self._set_marker_badge(item, fixture)
                    break
        finally:
            self.fixture_tree.blockSignals(False)
        self._filter_tree(self.search.text())

    def _filter_tree(self, text):
        text = text.casefold()
        for index in range(self.fixture_tree.topLevelItemCount()):
            root = self.fixture_tree.topLevelItem(index)
            root_match = text in root.text(0).casefold() or text in root.text(1).casefold()
            child_match = False
            for child_index in range(root.childCount()):
                child = root.child(child_index)
                match = root_match or text in child.text(0).casefold()
                child.setHidden(not match)
                child_match |= match
            root.setHidden(not root_match and not child_match)

    def _selection_changed(self, current, previous=None):
        fixture_id = current.data(0, ITEM_DATA)[0] if current is not None else None
        changed = fixture_id != self.current_fixture_id
        self.current_fixture_id = fixture_id
        self._fill_fields()
        self._update_actions()
        if changed:
            self._cancel_pick()
            self.viewer.clear()
            fixture = self.current_fixture
            if fixture is not None:
                jobs = [(fixture_id, c) for c in fixture.components if (fixture_id, c.component_id) not in self.preview_parts]
                if jobs:
                    self._start_loading(jobs, adding=False)
                else:
                    self._render_current()

    def _fill_fields(self):
        fixture = self.current_fixture
        self.name_edit.setText(fixture.name if fixture else "")
        self.notes_edit.blockSignals(True)
        self.notes_edit.setPlainText(fixture.notes if fixture else "")
        self.notes_edit.blockSignals(False)
        self.type_label.setText(fixture.type_id if fixture else "–")
        item = self.fixture_tree.currentItem()
        component_id = item.data(0, ITEM_DATA)[1] if item is not None else None
        self.properties.sync(fixture, component_id, enabled=self.loader_thread is None and not self.library_error)
        self._show_geometry_info()

    def _name_edited(self, name):
        fixture = self.current_fixture
        if fixture is not None:
            fixture.name = name
            self.fixture_tree.blockSignals(True)
            for index in range(self.fixture_tree.topLevelItemCount()):
                root = self.fixture_tree.topLevelItem(index)
                if root.data(0, ITEM_DATA)[0] == fixture.type_id:
                    root.setText(0, name)
            self.fixture_tree.blockSignals(False)
            self._filter_tree(self.search.text())
            self._mark_dirty()

    def _notes_edited(self):
        fixture = self.current_fixture
        if fixture is not None:
            fixture.notes = self.notes_edit.toPlainText()
            self._mark_dirty()

    def _select_fixture(self, fixture):
        self._cancel_pick()
        self.current_fixture_id = fixture.type_id
        self._refresh_tree(fixture.type_id)
        self._update_actions()
        self._render_current()

    def new_fixture(self):
        if self.loader_thread is not None or self.library_error:
            return
        name, accepted = QtWidgets.QInputDialog.getText(self, "Neues Spannmittel", "Name:")
        if accepted and name.strip():
            fixture = Fixture(name.strip())
            self.fixtures.append(fixture)
            self._select_fixture(fixture)
            self._mark_dirty()

    def duplicate_fixture(self):
        if self.loader_thread is not None or self.library_error:
            return
        original = self.current_fixture
        if original is None:
            return
        duplicate = original.duplicate()
        for old, new in zip(original.components, duplicate.components):
            key = (original.type_id, old.component_id)
            if key in self.preview_parts:
                self.preview_parts[(duplicate.type_id, new.component_id)] = self.preview_parts[key]
        self.fixtures.append(duplicate)
        self._select_fixture(duplicate)
        self._mark_dirty()

    def delete_selected(self):
        if self.loader_thread is not None or self.library_error:
            return
        item = self.fixture_tree.currentItem()
        fixture = self.current_fixture
        if item is None or fixture is None:
            return
        component_id = item.data(0, ITEM_DATA)[1]
        label = item.text(0)
        if QtWidgets.QMessageBox.question(self, "Eintrag entfernen", f"„{label}“ aus der Bibliothek entfernen?\nDie Quelldateien bleiben erhalten.") != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        if component_id:
            if any(c.parent_component_id == component_id for c in fixture.components):
                QtWidgets.QMessageBox.warning(self, "Komponente enthält Unterkomponenten", "Zuerst unter ‚Teilkomponenten‘ die Unterordnung der enthaltenen Teile ändern.")
                return
            if fixture.reference_component_id == component_id or (fixture.marker and fixture.marker.parent_component_id == component_id):
                QtWidgets.QMessageBox.warning(self, "Komponente wird referenziert", "Zuerst Auflage- bzw. Marker-Träger ändern oder den Marker entfernen.")
                return
            fixture.components = [c for c in fixture.components if c.component_id != component_id]
            fixture.use_for_image_test = False
            self.preview_parts.pop((fixture.type_id, component_id), None)
            self._select_fixture(fixture)
        else:
            self.fixtures.remove(fixture)
            self.current_fixture_id = None
            self.viewer.clear()
            self._refresh_tree()
            self._update_actions()
        self._mark_dirty()

    def choose_files(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Komponenten zum Spannmittel hinzufügen", str(self.last_directory),
            "CAD-Geometrien (*.step *.stp *.STEP *.STP *.stl *.STL)",
        )
        if paths:
            self.last_directory = Path(paths[0]).parent
            self.load_files(paths)

    def load_test_fixture(self):
        for fixture in self.fixtures:
            if {component.name for component in fixture.components} == {Path(name).stem for name in TEST_FILES}:
                self._refresh_tree(fixture.type_id)
                self._selection_changed(self.fixture_tree.currentItem())
                return
        self.load_files([PROJECT_DIR / name for name in TEST_FILES], new_name="Spannbock")

    def load_files(self, paths, *, new_name=None, stl_unit=None):
        if self.loader_thread is not None or self.library_error:
            return
        paths = list(dict.fromkeys(Path(path).resolve() for path in paths))
        if not paths:
            return
        if any(path.suffix.lower() == ".stl" for path in paths) and stl_unit is None:
            stl_unit, accepted = QtWidgets.QInputDialog.getItem(self, "STL-Maßeinheit", "Quellmaßeinheit der gewählten STL-Dateien:", ["mm", "cm", "m", "inch"], 0, False)
            if not accepted:
                return
        fixture = self.current_fixture
        if fixture is None or new_name is not None:
            fixture = Fixture(new_name or paths[0].stem)
            self.fixtures.append(fixture)
            self._select_fixture(fixture)
            self._mark_dirty()
        existing = {c.path.resolve() for c in fixture.components}
        jobs = [(fixture.type_id, Component(p.stem, p, stl_unit if p.suffix.lower() == ".stl" else None)) for p in paths if p not in existing]
        if jobs:
            self._start_loading(jobs, adding=True)
        else:
            self.statusBar().showMessage("Diese Quelldateien sind bereits Teil des Spannmittels.")

    def _start_loading(self, jobs, *, adding):
        self.import_errors = []
        self.load_adding = adding
        self.loader_thread = QtCore.QThread(self)
        self.loader = GeometryLoader(jobs, self.store.root / "cache")
        self.loader.moveToThread(self.loader_thread)
        self.loader_thread.started.connect(self.loader.run)
        self.loader.loaded.connect(self._part_loaded)
        self.loader.failed.connect(self._import_failed)
        self.loader.finished.connect(self.loader_thread.quit)
        self.loader.finished.connect(self.loader.deleteLater)
        self.loader_thread.finished.connect(self._loading_finished)
        self.loader_thread.finished.connect(self.loader_thread.deleteLater)
        self._update_actions()
        self.statusBar().showMessage("Geometrien werden geladen …")
        self.loader_thread.start()

    @QtCore.Slot(str, object, object)
    def _part_loaded(self, fixture_id, component, part):
        fixture = next(f for f in self.fixtures if f.type_id == fixture_id)
        if self.load_adding:
            # Nach dem Speichern heißen Assets nach ihrem Inhalt; auch erneuter Import
            # derselben Quelldatei darf keine versteckte doppelte Komponente erzeugen.
            if any(c.source_sha256 == component.source_sha256 and c.stl_unit == component.stl_unit for c in fixture.components):
                return
            fixture.components.append(component)
            fixture.use_for_image_test = False
            self._mark_dirty()
        self.preview_parts[(fixture_id, component.component_id)] = part

    @QtCore.Slot(str)
    def _import_failed(self, message):
        self.import_errors.append(message)

    def _loading_finished(self):
        self.loader_thread = self.loader = None
        if self.load_adding:
            fixture = self.current_fixture
            if fixture and {c.name for c in fixture.components} == {Path(name).stem for name in TEST_FILES}:
                base = next(c for c in fixture.components if c.name == Path(TEST_FILES[0]).stem)
                jaw = next(c for c in fixture.components if c.name == Path(TEST_FILES[1]).stem)
                jaw.parent_component_id = base.component_id
        self._refresh_tree(self.current_fixture_id)
        self._render_current()
        self._update_actions()
        self.statusBar().showMessage("Spannmittel geladen" if not self.import_errors else "Einige Geometrien konnten nicht geladen werden")
        if self.close_pending:
            self.close()
        elif self.import_errors:
            QtWidgets.QMessageBox.warning(self, "Import nicht vollständig", "\n\n".join(self.import_errors))

    def _render_current(self):
        self.viewer.clear()
        fixture = self.current_fixture
        if fixture:
            for component in fixture.components:
                key = (fixture.type_id, component.component_id)
                part = self.preview_parts.get(key)
                if part is not None:
                    self.viewer.add_part(part, component_matrix(fixture, component), component.component_id)
                    self.viewer.set_part_visible(len(self.viewer.parts) - 1, self.visibility.get(key, True))
            self.viewer.reset_view()
        self._update_annotations()
        self.viewer.reset_view()
        self._show_geometry_info()

    def _show_geometry_info(self):
        fixture = self.current_fixture
        if fixture is None:
            self.geometry_info.setText("Spannmittel anlegen oder Test-Spannbock laden.")
            return
        selected = self.fixture_tree.currentItem()
        component_id = selected.data(0, ITEM_DATA)[1] if selected is not None else None
        parts = []
        details = []
        for component in fixture.components:
            part = self.preview_parts.get((fixture.type_id, component.component_id))
            if part is not None:
                parts.append(part)
            if component_id == component.component_id:
                details = [f"Komponente: {component.name}", f"Quelle: {component.path}"]
                if part:
                    details += [part.unit_description, "X × Y × Z: " + " × ".join(f"{value:.3f}" for value in part.dimensions_mm) + " mm"]
                else:
                    details.append("Geometrie nicht geladen / Quelle prüfen.")
        if not component_id:
            details = [f"Spannmittel: {fixture.name}", f"{len(fixture.components)} Komponenten · {len(parts)} geladen"]
            if parts:
                actor_bounds = [actor.bounds for actor in self.viewer.actors]
                bounds = [min(b[i] for b in actor_bounds) if i % 2 == 0 else max(b[i] for b in actor_bounds) for i in range(6)] if actor_bounds else [0] * 6
                details += ["Gruppenmaße X × Y × Z: " + " × ".join(f"{bounds[i + 1] - bounds[i]:.3f}" for i in (0, 2, 4)) + " mm"]
            details.append("Anzeige im Spannmittelbezug F." if fixture.reference else "Auflagebezug noch offen; Anzeige im ursprünglichen CAD-System.")
        self.geometry_info.setText("\n".join(details))

    def _visibility_changed(self, item, column=0):
        root = item.parent() or item
        fixture_id = root.data(0, ITEM_DATA)[0]
        if not any(f.type_id == fixture_id for f in self.fixtures):
            return
        visible_indices = []
        for i in range(root.childCount()):
            child = root.child(i)
            key = (fixture_id, child.data(0, ITEM_DATA)[1])
            visible = child.checkState(0) == QtCore.Qt.CheckState.Checked
            self.visibility[key] = visible
            if key in self.preview_parts:
                visible_indices.append(visible)
        if fixture_id == self.current_fixture_id:
            for index, visible in enumerate(visible_indices):
                self.viewer.set_part_visible(index, visible)
            self._update_annotations()

    def _set_measurement_mode(self, active):
        if active:
            self.pan_button.setChecked(False)
            self._cancel_pick()
        self.viewer.measurement_mode = active
        self.viewer.plotter.interactor.setCursor(QtCore.Qt.CursorShape.CrossCursor if active else QtCore.Qt.CursorShape.ArrowCursor)

    def _set_pan_mode(self, active):
        if active:
            self.measure_button.setChecked(False)
            self._cancel_pick()
        self.viewer.pan_mode = active
        self.viewer.plotter.interactor.setCursor(QtCore.Qt.CursorShape.OpenHandCursor if active else QtCore.Qt.CursorShape.ArrowCursor)

    def _update_annotations(self):
        fixture = self.current_fixture
        if fixture is None:
            return
        marker = fixture.marker
        visible = marker is None or marker.parent_component_id is None or self.visibility.get((fixture.type_id, marker.parent_component_id), True)
        self.viewer.show_annotations(fixture.reference is not None, marker, marker_matrix(fixture) if marker else None, visible)
        self._update_mounting_preview()

    def _update_mounting_preview(self):
        if not hasattr(self, "properties"):
            return
        fixture = self.current_fixture
        controls = self.properties
        self.viewer.show_mounting(
            bool(fixture and fixture.reference), controls.mounting_surface.value(),
            controls.mounting_surface.offset.value(), controls.substrate_preview.value(),
        )

    def _update_transforms(self):
        fixture = self.current_fixture
        fixture.use_for_image_test = False
        self._cancel_pick()
        for index, component_id in enumerate(self.viewer.component_ids):
            component = next(c for c in fixture.components if c.component_id == component_id)
            self.viewer.update_part_transform(index, component_matrix(fixture, component))
        self._update_annotations()
        self._show_geometry_info()
        self.properties.sync(fixture, self.properties.component_combo.currentData())
        self._update_marker_badge(fixture)
        self._mark_dirty()

    def _apply_motion(self, component_id, motion):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        component = next(c for c in fixture.components if c.component_id == component_id)
        old = component.motion
        component.motion = motion
        try:
            validate_fixture(fixture)
        except ValueError as exc:
            component.motion = old
            QtWidgets.QMessageBox.warning(self, "Führung nicht übernommen", str(exc))
            self.properties.sync(fixture, component_id)
            return
        self._update_transforms()

    def _apply_hierarchy(self, component_id, parent_id):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        component = next(c for c in fixture.components if c.component_id == component_id)
        old = component.parent_component_id
        component.parent_component_id = parent_id
        try:
            validate_fixture(fixture)
        except ValueError as exc:
            component.parent_component_id = old
            QtWidgets.QMessageBox.warning(self, "Unterordnung nicht übernommen", str(exc))
        else:
            self._mark_dirty()
        self.properties.sync(fixture, component_id)

    def _apply_reference(self, pose, component_id=None):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        old = fixture.reference, fixture.reference_component_id
        fixture.reference, fixture.reference_component_id = pose, component_id
        try:
            validate_fixture(fixture)
        except ValueError as exc:
            fixture.reference, fixture.reference_component_id = old
            QtWidgets.QMessageBox.warning(self, "Auflagebezug nicht übernommen", str(exc))
            return
        self._update_transforms()

    def _flip_reference(self):
        fixture = self.current_fixture
        if fixture and fixture.reference:
            transform = pose_matrix(fixture.reference) @ np.diag([1, -1, -1, 1])
            self._apply_reference(matrix_pose(transform), fixture.reference_component_id)

    def _apply_marker(self, marker):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        old = fixture.marker
        fixture.marker = marker
        try:
            validate_fixture(fixture)
        except ValueError as exc:
            fixture.marker = old
            QtWidgets.QMessageBox.warning(self, "Marker nicht übernommen", str(exc))
            return
        self._update_transforms()

    def _apply_live_marker(self, marker):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        old = fixture.marker
        fixture.marker = marker
        try:
            validate_fixture(fixture)
        except ValueError:
            fixture.marker = old
            return
        fixture.use_for_image_test = False
        self.properties.image_test_enabled.setChecked(False)
        self._cancel_pick()
        self.viewer.clear_measurement()
        self._update_annotations()
        self.properties.update_marker_status()
        wrap_tooltips(self.properties.marker_page)
        self._mark_dirty()

    def _apply_image_test(self, surface, enabled, offset_mm):
        fixture = self.current_fixture
        if fixture is None or self.loader_thread is not None:
            return
        old = fixture.mounting_surface, fixture.use_for_image_test, fixture.mounting_offset_mm
        fixture.mounting_surface, fixture.use_for_image_test = surface, enabled
        fixture.mounting_offset_mm = offset_mm
        try:
            validate_fixture(fixture)
            if enabled:
                validate_image_test_fixture(fixture)
                if any(other.type_id != fixture.type_id and other.use_for_image_test and other.marker is not None
                       and (other.marker.dictionary, other.marker.marker_id) == (fixture.marker.dictionary, fixture.marker.marker_id)
                       for other in self.fixtures):
                    raise ValueError("Dictionary und ID sind bereits für einen anderen Bildtest-Typ aktiv. Kopien zunächst deaktivieren oder eine andere reale ID zuordnen.")
        except ValueError as exc:
            fixture.mounting_surface, fixture.use_for_image_test, fixture.mounting_offset_mm = old
            QtWidgets.QMessageBox.warning(self, "Bildtest nicht aktiviert", str(exc))
        else:
            self._mark_dirty()
            self.statusBar().showMessage("Montage/Bildtest übernommen. Bibliothek speichern; danach im MainGUI ‚Bibliothek im Bild prüfen‘ wählen.")
        self.properties.sync(fixture, self.properties.component_combo.currentData())
        self._update_mounting_preview()

    def _start_pick(self, mode):
        if self.current_fixture is None or not self.viewer.actors:
            return
        self.measure_button.setChecked(False)
        self.pan_button.setChecked(False)
        self._cancel_pick()
        self.viewer.selection_mode = mode
        self.viewer.plotter.interactor.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self._show_pick_message("Auflage: 0/3. Untere Kontaktfläche einer festen Komponente anklicken: P1 Ursprung, P1→P2 +X; links ziehen dreht, Esc bricht ab." if mode == "reference" else "Untere Trägerfläche wählen; ein definierter Marker wird dort sofort platziert, seine Dicke kommt dazu.")

    def _show_pick_message(self, message):
        # Der Statusbalken allein wird leicht übersehen; die feste Zeile direkt
        # unter der Vorschau zeigt Fortschritt und Ablehnungsgrund ebenfalls.
        self.statusBar().showMessage(message)
        self.measurement_label.setText(message)

    def _cancel_pick(self):
        active = self.viewer.selection_mode is not None
        self.viewer.selection_mode = None
        self.pick_samples.clear()
        self.viewer.clear_selection_points()
        cursor = QtCore.Qt.CursorShape.CrossCursor if self.viewer.measurement_mode else QtCore.Qt.CursorShape.OpenHandCursor if self.viewer.pan_mode else QtCore.Qt.CursorShape.ArrowCursor
        self.viewer.plotter.interactor.setCursor(cursor)
        if active:
            self._show_pick_message("Punktauswahl beendet. Messen: STRG + zwei Oberflächenklicks oder Messmodus aktivieren.")

    def _surface_picked(self, picked):
        fixture = self.current_fixture
        mode = self.viewer.selection_mode
        if fixture is None or mode is None:
            return
        if mode == "marker":
            self.properties.updating = True
            self.properties.marker_pose.set_pose(frame_on_surface(picked["point"], picked["normal"]))
            self.properties.marker_parent.setCurrentIndex(self.properties.marker_parent.findData(picked["component_id"]))
            self.properties.updating = False
            self._cancel_pick()
            self.properties._live_marker()
            self.statusBar().showMessage("Untere Marker-Trägerfläche platziert; Trägerdicke wirkt darüber. Position live übernommen." if fixture.marker else "Oberfläche gewählt. In Schritt 1 zuerst Dictionary, ID und Maße definieren.")
            return
        component = next(c for c in fixture.components if c.component_id == picked["component_id"])
        if component.motion is not None:
            message = f"‚{component.name}‘ ist als verschiebbar definiert. Auflagepunkte benötigen eine feste Komponente."
            self._show_pick_message(message)
            answer = QtWidgets.QMessageBox.question(
                self, "Auflage an beweglicher Komponente",
                message + "\n\nFalls nur die Spannbacke verfahren soll, muss deren Führung an der Spannbacke statt am Bock angelegt sein.\n\n"
                "Jetzt die Führungseinstellung dieser Komponente öffnen? Zum Festsetzen dort ‚Linear verschiebbar‘ deaktivieren und übernehmen. "
                "Dabei entfällt der bisherige Verfahrweg; die Komponente kehrt zur CAD-Ausgangslage zurück.",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.Yes,
            )
            if answer == QtWidgets.QMessageBox.StandardButton.Yes:
                self._cancel_pick()
                self.properties.component_combo.setCurrentIndex(self.properties.component_combo.findData(component.component_id))
                for index in range(self.tabs.count()):
                    if self.tabs.widget(index) is self.properties.motion_page or self.tabs.widget(index).isAncestorOf(self.properties.motion_page):
                        self.tabs.setCurrentIndex(index)
                        break
                self.properties.movable.setFocus()
                self._show_pick_message(f"Führung für ‚{component.name}‘ prüfen und übernehmen; danach ‚3 Auflagepunkte wählen‘ erneut starten.")
            return
        scale = max(1.0, max(max(p.dimensions_mm) for p in self.viewer.parts))
        if self.pick_samples:
            normal0 = np.asarray(self.pick_samples[0]["normal"])
            if picked["component_id"] != self.pick_samples[0]["component_id"] or abs(np.dot(normal0, picked["normal"])) < 1 - 1e-6:
                self._show_pick_message(f"Auflage: {len(self.pick_samples)}/3. Abgewiesen: dieselbe ebene Fläche derselben festen Komponente wählen; Esc bricht ab.")
                return
            if any(np.linalg.norm(np.asarray(picked["point"]) - sample["point"]) <= scale * 1e-8 for sample in self.pick_samples):
                self._show_pick_message(f"Auflage: {len(self.pick_samples)}/3. Einen anderen, ausreichend entfernten Punkt wählen.")
                return
            distance = abs(np.dot(np.asarray(picked["point"]) - self.pick_samples[0]["point"], normal0))
            if distance > scale * 1e-8:
                self._show_pick_message(f"Auflage: {len(self.pick_samples)}/3. Abgewiesen: Punkt liegt nicht in derselben Ebene; Esc bricht ab.")
                return
        self.pick_samples.append(picked)
        self.viewer.show_selection_points([sample["point"] for sample in self.pick_samples])
        if len(self.pick_samples) == 3:
            transform = pose_matrix(fixture.reference or Pose())
            cad_points = [(transform @ np.r_[sample["point"], 1])[:3] for sample in self.pick_samples]
            try:
                reference = frame_from_points(cad_points)
            except ValueError as exc:
                self.pick_samples.pop()
                self.viewer.show_selection_points([sample["point"] for sample in self.pick_samples])
                self._show_pick_message(str(exc) + " Auflage: 2/3. Einen anderen dritten Punkt wählen.")
                return
            self._apply_reference(reference, component.component_id)
            self.viewer.reset_view()
            self._show_pick_message("Auflage: 3/3 übernommen; Spannmittel automatisch ausgerichtet, Kontaktfläche auf F-Z = 0. +Z in den Spannbock prüfen; ggf. ‚+Z umkehren‘.")
        else:
            self._show_pick_message(f"Auflage: {len(self.pick_samples)}/3. Nächsten Punkt auf derselben Ebene wählen; links ziehen dreht, Esc bricht ab.")

    def save_library(self):
        if self.loader_thread is not None or self.library_error:
            return False
        try:
            self.fixtures = self.store.save(self.fixtures)
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, "Speichern fehlgeschlagen", str(exc))
            return False
        self.dirty = False
        self._refresh_tree(self.current_fixture_id)
        self._update_actions()
        self.statusBar().showMessage(f"Bibliothek gespeichert: {self.store.path}")
        return True

    def _load_library(self):
        try:
            fixtures = self.store.load()
        except (OSError, ValueError) as exc:
            self.library_error = True
            self._update_actions()
            QtCore.QTimer.singleShot(0, lambda message=str(exc): QtWidgets.QMessageBox.warning(self, "Bibliothek nicht lesbar", message + "\n\n" + str(self.store.path)))
            return False
        self.fixtures = fixtures
        self._cancel_pick()
        self.current_fixture_id = None
        self.preview_parts.clear()
        self.visibility.clear()
        self.viewer.clear()
        self.dirty = self.library_error = False
        self._refresh_tree()
        self._update_actions()
        self.statusBar().showMessage(f"{len(fixtures)} Spannmittel in der Bibliothek")
        if self.fixture_tree.topLevelItemCount():
            self.fixture_tree.setCurrentItem(self.fixture_tree.topLevelItem(0))
        return True

    def _confirm_changes(self):
        if not self.dirty:
            return True
        choice = QtWidgets.QMessageBox.question(
            self, "Ungespeicherte Änderungen", "Änderungen an der Bibliothek speichern?",
            QtWidgets.QMessageBox.StandardButton.Save | QtWidgets.QMessageBox.StandardButton.Discard | QtWidgets.QMessageBox.StandardButton.Cancel,
            QtWidgets.QMessageBox.StandardButton.Save,
        )
        if choice == QtWidgets.QMessageBox.StandardButton.Save:
            return self.save_library()
        return choice == QtWidgets.QMessageBox.StandardButton.Discard

    def reload_library(self):
        if self.loader_thread is not None:
            return
        if self._confirm_changes():
            self._load_library()

    def closeEvent(self, event):
        if self.loader_thread is not None:
            self.close_pending = True
            self.loader_thread.requestInterruption()
            self.statusBar().showMessage("Aktuellen Import beenden, danach schließen …")
            event.ignore()
            return
        if not self._confirm_changes():
            self.close_pending = False
            event.ignore()
            return
        self.viewer.shutdown()
        super().closeEvent(event)
