"""Nativer GUI-/Picking-Test mit temporärer Bibliothek, ohne Kamera/Rhino.

Separat starten: python tests/check_clamping_gui.py [--hidpi]
Öffnet kurz ein Fenster, erzeugt Screenshots im Temp-Ordner und schließt es.
"""

import os
from pathlib import Path
import sys
import tempfile
import traceback
from unittest.mock import patch

if "--hidpi" in sys.argv:
    os.environ["QT_SCALE_FACTOR"] = "1.5"
os.environ["QT_API"] = "pyside6"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pyvista as pv
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from clamping_editor import ClampingManagementWindow
from clamping_measurement import point_distance
from clamping_transforms import LinearMotion, Pose, component_matrix, marker_matrix, pose_matrix


app = QtWidgets.QApplication([])
app.setFont(QtGui.QFont("Segoe UI", 10))
app.setQuitOnLastWindowClosed(False)
print("SCREEN", app.primaryScreen().devicePixelRatio(), app.primaryScreen().logicalDotsPerInch(), "FONT", app.font().pointSizeF(), flush=True)
temporary = tempfile.TemporaryDirectory()
root = Path(temporary.name)
path = root / "library" / "library.json"
window = ClampingManagementWindow(path)
window.show()
window.load_test_fixture()
errors = []
sys.excepthook = lambda kind, value, traceback: errors.append(str(value))
phase = 0


def pixel_for(world):
    renderer = window.viewer.plotter.renderer
    renderer.SetWorldPoint(*world, 1)
    renderer.WorldToDisplay()
    x, y, _ = renderer.GetDisplayPoint()
    widget = window.viewer.plotter.interactor
    width, height = window.viewer.plotter.render_window.GetSize()
    return QtCore.QPoint(round(x * widget.width() / width), round((height - 1 - y) * widget.height() / height))


