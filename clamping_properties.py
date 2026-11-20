"""Bedienfelder für eine lineare Führung, Auflagebezug und Markerdefinition."""

from copy import deepcopy
from PySide6 import QtCore, QtWidgets

from clamping_markers import DICTIONARIES, dictionary_size, validate_marker
from clamping_transforms import LinearMotion, Marker, Pose, marker_base_matrix, marker_matrix, marker_pose_in_parent, matrix_pose, motion_matrix
from workcell_geometry import SUPPORT_PLATE_TOP_Z_WOKS_MM, marker_z_on_support_plate_mm
from clamping_mounting import mounting_z_mm
from clamping_ui import tooltip_text, wrap_tooltips
from clamping_icons import icon_button


def number(suffix=" mm"):
    result = QtWidgets.QDoubleSpinBox()
    result.setRange(-1e6, 1e6)  # Eingabebereich, keine zugesagte physische Weggrenze.
    result.setDecimals(3)
    result.setSuffix(suffix)
    result.setKeyboardTracking(False)
    result.setMinimumHeight(result.sizeHint().height())
    return result


class PoseEditor(QtWidgets.QWidget):
    changed = QtCore.Signal()

    def __init__(self):
        super().__init__()
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.values = []
        for index, label in enumerate(("X", "Y", "Z", "Rx", "Ry", "Rz")):
            column, row = (index % 3) * 2, index // 3
            grid.addWidget(QtWidgets.QLabel(label), row, column)
            spin = number("")
            spin.setToolTip("Position in mm" if index < 3 else "Winkel in Grad; Rotation Rz · Ry · Rx")
            spin.setMinimumWidth(90)
            spin.setMinimumHeight(spin.sizeHint().height())
            spin.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)
            if index >= 3:
                spin.setRange(-360, 360)
            grid.addWidget(spin, row, column + 1)
            grid.setColumnStretch(column + 1, 1)
            self.values.append(spin)
            spin.valueChanged.connect(self.changed)
        grid.addWidget(QtWidgets.QLabel("mm"), 0, 6)
        grid.addWidget(QtWidgets.QLabel("°"), 1, 6)
        self.setMinimumHeight(grid.minimumSize().height())
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)

    def set_pose(self, pose):
        blockers = [QtCore.QSignalBlocker(spin) for spin in self.values]
        for spin, value in zip(self.values, (*pose.position_mm, *pose.rotation_deg)):
            spin.setValue(value)

    def pose(self):
        values = [spin.value() for spin in self.values]
        return Pose(tuple(values[:3]), tuple(values[3:]))


class MountingChoice(QtWidgets.QWidget):
    """Benannte Auflage mit optionalem signierten Offset in mm."""

    def __init__(self):
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons = {}
        for key, text, hint in (
            ("support_plate", "Spannplatte", f"Die Kontaktfläche liegt direkt auf der viereckigen Spannplatte. Bestehender Aufbaubezug: WOKS-Z = {SUPPORT_PLATE_TOP_Z_WOKS_MM:g} mm."),
            ("substrate", "Substrat", "Die Kontaktfläche liegt auf der Substratoberseite. Deren tatsächliche Dicke wird bei der Bildprüfung zusätzlich berücksichtigt."),
            ("support_plate_offset", "Offset von Spannplatte", "Die Kontaktfläche liegt um den eingegebenen Offset über oder unter der Spannplattenoberseite. Positiv = nach oben, negativ = nach unten. Die Substratdicke wird in diesem Modus nicht zusätzlich addiert."),
        ):
            button = QtWidgets.QRadioButton(text)
            button.setToolTip(hint)
            button.setAccessibleName(text)
            self.group.addButton(button)
            self.buttons[key] = button
            layout.addWidget(button)
            button.toggled.connect(self._update_offset_state)
        self.offset = number("")
        self.offset.setMinimumWidth(112)
        self.offset.setMaximumWidth(130)
        self.offset.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)
        self.offset.setToolTip("Offset der Kontaktfläche relativ zur Spannplattenoberseite in mm. WOKS-Z der Auflage = Spannplattenoberseite + Offset. Die lokale Markerpose bleibt unverändert; Substratdicke wird hier nicht addiert.")
        self.offset_row = QtWidgets.QWidget()
        self.offset_row.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)
        row = QtWidgets.QHBoxLayout(self.offset_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QtWidgets.QLabel("Offset"))
        row.addWidget(self.offset)
        self.offset_unit = QtWidgets.QLabel("mm")
        self.offset_unit.setFixedWidth(self.offset_unit.fontMetrics().horizontalAdvance("mm") + 4)
        row.addWidget(self.offset_unit)
        row.addStretch()
        layout.addWidget(self.offset_row)
        self._update_offset_state()

    def _update_offset_state(self):
        if hasattr(self, "offset"):
            self.offset.setEnabled(self.value() == "support_plate_offset")
            self.offset_row.setVisible(self.value() != "substrate")

    def value(self):
        return next((key for key, button in self.buttons.items() if button.isChecked()), None)

    def set_value(self, surface, offset_mm=0.0):
        self.offset.setValue(offset_mm)
        self.group.setExclusive(False)
        for key, button in self.buttons.items():
            button.setChecked(key == surface)
        self.group.setExclusive(True)
        self._update_offset_state()