def drag(modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
    widget = window.viewer.plotter.interactor
    start = QtCore.QPoint(widget.width() // 2, widget.height() // 2)
    end = start + QtCore.QPoint(50, 25)
    QtTest.QTest.mousePress(widget, QtCore.Qt.MouseButton.LeftButton, modifiers, start)
    QtTest.QTest.mouseMove(widget, end, 30)
    QtTest.QTest.mouseRelease(widget, QtCore.Qt.MouseButton.LeftButton, modifiers, end)


def camera_values():
    camera = window.viewer.plotter.camera
    return np.array([camera.position, camera.focal_point, camera.up], dtype=float)


def check_rotated_support_selection():
    """Echter STEP-Bock, räumlich gedreht; tatsächliche Qt-Klicks auf die Unterseite."""
    fixture = window.current_fixture
    base, jaw = fixture.components
    # Nutzerkonfiguration reproduzieren: Führung versehentlich am Bock.
    base.motion = LinearMotion("Y", -80, -130, 0)
    window._update_transforms()
    window._start_pick("reference")
    with patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.StandardButton.No):
        window._surface_picked({"point": (-70, -150, 0), "normal": (0, 0, -1), "component_id": base.component_id})
    assert not window.pick_samples and window.viewer.selection_mode == "reference"
    with patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.StandardButton.Yes):
        window._surface_picked({"point": (-70, -150, 0), "normal": (0, 0, -1), "component_id": base.component_id})
    assert base.motion.offset_mm == -80, "Dialog darf eine gespeicherte Führung nicht still ändern"
    assert window.viewer.selection_mode is None and window.tabs.currentWidget() is window.properties.motion_page
    assert window.properties.current_component() is base
    window.properties.movable.setChecked(False)
    window.properties.apply_motion()
    assert base.motion is None
    window._apply_reference(Pose((15, -27, 8), (23, -31, 47)))
    old_frame = pose_matrix(fixture.reference)
    display_from_cad = np.linalg.inv(old_frame)
    points_cad = np.array([[-70, -70, 0], [70, -70, 0], [-70, 70, 0]], dtype=float)
    points_display = (display_from_cad @ np.column_stack([points_cad, np.ones(3)]).T).T[:, :3]
    center = (display_from_cad @ [0, 0, 0, 1])[:3]
    window.viewer.plotter.camera_position = [center - display_from_cad[:3, 2] * 500, center, display_from_cad[:3, 1]]
    window.viewer.plotter.enable_parallel_projection()
    window.viewer.plotter.reset_camera()
    window.tabs.setCurrentWidget(window.properties.reference_page)
    app.processEvents()
    button = next(b for b in window.findChildren(QtWidgets.QPushButton) if b.text() == "3 Auflagepunkte wählen")
    button.click()
    assert window.viewer.selection_mode == "reference"
    widget = window.viewer.plotter.interactor
    source_points = [part.mesh.points.copy() for part in window.viewer.parts]
    picked_cad = []
    for index, point in enumerate(points_display):
        pixel = pixel_for(point)
        picked = window.viewer.pick_surface(pixel.x(), pixel.y())
        print("ROTATED SUPPORT PICK", index + 1, picked, flush=True)
        assert picked is not None
        picked_cad.append((old_frame @ [*picked["point"], 1])[:3])
        QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, pixel)
        assert len(window.pick_samples) == (index + 1 if index < 2 else 0), window.statusBar().currentMessage()
        if index == 0:
            # Derselbe Punkt darf den Zähler nicht erhöhen.
            QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, pixel)
            assert len(window.pick_samples) == 1
        if index == 1:
            # Ein kollinearer dritter Punkt erhält die beiden gültigen Punkte.
            mid = (np.asarray(window.pick_samples[0]["point"]) + window.pick_samples[1]["point"]) / 2
            window._surface_picked({"point": tuple(mid), "normal": picked["normal"], "component_id": base.component_id})
            assert len(window.pick_samples) == 2 and window.viewer.selection_mode == "reference"
    assert window.viewer.selection_mode is None, window.statusBar().currentMessage()
    np.testing.assert_allclose(pose_matrix(fixture.reference)[:3, 2], [0, 0, 1], atol=1e-7)
    assert fixture.reference_component_id == fixture.components[0].component_id
    assert abs(fixture.reference.position_mm[2]) < 1e-7
    for component, actor, part, source in zip(fixture.components, window.viewer.actors, window.viewer.parts, source_points):
        np.testing.assert_allclose(actor.user_matrix, component_matrix(fixture, component), atol=1e-10)
        np.testing.assert_array_equal(part.mesh.points, source)
    aligned = (np.linalg.inv(pose_matrix(fixture.reference)) @ np.column_stack([picked_cad, np.ones(3)]).T).T
    np.testing.assert_allclose(aligned[:, 2], 0, atol=1e-7)
    np.testing.assert_allclose(aligned[0, :3], 0, atol=1e-7)
    assert aligned[1, 0] > 0
    np.testing.assert_allclose(aligned[1, 1], 0, atol=1e-7)
    assert "3/3" in window.measurement_label.text()
    window._start_pick("reference")
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key.Key_Escape)
    assert window.viewer.selection_mode is None and not window.pick_samples
    assert "beendet" in window.measurement_label.text()
    window._apply_reference(Pose())


def check_compact_pages():
    timer.stop()  # Während Tooltip-Wartezeit keine erneute Phasenfunktion starten.
    controls = window.properties
    previous_size = window.size()
    window.resize(1080, 760)
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == ["Teilkomponenten", "1–2 Marker", "3–5 Auflage / Ursprung", "Informationen"]
    for page, widgets, name in (
        (controls.motion_page, [controls.component_tree, controls.motion_settings, controls.component_parent, controls.motion_apply], "components"),
        (controls.marker_page, [controls.marker_define, controls.dictionary, controls.marker_id, controls.width, controls.thickness, controls.marker_pick, controls.marker_parent, *controls.marker_pose.values], "marker"),
        (controls.reference_page, [controls.reference_apply, controls.reference_pick, controls.reference_flip,
                                   controls.reference_parent, *controls.reference_pose.values,
                                   *controls.mounting_surface.buttons.values(), controls.mounting_surface.offset,
                                   controls.image_test_enabled, controls.image_test_apply], "reference"),
        (window.info_page, [window.name_edit, window.notes_edit, window.type_label, window.geometry_info], "information"),
    ):
        window.tabs.setCurrentWidget(page)
        app.processEvents()
        QtTest.QTest.qWait(50)
        assert not page.findChildren(QtWidgets.QScrollArea), "Eigenschaften dürfen keinen Scrollbereich benötigen"
        for widget in [*widgets, *page.findChildren(QtWidgets.QPushButton)]:
            rect = QtCore.QRect(widget.mapTo(page, QtCore.QPoint()), widget.size())
            assert page.rect().contains(rect), (name, widget, rect, page.rect())
            assert widget.isVisible(), (name, widget)
            if isinstance(widget, QtWidgets.QDoubleSpinBox):
                assert widget.height() >= widget.sizeHint().height(), (name, widget.height(), widget.sizeHint())
                editor = widget.lineEdit()
                margins = editor.textMargins()
                text_width = editor.fontMetrics().horizontalAdvance(editor.text())
                available = editor.contentsRect().width() - margins.left() - margins.right()
                assert text_width + 4 <= available, (name, editor.text(), text_width, available)
        if name == "reference":
            field = controls.mounting_surface.offset
            unit = controls.mounting_surface.offset_unit
            assert field.geometry().right() < unit.geometry().left(), (field.geometry(), unit.geometry())
        for pose in page.findChildren(type(controls.marker_pose)):
            for field in pose.values:
                assert pose.rect().contains(field.geometry()), (name, pose.rect(), field.geometry())
            for index in (0, 1, 3, 4):
                a, b = pose.values[index:index + 2]
                assert a.geometry().right() < b.geometry().left(), (name, a.geometry(), b.geometry())
        shot = Path(tempfile.gettempdir()) / f"waam_clamping_{name}_compact.png"
        assert window.tabs.grab().save(str(shot))
        print("COMPACT PAGE", name, window.size(), page.size(), shot, flush=True)
    assert window.fixture_tree.grab().save(str(Path(tempfile.gettempdir()) / "waam_clamping_marker_list.png"))
    assert controls.reference_pick.mapTo(controls.reference_page, QtCore.QPoint()).x() < controls.mounting_surface.mapTo(controls.reference_page, QtCore.QPoint()).x()
    assert window.tabs.indexOf(controls.marker_page) < window.tabs.indexOf(controls.reference_page)
    surface, offset = controls.mounting_surface.value(), controls.mounting_surface.offset.value()
    controls.mounting_surface.set_value(None)
    assert controls.mounting_surface.value() is None
    assert not controls.mounting_surface.offset.isEnabled()
    controls.mounting_surface.buttons["substrate"].click()
    assert controls.mounting_surface.value() == "substrate"
    assert not controls.mounting_surface.offset.isEnabled()
    window.tabs.setCurrentWidget(controls.reference_page)
    app.processEvents()
    assert controls.substrate_preview.isVisible()
    assert controls.reference_page.rect().contains(QtCore.QRect(controls.substrate_preview.mapTo(controls.reference_page, QtCore.QPoint()), controls.substrate_preview.size()))
    controls.mounting_surface.buttons["support_plate_offset"].click()
    assert controls.mounting_surface.offset.isEnabled()
    controls.mounting_surface.offset.setValue(-5)
    assert controls.mounting_surface.offset.value() == -5
    controls.mounting_surface.buttons["support_plate"].click()
    assert controls.mounting_surface.value() == "support_plate"
    assert not controls.mounting_surface.offset.isEnabled()
    controls.mounting_surface.set_value(surface, offset)
    window._update_mounting_preview()
    # Echter Tooltip: explizite Zeilenumbrüche statt einer überlangen Zeile.
    window.tabs.setCurrentWidget(controls.reference_page)
    app.processEvents()
    help_button = next(b for b in controls.reference_page.findChildren(QtWidgets.QToolButton) if "XY-Nullpunkt" in b.toolTip())
    assert "\n" in help_button.toolTip()
    assert max(map(len, help_button.toolTip().splitlines())) <= 64
    QtWidgets.QToolTip.showText(help_button.mapToGlobal(QtCore.QPoint(0, help_button.height())), help_button.toolTip(), help_button)
    QtTest.QTest.qWait(100)
    assert "\n" in QtWidgets.QToolTip.text()
    tips = [w for w in app.topLevelWidgets() if w.windowType() == QtCore.Qt.WindowType.ToolTip and w.isVisible() and w.width() > 0 and w.height() > 0]
    assert tips
    tip = max(tips, key=lambda w: w.width() * w.height())
    print("MULTILINE TOOLTIP", tip.size(), tip.metaObject().className(), flush=True)
    assert tip.height() > tip.fontMetrics().lineSpacing() * 2
    shot = tip.grab()
    if not shot.isNull():
        shot.save(str(Path(tempfile.gettempdir()) / "waam_clamping_tooltip.png"))
    QtWidgets.QToolTip.hideText()
    window.resize(previous_size)
    timer.start(200)