class ClampingProperties(QtCore.QObject):
    motion_changed = QtCore.Signal(str, object)
    reference_changed = QtCore.Signal(object, object)
    marker_changed = QtCore.Signal(object)
    marker_live_changed = QtCore.Signal(object)
    selection_requested = QtCore.Signal(str)
    reference_flip_requested = QtCore.Signal()
    image_test_changed = QtCore.Signal(object, bool, float)
    hierarchy_changed = QtCore.Signal(str, object)
    mounting_preview_changed = QtCore.Signal()

    def __init__(self, tabs):
        super().__init__(tabs)
        self.fixture = None
        self.updating = False
        self.motion_page, layout = self._page(tabs, "Teilkomponenten")
        columns = QtWidgets.QHBoxLayout()
        layout.addLayout(columns)
        self.component_tree = QtWidgets.QTreeWidget()
        self.component_tree.setHeaderLabels(["Baugruppe"])
        self.component_tree.setMinimumWidth(170)
        self.component_tree.setMaximumWidth(290)
        self.component_tree.currentItemChanged.connect(self._tree_component_selected)
        columns.addWidget(self.component_tree, 1)
        self.motion_settings = QtWidgets.QGroupBox("Komponente auswählen")
        layout = QtWidgets.QVBoxLayout(self.motion_settings)
        columns.addWidget(self.motion_settings, 2)
        self.component_combo = QtWidgets.QComboBox()
        self.component_combo.currentIndexChanged.connect(self._component_selected)
        self.component_combo.hide()  # Gleicher Auswahlweg wie bisher, jetzt über den Baum.
        self.component_combo.setParent(self.motion_page)
        parent_row = QtWidgets.QHBoxLayout()
        parent_row.addWidget(QtWidgets.QLabel("Untergeordnet unter"))
        self.component_parent = QtWidgets.QComboBox()
        self._compact_combo(self.component_parent)
        self.component_parent.setToolTip("Organisatorische Zugehörigkeit in der Baugruppe. Führungen bleiben wie bisher entlang der ursprünglichen CAD-Achsen; Elternbewegungen werden nicht vererbt.")
        self.component_parent.currentIndexChanged.connect(self._parent_changed)
        parent_row.addWidget(self.component_parent, 1)
        layout.addLayout(parent_row)
        layout.addWidget(QtWidgets.QLabel("Führung entlang der ursprünglichen CAD-Achsen"))
        row = QtWidgets.QHBoxLayout()
        self.movable = QtWidgets.QCheckBox("Linear verschiebbar")
        self.axis = QtWidgets.QComboBox()
        self.axis.addItems(["X", "Y", "Z"])
        self.offset = number()
        row.addWidget(self.movable)
        row.addWidget(self.axis)
        row.addWidget(QtWidgets.QLabel("Weg ab CAD-Ausgangslage"))
        row.addWidget(self.offset)
        layout.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        self.limits = QtWidgets.QCheckBox("Weggrenzen verwenden")
        self.minimum, self.maximum = number(), number()
        row.addWidget(self.limits)
        row.addWidget(QtWidgets.QLabel("Min"))
        row.addWidget(self.minimum)
        row.addWidget(QtWidgets.QLabel("Max"))
        row.addWidget(self.maximum)
        layout.addLayout(row)
        self.motion_apply = self._button(layout, "Führung / Grenzen übernehmen", self.apply_motion)
        self.motion_apply.setToolTip("Nach dem Anlegen der Führung wirkt die Wegangabe direkt in der Vorschau. Grenzen sind selbst festzulegen; es erfolgt keine Kollisionsprüfung.")
        self.offset.valueChanged.connect(self._offset_changed)
        self.limits.toggled.connect(self._limits_enabled)
        self._limits_enabled(False)
        layout.addStretch()

        self.reference_page, page_layout = self._page(tabs, "3–5 Auflage / Ursprung")
        reference_columns = QtWidgets.QHBoxLayout()
        page_layout.addLayout(reference_columns)
        layout = self._section(reference_columns, 2)
        row = self._heading(layout, "3. Auflagebezug / Ursprung", "Der XY-Nullpunkt kann frei gewählt werden. Wenn das CAD-System bereits passt, genügt ‚Bezug übernehmen‘ ohne numerische Änderung. Für die Höhenberechnung muss F-Z = 0 auf der tatsächlichen unteren Kontaktfläche liegen und +Z in das Spannmittel zeigen. Eine Bezugskorrektur erhält die physische Lage des Markers am CAD-Modell. Rotation: Rz · Ry · Rx.")
        self.reference_status = QtWidgets.QLabel()
        row.addStretch()
        row.addWidget(self.reference_status)
        self.reference_pose = PoseEditor()
        layout.addWidget(self.reference_pose)
        self.reference_parent = QtWidgets.QComboBox()
        self._compact_combo(self.reference_parent)
        self.reference_parent.setToolTip("Feste Komponente, an der die Kontaktfläche liegt. Ein numerischer Bezug ohne Trägerzuordnung ist ebenfalls möglich.")
        layout.addWidget(self.reference_parent)
        row = QtWidgets.QHBoxLayout()
        self.reference_apply = self._button(None, "Bezug übernehmen", self.apply_reference)
        self.reference_pick = self._button(None, "3 Auflagepunkte wählen", lambda: self.selection_requested.emit("reference"))
        self.reference_flip = self._button(None, "+Z umkehren", lambda: self.reference_flip_requested.emit())
        self.reference_pick.setToolTip("Drei Punkte auf derselben ebenen Kontaktfläche einer festen Komponente wählen. P1 = Ursprung, P1→P2 = +X; P3 bestimmt die Ebene. +Z danach prüfen. Ziehen dreht das Modell, Esc bricht ab.")
        self.reference_flip.setToolTip("Kehrt Y und Z des Bezugssystems um; X bleibt gleich. +Z soll von der Auflage in das Spannmittel zeigen.")
        for button in (self.reference_apply, self.reference_pick, self.reference_flip):
            row.addWidget(button)
        layout.addLayout(row)
        layout = self._section(reference_columns, 1)
        row = self._heading(layout, "4. Auflage", "Worauf steht das Spannmittel im realen Aufbau? Diese Wahl kann nachträglich geändert werden. Spannplattenhöhe und ggf. Substratdicke werden nur für die WOKS-Höhe addiert, nicht in die lokale CAD- oder Markerpose.")
        self.mounting_surface = MountingChoice()
        layout.addWidget(self.mounting_surface)
        self.substrate_preview = number("")
        self.substrate_preview.setRange(0, 1e6)
        self.substrate_preview.setSpecialValueText("offen")
        self.substrate_preview.setFixedWidth(105)
        self.substrate_preview.setToolTip("Substratdicke in mm ausschließlich für diese schematische Vorschau. Wird nicht als Aufnahmedicke gespeichert oder an die Messpipeline übergeben; dort weiterhin die tatsächliche Dicke eingeben. Bei ‚offen‘ ist auch die dargestellte Dicke schematisch.")
        self.substrate_preview_row = QtWidgets.QWidget()
        preview_row = QtWidgets.QHBoxLayout(self.substrate_preview_row)
        preview_row.setContentsMargins(0, 0, 0, 0)
        preview_row.addWidget(QtWidgets.QLabel("Dicke (Vorschau)"))
        preview_row.addWidget(self.substrate_preview)
        preview_row.addWidget(QtWidgets.QLabel("mm"))
        preview_row.addStretch()
        layout.addWidget(self.substrate_preview_row)
        layout.addStretch()
        for button in self.mounting_surface.buttons.values():
            button.toggled.connect(self._mounting_preview)
        self.mounting_surface.offset.valueChanged.connect(self._mounting_preview)
        self.substrate_preview.valueChanged.connect(self._mounting_preview)
        layout = self._section(page_layout)
        row = self._heading(layout, "5. Im MainGUI testen", "Hier wird nur festgelegt, ob dieser gespeicherte Typ im separaten Bildtest verwendet wird. Keine weitere Platzierung und kein Start einer Messung. Montage übernehmen, Bibliothek speichern, dann im MainGUI ‚Bibliothek im Bild prüfen‘ wählen. Geometrieänderungen nehmen die Aktivierung zurück.")
        self.image_test_enabled = QtWidgets.QCheckBox("Bildtest aktiv")
        self.image_test_enabled.setToolTip("Diesen Bibliothekseintrag für ‚Bibliothek im Bild prüfen‘ verwenden. Mit ‚Montage / Bildtest übernehmen‘ anwenden, dann die Bibliothek speichern.")
        row.addWidget(self.image_test_enabled)
        row.addStretch()
        self.image_test_apply = self._button(None, "Montage / Bildtest übernehmen", lambda: self.image_test_changed.emit(self.mounting_surface.value(), self.image_test_enabled.isChecked(), self.mounting_surface.offset.value()))
        row.addWidget(self.image_test_apply)
        page_layout.addStretch()

        self.marker_page, layout = self._page(tabs, "1–2 Marker")
        # Marker zuerst im Ablauf; vorhandene Allgemein-/Geometrie-/Bewegungsreiter behalten.
        tabs.tabBar().moveTab(tabs.indexOf(self.marker_page), tabs.indexOf(self.reference_page))
        columns = QtWidgets.QHBoxLayout()
        layout.addLayout(columns)
        definition = QtWidgets.QGroupBox()
        definition_layout = QtWidgets.QVBoxLayout(definition)
        definition_layout.setContentsMargins(8, 6, 8, 6)
        definition_layout.setSpacing(4)
        self._heading(definition_layout, "1. ArUco-Marker definieren", "Dictionary, ID, reale Breite ohne weißen Außenrand und Trägerdicke festlegen. Die Position in Schritt 2 beschreibt die untere Trägerfläche; die bedruckte Fläche liegt um die Dicke entlang Marker-+Z darüber. Alte Einträge beginnen mit 0 mm.")
        form = QtWidgets.QFormLayout()
        definition_layout.addLayout(form)
        self.dictionary = QtWidgets.QComboBox()
        self._compact_combo(self.dictionary)
        self.dictionary.addItem("Dictionary auswählen …", None)
        for name in DICTIONARIES:
            self.dictionary.addItem(name, name)
        self.marker_id = QtWidgets.QSpinBox()
        self.marker_id.setRange(-1, -1)
        self.marker_id.setSpecialValueText("ID offen")
        self.dictionary.currentIndexChanged.connect(self._dictionary_changed)
        self.width = number()
        self.width.setMinimum(0)
        self.width.setSpecialValueText("Markerbreite offen")
        self.width.setToolTip("Reale Breite des quadratischen Markers einschließlich schwarzem Markerrand, ohne weißen Außenrand, in mm.")
        self.thickness = number()
        self.thickness.setMinimum(0)
        self.thickness.setToolTip("Gesamte Dicke zwischen Kontaktfläche am Spannmittel und bedruckter Markerfläche, in mm. Wird entlang der lokalen Marker-Normale addiert und in Vorschau und Homographiehöhe berücksichtigt. 0 mm erhält die bisherige Markerposition.")
        form.addRow("Dictionary", self.dictionary)
        form.addRow("ID", self.marker_id)
        form.addRow("Breite", self.width)
        form.addRow("Trägerdicke", self.thickness)
        self.marker_define = self._button(definition_layout, "Definition übernehmen", self.define_marker)
        definition_layout.addStretch()
        columns.addWidget(definition, 1)
        position = QtWidgets.QGroupBox()
        position_layout = QtWidgets.QVBoxLayout(position)
        position_layout.setContentsMargins(8, 6, 8, 6)
        position_layout.setSpacing(4)
        self._heading(position_layout, "2. Marker platzieren · live", "Mitte der unteren Marker-Trägerfläche und Orientierung relativ zum aktuellen Spannmittelbezug F. +Z zeigt zur bedruckten Fläche. Nach dem Definieren werden bestätigte Positions-/Winkelwerte und Trägerwechsel sofort angewendet; die Bibliothek danach speichern. Bei einer Ursprungsänderung bleibt die Lage am Modell erhalten.")
        self.marker_parent = QtWidgets.QComboBox()
        self._compact_combo(self.marker_parent)
        self.marker_parent.setToolTip("An welcher Komponente sitzt der Marker? Bei einer Backenmontage folgt er deren gespeichertem Verfahrweg.")
        position_layout.addWidget(self.marker_parent)
        self.marker_pose = PoseEditor()
        pose_row = QtWidgets.QHBoxLayout()
        pose_row.addWidget(self.marker_pose, 1)
        self.marker_pick = icon_button("surface", "Oberfläche für die untere Marker-Trägerfläche wählen")
        self.marker_pick.clicked.connect(lambda: self.selection_requested.emit("marker"))
        self.marker_pick.setToolTip("Einen Punkt auf einer sichtbaren Körperfläche anklicken. Die untere Trägerfläche wird dort platziert; die Trägerdicke kommt entlang der Normale dazu. Bei bestehender Markerdefinition wird die Platzierung sofort angewendet.")
        pose_row.addWidget(self.marker_pick, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        position_layout.addLayout(pose_row)
        self.marker_pose.changed.connect(self._live_marker)
        self.marker_parent.currentIndexChanged.connect(self._live_marker)
        row = QtWidgets.QHBoxLayout()
        self.marker_apply = self._button(None, "Marker übernehmen", self.apply_marker)
        self.marker_apply.setToolTip("Für einen bereits definierten Marker wirken Position, Winkel und Trägerwahl automatisch. Dieser Button übernimmt die aktuelle Platzierung auch ausdrücklich. Die Typdefinition links mit ‚Definition übernehmen‘ bestätigen.")
        self.marker_remove = self._button(None, "Entfernen", lambda: self.marker_changed.emit(None))
        self.marker_remove.setToolTip("Entfernt die Markerdefinition und ihre Platzierung aus diesem Spannmittel. CAD-Komponenten bleiben erhalten.")
        for button in (self.marker_apply, self.marker_remove):
            row.addWidget(button)
        position_layout.addLayout(row)
        self.marker_status = QtWidgets.QLabel()
        self.marker_status.setWordWrap(True)
        self.marker_status.setFixedHeight(self.marker_status.fontMetrics().lineSpacing() * 2 + 6)
        self.marker_status.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        position_layout.addWidget(self.marker_status)
        columns.addWidget(position, 2)
        layout.addStretch()
        wrap_tooltips(tabs)

    @staticmethod
    def _section(layout, stretch=0):
        box = QtWidgets.QGroupBox()
        result = QtWidgets.QVBoxLayout(box)
        result.setContentsMargins(8, 5, 8, 5)
        result.setSpacing(4)
        layout.addWidget(box, stretch)
        return result

    @staticmethod
    def _page(tabs, title):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)
        tabs.addTab(page, title)
        return page, layout

    @staticmethod
    def _compact_combo(combo):
        combo.setMinimumContentsLength(12)
        combo.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        combo.setMinimumWidth(120)

    @staticmethod
    def _heading(layout, title, tooltip):
        row = QtWidgets.QHBoxLayout()
        label = QtWidgets.QLabel(title)
        label.setStyleSheet("font-weight: 600;")
        label.setToolTip(tooltip)
        row.addWidget(label)
        help_button = QtWidgets.QToolButton()
        help_button.setText("?")
        help_button.setAutoRaise(True)
        help_button.setFixedSize(22, 22)
        help_button.setToolTip(tooltip)
        help_button.setAccessibleName("Hilfe: " + title)
        row.addWidget(help_button)
        layout.addLayout(row)
        return row

    @staticmethod
    def _button(layout, text, callback):
        button = QtWidgets.QPushButton(text)
        button.clicked.connect(callback)
        if layout is not None:
            layout.addWidget(button)
        return button

    def sync(self, fixture, selected_component_id=None, enabled=True):
        self.updating = True
        old_component = self.component_combo.currentData()
        if (fixture.type_id if fixture else None) != (self.fixture.type_id if self.fixture else None):
            self.substrate_preview.setValue(0)
        self.fixture = fixture
        self.component_combo.clear()
        self.reference_parent.clear()
        self.reference_parent.addItem("Numerischer Bezug ohne Komponentenzuordnung", None)
        self.marker_parent.clear()
        self.marker_parent.addItem("Am festen Spannmittelbezug / CAD montiert", None)
        if fixture is not None:
            for component in fixture.components:
                self.component_combo.addItem(component.name, component.component_id)
                self.marker_parent.addItem(f"Marker an: {component.name}", component.component_id)
                if component.motion is None:
                    self.reference_parent.addItem(f"Auflage an: {component.name}", component.component_id)
            index = self.component_combo.findData(selected_component_id or old_component)
            self.component_combo.setCurrentIndex(max(0, index))
            self.reference_pose.set_pose(fixture.reference or Pose())
            self.reference_parent.setCurrentIndex(max(0, self.reference_parent.findData(fixture.reference_component_id)))
        self.reference_status.setText(
            "Bezug festgelegt"
            if fixture and fixture.reference else
            "Bezug noch offen"
        )
        self.reference_status.setToolTip("F-Z = 0 ist die untere Kontaktfläche. Die dargestellte Ebene ist schematisch. Ohne festgelegten Kontaktbezug ist keine absolute WOKS-Markerhöhe bestätigt.")
        self.mounting_surface.set_value(fixture.mounting_surface if fixture else None, fixture.mounting_offset_mm if fixture else 0.0)
        self.image_test_enabled.setChecked(bool(fixture and fixture.use_for_image_test))
        marker = fixture.marker if fixture else None
        self.dictionary.setCurrentIndex(max(0, self.dictionary.findData(marker.dictionary if marker else None)))
        self._dictionary_changed()
        self.marker_id.setValue(marker.marker_id if marker else -1)
        self.width.setValue(marker.width_mm if marker else 0)
        self.thickness.setValue(marker.thickness_mm if marker else 0)
        self.marker_parent.setCurrentIndex(max(0, self.marker_parent.findData(marker.parent_component_id if marker else None)))
        self.marker_pose.set_pose(matrix_pose(marker_base_matrix(fixture)) if marker else Pose())
        self._rebuild_component_tree()
        self.update_marker_status()
        self.updating = False
        self._component_selected()
        wrap_tooltips(self.parent())
        for page in (self.reference_page, self.marker_page):
            page.setEnabled(enabled and fixture is not None)
        self.motion_page.setEnabled(enabled and fixture is not None and bool(fixture.components))
        self._mounting_preview()

    def _rebuild_component_tree(self):
        blocker = QtCore.QSignalBlocker(self.component_tree)
        self.component_tree.clear()
        if self.fixture is None:
            return
        root = QtWidgets.QTreeWidgetItem([self.fixture.name])
        self.component_tree.addTopLevelItem(root)
        items = {}
        for component in self.fixture.components:
            # Wiederholten Gruppennamen nur in dieser kompakten Ansicht kürzen;
            # Quelldaten, Einstellungsüberschrift und Tooltip behalten den Namen.
            prefix = self.fixture.name + "_"
            label = component.name[len(prefix):] if component.name.casefold().startswith(prefix.casefold()) else component.name
            item = QtWidgets.QTreeWidgetItem([label or component.name])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, component.component_id)
            role = "linear " + component.motion.axis if component.motion else "fest"
            item.setToolTip(0, tooltip_text(f"{component.name} · {role}\nOrganisatorische Baugruppe; CAD-Achsen und Bewegungen bleiben unverändert."))
            items[component.component_id] = item
        for component in self.fixture.components:
            items.get(component.parent_component_id, root).addChild(items[component.component_id])
        self.component_items = items
        self.component_tree.expandAll()

    def _tree_component_selected(self, item, previous=None):
        if not self.updating:
            component_id = item.data(0, QtCore.Qt.ItemDataRole.UserRole) if item else None
            self.component_combo.setCurrentIndex(self.component_combo.findData(component_id))

    def _parent_changed(self):
        component = self.current_component()
        if not self.updating and component:
            self.hierarchy_changed.emit(component.component_id, self.component_parent.currentData())

    def _mounting_preview(self):
        mode = self.mounting_surface.value()
        self.substrate_preview.setEnabled(mode == "substrate")
        self.substrate_preview_row.setVisible(mode == "substrate")
        if not self.updating:
            self.mounting_preview_changed.emit()

    def _component_selected(self):
        if self.updating:
            return
        self.updating = True
        component = self.current_component()
        self.motion_settings.setVisible(component is not None)
        self.motion_settings.setTitle(component.name if component else "Komponente auswählen")
        self.component_parent.clear()
        self.component_parent.addItem("Direkt in der Baugruppe", None)
        if component:
            # Eigene Nachkommen dürfen nicht als Eltern angeboten werden.
            descendants = {component.component_id}
            while True:
                found = descendants | {c.component_id for c in self.fixture.components if c.parent_component_id in descendants}
                if found == descendants:
                    break
                descendants = found
            for candidate in self.fixture.components:
                if candidate.component_id not in descendants:
                    self.component_parent.addItem(candidate.name, candidate.component_id)
            self.component_parent.setCurrentIndex(max(0, self.component_parent.findData(component.parent_component_id)))
            blocker = QtCore.QSignalBlocker(self.component_tree)
            self.component_tree.setCurrentItem(self.component_items[component.component_id])
        motion = component.motion if component else None
        self.movable.setChecked(motion is not None)
        self.axis.setCurrentText(motion.axis if motion else "X")
        self.offset.setRange(-1e6, 1e6)
        self.offset.setValue(motion.offset_mm if motion else 0)
        self.limits.setChecked(motion is not None and motion.minimum_mm is not None)
        self.minimum.setValue(motion.minimum_mm if motion and motion.minimum_mm is not None else 0)
        self.maximum.setValue(motion.maximum_mm if motion and motion.maximum_mm is not None else 0)
        if motion and motion.minimum_mm is not None:
            self.offset.setRange(motion.minimum_mm, motion.maximum_mm)
        self.updating = False

    def current_component(self):
        if self.fixture is None:
            return None
        return next((c for c in self.fixture.components if c.component_id == self.component_combo.currentData()), None)

    def _limits_enabled(self, enabled):
        self.minimum.setEnabled(enabled)
        self.maximum.setEnabled(enabled)

    def _offset_changed(self):
        component = self.current_component()
        if self.updating or component is None or component.motion is None:
            return
        old = component.motion
        self.motion_changed.emit(component.component_id, LinearMotion(old.axis, self.offset.value(), old.minimum_mm, old.maximum_mm))

    def apply_motion(self):
        component = self.current_component()
        if component is None:
            return
        try:
            motion = LinearMotion(self.axis.currentText(), self.offset.value(), self.minimum.value() if self.limits.isChecked() else None, self.maximum.value() if self.limits.isChecked() else None) if self.movable.isChecked() else None
            motion_matrix(motion)
            self.motion_changed.emit(component.component_id, motion)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self.motion_page, "Ungültige Führung", str(exc))

    def apply_reference(self):
        self.reference_changed.emit(self.reference_pose.pose(), self.reference_parent.currentData())

    def _dictionary_changed(self):
        name = self.dictionary.currentData()
        self.marker_id.setMaximum(dictionary_size(name) - 1 if name else -1)

    def define_marker(self):
        """Schritt 1 ändert Metadaten, nicht die bestehende CAD-Markerbeziehung."""
        if self.fixture is None:
            return
        marker = deepcopy(self.fixture.marker)
        if marker is None:
            marker = Marker(self.dictionary.currentData(), self.marker_id.value(), self.width.value(),
                            marker_pose_in_parent(self.fixture, Pose(), None), None)
        else:
            marker.dictionary = self.dictionary.currentData()
            marker.marker_id = self.marker_id.value()
            marker.width_mm = self.width.value()
        marker.thickness_mm = self.thickness.value()
        try:
            validate_marker(marker)
            self.marker_changed.emit(marker)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self.marker_page, "Markerdefinition unvollständig", str(exc))

    def apply_marker(self):
        if self.fixture is None:
            return
        try:
            marker = deepcopy(self.fixture.marker)
            if marker is None:
                marker = Marker(self.dictionary.currentData(), self.marker_id.value(), self.width.value(), Pose(), thickness_mm=self.thickness.value())
            marker.parent_component_id = self.marker_parent.currentData()
            marker.pose_in_parent = marker_pose_in_parent(self.fixture, self.marker_pose.pose(), marker.parent_component_id)
            validate_marker(marker)
            self.marker_changed.emit(marker)
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self.marker_page, "Markerdefinition unvollständig", str(exc))

    def _live_marker(self):
        if self.updating or self.fixture is None or self.fixture.marker is None:
            return
        # Nicht bestätigte Dictionary-/Maßeingaben aus Schritt 1 nicht mitziehen.
        marker = deepcopy(self.fixture.marker)
        marker.parent_component_id = self.marker_parent.currentData()
        marker.pose_in_parent = marker_pose_in_parent(self.fixture, self.marker_pose.pose(), marker.parent_component_id)
        self.marker_live_changed.emit(marker)

    def update_marker_status(self):
        marker = self.fixture.marker if self.fixture else None
        if marker:
            transform = marker_matrix(self.fixture)
            parallel = abs(abs(transform[2, 2]) - 1) < 1e-8
            orientation = ("parallel" if transform[2, 2] > 0 else "umgedreht") if parallel else "geneigt"
            if self.fixture.reference:
                height = float(transform[2, 3])
                world_z = marker_z_on_support_plate_mm(height)
                if self.fixture.mounting_surface == "support_plate_offset":
                    base_z = mounting_z_mm(self.fixture, 0)
                    offset = self.fixture.mounting_offset_mm
                    self.marker_status.setText(f"h = {height:.3f} mm · WOKS-Z = {base_z + height:.3f} mm\nOffset {offset:+.3f} mm · " + orientation)
                    self.marker_status.setToolTip(f"WOKS-Z der Markermitte = {SUPPORT_PLATE_TOP_Z_WOKS_MM:g} mm Spannplattenoberseite + ({offset:g} mm) Auflage-Offset + ({height:g} mm) lokale Markerhöhe. Der Offset verschiebt die Auflageebene, nicht die lokale CAD- oder Markerpose. Substratdicke wird nicht zusätzlich addiert.")
                    return
                if self.fixture.mounting_surface == "substrate":
                    self.marker_status.setText(f"h = {height:.3f} mm\nWOKS-Z = {world_z:.3f} mm + d · " + orientation)
                    self.marker_status.setToolTip(f"Lokale Höhe über der Kontaktfläche: {height:.3f} mm. Bei Substratauflage: WOKS-Z = {SUPPORT_PLATE_TOP_Z_WOKS_MM:g} mm + tatsächliche Substratdicke der Aufnahme + lokale Höhe. Eine reine Z-Homographie benötigt einen horizontalen Marker.")
                    return
                self.marker_status.setText(
                    f"h = {height:.3f} mm · WOKS-Z = {world_z:.3f} mm\n"
                    + "bei Spannplattenauflage · " + orientation
                )
                self.marker_status.setToolTip(f"Lokale Höhe über der Kontaktfläche: {height:.3f} mm. Nur bei direkter Montage auf der Spannplatte gilt WOKS-Z = {SUPPORT_PLATE_TOP_Z_WOKS_MM:g} mm + lokale Höhe. Der Zellenwert ist der bisherige Modellstand. Zusatzplatten sind nicht enthalten.")
            else:
                self.marker_status.setText("Marker definiert · Auflagebezug noch offen")
                self.marker_status.setToolTip("Schritte 1 und 2 können vor dem Bezug erfolgen. Vor dem Bildtest unter Schritt 3 die tatsächliche untere Kontaktfläche festlegen; bis dahin ist F = CAD nur die Vorschauannahme.")
        else:
            self.marker_status.setText("Noch kein Marker definiert")
            self.marker_status.setToolTip("Zuerst Dictionary, ID und Breite in Schritt 1 übernehmen, danach den Marker in Schritt 2 platzieren.")