def check_hierarchy_live_marker_and_mounting():
    timer.stop()
    controls = window.properties
    fixture = window.current_fixture
    base, jaw = fixture.components
    window.tabs.setCurrentWidget(controls.motion_page)
    app.processEvents()
    assert jaw.parent_component_id == base.component_id
    root_item = controls.component_tree.topLevelItem(0)
    assert root_item.childCount() == 1
    base_item = root_item.child(0)
    assert base_item.childCount() == 1
    jaw_item = base_item.child(0)
    assert base_item.text(0) == "Bock" and jaw_item.text(0) == "Spannbacke"
    controls.component_tree.setCurrentItem(base_item)
    assert controls.current_component().component_id == base.component_id
    assert not controls.movable.isChecked() and controls.motion_settings.isVisible()
    controls.component_tree.setCurrentItem(jaw_item)
    assert controls.current_component().component_id == jaw.component_id
    assert controls.movable.isChecked() and controls.axis.currentText() == "Y"
    before = marker_matrix(fixture).copy()
    controls.component_parent.setCurrentIndex(controls.component_parent.findData(None))
    assert jaw.parent_component_id is None
    controls.component_parent.setCurrentIndex(controls.component_parent.findData(base.component_id))
    assert jaw.parent_component_id == base.component_id
    np.testing.assert_allclose(marker_matrix(fixture), before, atol=1e-8)
    window.tabs.setCurrentWidget(controls.marker_page)
    app.processEvents()
    # Kein Klick auf Übernehmen: Posewerte müssen sofort auf Modell/Definition wirken.
    old_x = controls.marker_pose.values[0].value()
    controls.marker_pose.values[0].setValue(old_x + 7)
    assert abs(marker_matrix(fixture)[0, 3] - before[0, 3] - 7) < 1e-8
    assert not fixture.use_for_image_test and not controls.image_test_enabled.isChecked()
    controls.marker_pose.values[0].setValue(old_x)
    np.testing.assert_allclose(marker_matrix(fixture), before, atol=1e-8)
    controls.thickness.setValue(3.5)
    controls.marker_define.click()
    assert fixture.marker.thickness_mm == 3.5
    np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], before[:3, 3] + [0, 0, 3.5], atol=1e-8)
    body = window.viewer.marker_body_actor
    assert body is not None and not body.GetPickable()
    np.testing.assert_allclose(np.diff(np.asarray(body.bounds).reshape(3, 2))[:, 0], [25, 25, 3.5], atol=1e-6)
    for button in (window.edges_checkbox, window.measure_button, window.pan_button,
                   window.clear_measurement_button, window.fit_button, controls.marker_pick):
        assert isinstance(button, QtWidgets.QToolButton) and not button.icon().isNull()
        assert button.toolButtonStyle() == QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly
        assert button.accessibleName() and button.toolTip()
    icon_before = window.edges_checkbox.icon().cacheKey()
    window.edges_checkbox.click()
    assert window.edges_checkbox.icon().cacheKey() != icon_before
    window.edges_checkbox.click()
    window.tabs.setCurrentWidget(controls.reference_page)
    controls.mounting_surface.buttons["support_plate"].click()
    assert window.viewer.mounting_preview["plate_top_f_mm"] == 0
    controls.mounting_surface.buttons["substrate"].click()
    controls.substrate_preview.setValue(10)
    assert window.viewer.mounting_preview["plate_top_f_mm"] == -10
    assert window.viewer.mounting_preview["substrate_thickness_known"]
    controls.mounting_surface.buttons["support_plate_offset"].click()
    controls.mounting_surface.offset.setValue(-5)
    assert window.viewer.mounting_preview["plate_top_f_mm"] == 5
    controls.mounting_surface.offset.setValue(12.5)
    assert window.viewer.mounting_preview["plate_top_f_mm"] == -12.5
    assert all(not actor.GetPickable() for actor in window.viewer.mounting_actors)
    assert len(window.viewer.actors) == 2  # Hilfsplatten werden keine CAD-Komponenten.
    controls.image_test_enabled.setChecked(True)
    controls.image_test_apply.click()
    assert fixture.use_for_image_test
    window.viewer.reset_view()
    window.viewer.plotter.screenshot(str(Path(tempfile.gettempdir()) / "waam_clamping_mounting.png"))
    assert controls.marker_define.parentWidget() is not controls.marker_apply.parentWidget()
    assert controls.marker_pick.mapTo(controls.marker_page, QtCore.QPoint()).y() < controls.marker_apply.mapTo(controls.marker_page, QtCore.QPoint()).y()
    timer.start(200)


def advance():
    global window, phase
    try:
        assert not errors, errors
        if window.loader_thread is not None:
            return
        assert not window.import_errors, window.import_errors
        if phase == 0:
            assert len(window.fixtures) == 1
            assert len(window.fixtures[0].components) == 2
            assert window.fixture_tree.topLevelItemCount() == 1
            assert window.fixture_tree.topLevelItem(0).childCount() == 2
            assert len(window.viewer.edge_actors) == 2
            assert all(a is not None for a in window.viewer.edge_actors)
            check_rotated_support_selection()
            assert window.save_library()
            window.close()
            window = ClampingManagementWindow(path)
            window.show()
            phase = 1
        elif phase == 1:
            assert len(window.fixtures[0].components) == 2
            assert len(window.viewer.actors) == 2
            item = window.fixture_tree.topLevelItem(0)
            item.setCheckState(0, QtCore.Qt.CheckState.Unchecked)
            assert all(not a.GetVisibility() for a in window.viewer.actors)
            item.setCheckState(0, QtCore.Qt.CheckState.Checked)
            item.child(0).setCheckState(0, QtCore.Qt.CheckState.Unchecked)
            assert not window.viewer.actors[0].GetVisibility()
            assert not window.viewer.edge_actors[0].GetVisibility()
            item.child(0).setCheckState(0, QtCore.Qt.CheckState.Checked)
            window.edges_checkbox.setChecked(False)
            assert all(not a.GetVisibility() for a in window.viewer.edge_actors)
            window.edges_checkbox.setChecked(True)
            assert all(a.GetVisibility() for a in window.viewer.edge_actors)
            window.search.setText("Spannbacke")
            assert not item.isHidden() and item.child(0).isHidden()
            window.search.clear()
            window.tabs.setCurrentWidget(window.info_page)
            shot = Path(tempfile.gettempdir()) / "waam_clamping_grouped.png"
            window.grab().save(str(shot))
            window.viewer.plotter.screenshot(str(shot.with_name("waam_clamping_edges.png")))
            print("SCREENSHOT", shot, flush=True)
            box = root / "known.stl"
            pv.Box(bounds=(0, 100, 0, 80, 0, 20)).triangulate().save(box)
            window.load_files([box], new_name="Messprisma", stl_unit="mm")
            phase = 2
        elif phase == 2:
            assert len(window.fixtures) == 2
            window.viewer.plotter.enable_parallel_projection()
            window.viewer.plotter.view_xy()
            window.viewer.plotter.reset_camera()
            window.viewer.plotter.render()
            phase = 3
        elif phase == 3:
            widget = window.viewer.plotter.interactor
            print("PICK VIEW", widget.size(), window.viewer.plotter.render_window.GetSize(), "DPR", widget.devicePixelRatioF(), flush=True)
            camera_before = window.viewer.plotter.camera_position
            for point in ((20, 20, 20), (50, 60, 20)):
                QtTest.QTest.qWait(100)
                QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.ControlModifier, pixel_for(point))
            assert len(window.viewer.measurement_points) == 2
            measured, delta = point_distance(*window.viewer.measurement_points)
            assert abs(measured - 50) < 0.6, (measured, delta)
            assert window.viewer.plotter.camera_position == camera_before
            np.testing.assert_allclose(np.asarray(window.viewer.measurement_points)[:, 2], (20, 20), atol=1e-6)
            assert "Abstand:" in window.measurement_label.text()
            QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.ControlModifier, QtCore.QPoint(5, 5))
            assert len(window.viewer.measurement_points) == 2  # Hintergrund ist kein Messpunkt.
            print("PICKED DISTANCE", measured, "DPR", widget.devicePixelRatioF(), flush=True)
            window.measure_button.setChecked(True)
            before = camera_values()
            drag()
            assert not np.allclose(camera_values(), before), "Drehen im Messmodus blockiert"
            assert len(window.viewer.measurement_points) == 2, "Ziehen darf keinen Messpunkt setzen"
            before = camera_values()
            drag(QtCore.Qt.KeyboardModifier.ShiftModifier)
            after = camera_values()
            assert not np.allclose(after[1], before[1]), "Shift-Pan ohne Wirkung"
            np.testing.assert_allclose(after[0] - after[1], before[0] - before[1], atol=1e-6)
            window.pan_button.setChecked(True)
            before = camera_values()
            drag()
            assert not np.allclose(camera_values(), before), "Pan-Schaltfläche ohne Wirkung"
            window.pan_button.setChecked(False)
            window.viewer.plotter.view_xy()
            window.viewer.plotter.reset_camera()
            window._start_pick("reference")
            for point in ((10, 10, 20), (60, 10, 20), (10, 60, 20)):
                QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, pixel_for(point))
            assert window.current_fixture.reference is not None
            assert window.current_fixture.reference_component_id == window.current_fixture.components[0].component_id
            assert window.viewer.selection_mode is None
            np.testing.assert_allclose(pose_matrix(window.current_fixture.reference)[:3, 2], [0, 0, 1], atol=1e-8)
            window._start_pick("marker")
            target = np.linalg.inv(pose_matrix(window.current_fixture.reference)) @ [25, 25, 20, 1]
            QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, pixel_for(target[:3]))
            assert window.viewer.selection_mode is None
            assert window.properties.marker_parent.currentData() == window.current_fixture.components[0].component_id
            assert window.current_fixture.marker is None  # Keine erfundene ID/Markerbreite.
            window.duplicate_fixture()
            assert len(window.fixtures) == 3
            assert window.fixtures[-1].type_id != window.fixtures[-2].type_id
            assert len(window.fixtures[-1].components) == 1
            window.name_edit.setFocus()
            window.name_edit.selectAll()
            QtTest.QTest.keyClicks(window.name_edit, "Pruefung")
            assert window.current_fixture.name == "Pruefung"
            assert window.save_library()
            window.notes_edit.setPlainText("Nicht speichern")
            assert window.dirty
            with patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.StandardButton.Discard):
                window.reload_library()
            phase = 4
        elif phase == 4:
            assert len(window.fixtures) == 3 and not window.dirty
            assert all(not f.notes for f in window.fixtures)
            window.fixture_tree.setCurrentItem(window.fixture_tree.topLevelItem(2))
            phase = 5
        elif phase == 5:
            with patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.StandardButton.Yes):
                window.delete_selected()
            assert len(window.fixtures) == 2
            assert window.save_library()
            window.fixture_tree.setCurrentItem(window.fixture_tree.topLevelItem(0))
            phase = 6
        elif phase == 6:
            fixture = window.current_fixture
            base, jaw = fixture.components
            controls = window.properties
            controls.component_combo.setCurrentIndex(controls.component_combo.findData(jaw.component_id))
            controls.movable.setChecked(True)
            controls.axis.setCurrentText("Y")
            controls.limits.setChecked(True)
            controls.minimum.setValue(-25)
            controls.maximum.setValue(25)
            controls.apply_motion()
            before_base = np.asarray(window.viewer.actors[0].bounds)
            before_jaw = np.asarray(window.viewer.actors[1].bounds)
            source_points = window.viewer.parts[1].mesh.points.copy()
            controls.offset.setValue(20)
            assert jaw.motion.axis == "Y" and jaw.motion.offset_mm == 20
            np.testing.assert_allclose(window.viewer.actors[0].bounds, before_base)
            np.testing.assert_allclose(np.asarray(window.viewer.actors[1].bounds) - before_jaw, [0, 0, 20, 20, 0, 0], atol=1e-8)
            np.testing.assert_array_equal(window.viewer.parts[1].mesh.points, source_points)
            controls.reference_pose.set_pose(Pose((10, 20, 0), (0, 0, 90)))
            controls.reference_parent.setCurrentIndex(controls.reference_parent.findData(base.component_id))
            controls.apply_reference()
            controls.dictionary.setCurrentIndex(controls.dictionary.findData("DICT_5X5_100"))
            controls.marker_id.setValue(63)  # Nur synthetischer Testwert, keine reale Tagfestlegung.
            controls.width.setValue(25)
            controls.marker_parent.setCurrentIndex(controls.marker_parent.findData(jaw.component_id))
            controls.marker_pose.set_pose(Pose((-90, 10, 65)))
            controls.apply_marker()
            np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], [-90, 10, 65], atol=1e-8)
            controls.offset.setValue(5)
            np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], [-105, 10, 65], atol=1e-8)
            physical_marker = pose_matrix(fixture.reference) @ marker_matrix(fixture)
            controls.reference_pose.set_pose(Pose())
            controls.apply_reference()
            np.testing.assert_allclose(marker_matrix(fixture), physical_marker, atol=1e-8)
            assert "85.000 mm" in controls.marker_status.text()
            assert "65.000 mm" in controls.marker_status.text()
            # Schritt 1 verändert Metadaten, erhält physische Pose und Träger.
            marker_before = marker_matrix(fixture).copy()
            marker_parent = fixture.marker.parent_component_id
            controls.marker_id.setValue(64)
            controls.width.setValue(28)
            controls.marker_define.click()
            np.testing.assert_allclose(marker_matrix(fixture), marker_before, atol=1e-10)
            assert fixture.marker.parent_component_id == marker_parent
            item = window.fixture_tree.topLevelItem(0)
            assert item.text(1) == "64" and not item.icon(1).isNull()
            assert "DICT_5X5_100" in item.toolTip(1)
            assert fixture.marker.width_mm == 28 and "28 mm" in item.toolTip(1)
            controls.marker_id.setValue(63)
            controls.width.setValue(25)
            controls.marker_define.click()
            assert item.text(1) == "63"
            marker = fixture.marker
            window._apply_marker(None)
            assert item.text(1) == "—" and item.icon(1).isNull()
            window._apply_marker(marker)
            assert item.text(1) == "63" and not item.icon(1).isNull()
            np.testing.assert_allclose(marker_matrix(fixture), marker_before, atol=1e-10)
            window.search.setText("63")
            assert not item.isHidden()
            window.search.clear()
            controls.mounting_surface.set_value("support_plate_offset", 12.5)
            controls.image_test_enabled.setChecked(True)
            button = next(b for b in window.findChildren(QtWidgets.QPushButton) if b.text() == "Montage / Bildtest übernehmen")
            button.click()
            assert fixture.use_for_image_test and fixture.mounting_surface == "support_plate_offset"
            assert fixture.mounting_offset_mm == 12.5
            assert "97.500 mm" in controls.marker_status.text()
            assert len(window.viewer.annotation_actors) == 5
            window.viewer.reset_view()
            check_hierarchy_live_marker_and_mounting()
            check_compact_pages()
            timer.stop()
            window.tabs.setCurrentWidget(controls.marker_page)
            app.processEvents()
            QtTest.QTest.qWait(50)
            shot = Path(tempfile.gettempdir()) / "waam_clamping_step4.png"
            window.grab().save(str(shot))
            print("STEP4 SCREENSHOT", shot, flush=True)
            assert window.save_library()
            window.close()
            window = ClampingManagementWindow(path)
            window.show()
            phase = 7
            timer.start(200)
        elif phase == 7:
            fixture = window.fixtures[0]
            assert fixture.use_for_image_test and fixture.mounting_surface == "support_plate_offset"
            assert fixture.mounting_offset_mm == 12.5
            assert window.properties.mounting_surface.value() == "support_plate_offset"
            assert window.properties.mounting_surface.offset.value() == 12.5
            assert window.fixture_tree.topLevelItem(0).text(1) == "63"
            assert fixture.components[1].motion.offset_mm == 5
            assert fixture.marker.parent_component_id == fixture.components[1].component_id
            assert fixture.components[1].parent_component_id == fixture.components[0].component_id
            assert fixture.marker.thickness_mm == 3.5
            assert fixture.reference_component_id == fixture.components[0].component_id
            np.testing.assert_allclose(marker_matrix(fixture)[:3, 3], [0, -85, 68.5], atol=1e-8)
            # Zweiter Rotationsfall: Rotation bereits in der importierten Quelle,
            # einschließlich der begrenzten Koordinatenpräzision von binärem STL.
            mesh = pv.Box(bounds=(0, 100, 0, 80, 0, 20)).triangulate()
            transform = pose_matrix(Pose((15, -27, 8), (23, -31, 47)))
            mesh.points = (transform @ np.column_stack([mesh.points, np.ones(mesh.n_points)]).T).T[:, :3]
            source = root / "rotated.stl"
            mesh.save(source)
            window.load_files([source], new_name="Gedrehte Quelle", stl_unit="mm")
            phase = 8
        elif phase == 8:
            transform = pose_matrix(Pose((15, -27, 8), (23, -31, 47)))
            center = (transform @ [50, 40, 0, 1])[:3]
            window.viewer.plotter.camera_position = [center - transform[:3, 2] * 500, center, transform[:3, 1]]
            window.viewer.plotter.enable_parallel_projection()
            window.viewer.plotter.reset_camera()
            window._start_pick("reference")
            widget = window.viewer.plotter.interactor
            selected = []
            for index, point in enumerate(((10, 10, 0), (70, 10, 0), (10, 60, 0))):
                target = (transform @ [*point, 1])[:3]
                pixel = pixel_for(target)
                picked = window.viewer.pick_surface(pixel.x(), pixel.y())
                assert picked is not None
                selected.append(picked["point"])
                QtTest.QTest.mouseClick(widget, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, pixel)
                assert len(window.pick_samples) == (index + 1 if index < 2 else 0), window.statusBar().currentMessage()
            assert window.viewer.selection_mode is None
            assert window.current_fixture.reference is not None
            aligned = (np.linalg.inv(pose_matrix(window.current_fixture.reference)) @ np.column_stack([selected, np.ones(3)]).T).T
            np.testing.assert_allclose(aligned[:, 2], 0, atol=1e-7)
            np.testing.assert_allclose(aligned[0, :3], 0, atol=1e-7)
            assert aligned[1, 0] > 0
            np.testing.assert_allclose(pose_matrix(window.current_fixture.reference)[:3, 2], transform[:3, 2], atol=1e-6)
            window.dirty = False  # Nur temporärer Testtyp; kein Speicherdialog.
            window.close()
            timer.stop()
            print("Native grouping/persistence/edges/picking/navigation/motion/marker check passed", flush=True)
            app.exit(0)
    except Exception as exc:
        print("CHECK FAILED:", repr(exc), flush=True)
        traceback.print_exc()
        window.dirty = False
        window.close()
        timer.stop()
        app.exit(1)


timer = QtCore.QTimer()
timer.timeout.connect(advance)
timer.start(200)
QtCore.QTimer.singleShot(90000, lambda: (print("GUI timeout", flush=True), app.exit(2)))
result = app.exec()
sys.excepthook = sys.__excepthook__
print("EVENT LOOP RESULT", result, "CALLBACK ERRORS", errors, flush=True)
for widget in app.topLevelWidgets():
    widget.deleteLater()
QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
app.processEvents()
temporary.cleanup()
print("GUI test cleanup complete", flush=True)
raise SystemExit(result)
