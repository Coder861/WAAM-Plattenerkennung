"""Qt-Vorschau in CAD-/Spannmittelkoordinaten (mm), mit Körpertransformationen."""

from PySide6 import QtCore, QtGui, QtWidgets
import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor
from vtkmodules.vtkRenderingCore import vtkCellPicker

from clamping_measurement import point_distance, qt_to_vtk_position
from clamping_markers import marker_image


PART_COLORS = ("#71accb", "#e9b768", "#8bc8a7", "#b39bd4", "#d79297")


class ClampingViewer(QtWidgets.QWidget):
    measurement_changed = QtCore.Signal(str)
    surface_picked = QtCore.Signal(object)
    selection_cancelled = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plotter = QtInteractor(self)
        self.setMinimumHeight(200)
        layout.addWidget(self.plotter.interactor)
        self.plotter.set_background("#202b38", top="#35485e")
        self.plotter.add_axes(interactive=False)
        self.parts = []
        self.actors = []
        self.edge_actors = []
        self.component_ids = []
        self.origin_actors = []
        self.annotation_actors = []
        self.mounting_actors = []
        self.mounting_preview = None
        self.marker_body_actor = None
        self.reference_plane_actor = None
        self.pick_actors = []
        self.edges_visible = True
        self.measurement_mode = False
        self.pan_mode = False
        self.selection_mode = None
        self.measurement_points = []
        self.measurement_actors = []
        self.measurement_press = False
        self.gesture = None
        self.plotter.interactor.installEventFilter(self)

    def add_part(self, part, transform=None, component_id=None):
        color = PART_COLORS[len(self.parts) % len(PART_COLORS)]
        actor = self.plotter.add_mesh(
            part.mesh, color=color, smooth_shading=False,
            show_edges=False, reset_camera=False,
        )
        self.parts.append(part)
        self.actors.append(actor)
        self.component_ids.append(component_id)
        if transform is not None:
            actor.user_matrix = transform
        outline = None
        if part.edges is not None and part.edges.n_cells:
            outline = self.plotter.add_mesh(
                part.edges, color="#121b26", line_width=1.5,
                lighting=False, pickable=False, reset_camera=False,
            )
            outline.SetVisibility(self.edges_visible)
            if transform is not None:
                outline.user_matrix = transform
        self.edge_actors.append(outline)
        self._update_origin()
        self.reset_view()
        return color

    def _update_origin(self):
        for actor in self.origin_actors:
            self.plotter.remove_actor(actor, render=False)
        self.origin_actors.clear()
        length = max(max(part.dimensions_mm) for part in self.parts) * 0.2
        if length <= 0:
            return
        ends = [(length, 0, 0), (0, length, 0), (0, 0, length)]
        for name, color, end in zip("XYZ", ("#ed6666", "#7dd58a", "#69a9ff"), ends):
            actor = self.plotter.add_mesh(
                pv.Line((0, 0, 0), end), color=color, line_width=4,
                pickable=False, reset_camera=False,
            )
            self.origin_actors.append(actor)
            actor = self.plotter.add_point_labels(
                [end], [name], text_color=color, font_size=16,
                show_points=False, always_visible=True, shape=None,
                reset_camera=False, name=f"origin_label_{name}",
            )
            self.origin_actors.append(actor)

    def set_part_visible(self, index, visible):
        self.actors[index].SetVisibility(visible)
        if self.edge_actors[index] is not None:
            self.edge_actors[index].SetVisibility(visible and self.edges_visible)
        self.clear_measurement()
        self.plotter.render()

    def set_edges_visible(self, visible):
        self.edges_visible = visible
        for body, edge in zip(self.actors, self.edge_actors):
            if edge is not None:
                edge.SetVisibility(visible and body.GetVisibility())
        self.plotter.render()

    def eventFilter(self, watched, event):
        if watched is self.plotter.interactor:
            if event.type() == QtCore.QEvent.Type.KeyPress and event.key() == QtCore.Qt.Key.Key_Escape:
                self.selection_cancelled.emit()
                self.selection_mode = None
                return True
            if event.type() == QtCore.QEvent.Type.MouseButtonPress:
                if event.button() != QtCore.Qt.MouseButton.LeftButton:
                    return False
                modifiers = event.modifiers()
                explicit_pick = bool(modifiers & QtCore.Qt.KeyboardModifier.ControlModifier)
                self.gesture_start = QtCore.QPointF(event.position())
                self.gesture_global = QtCore.QPointF(event.globalPosition())
                if not explicit_pick and (self.pan_mode or modifiers & QtCore.Qt.KeyboardModifier.ShiftModifier):
                    self.gesture = "pan"
                    self._forward_mouse(event, "pan")
                    return True
                if self.measurement_mode or self.selection_mode or explicit_pick:
                    self.gesture = "pending"
                    return True  # Erst beim Loslassen zwischen Klick und Ziehen unterscheiden.
            elif event.type() == QtCore.QEvent.Type.MouseMove and self.gesture:
                if self.gesture == "pending" and (event.position() - self.gesture_start).manhattanLength() >= QtWidgets.QApplication.startDragDistance():
                    self.gesture = "rotate"
                    press = QtGui.QMouseEvent(
                        QtCore.QEvent.Type.MouseButtonPress, self.gesture_start, self.gesture_global,
                        QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.LeftButton,
                        QtCore.Qt.KeyboardModifier.NoModifier,
                    )
                    self.plotter.interactor.mousePressEvent(press)
                if self.gesture != "pending":
                    self._forward_mouse(event, self.gesture)
                return True
            elif event.type() == QtCore.QEvent.Type.MouseButtonRelease:
                if self.gesture and event.button() == QtCore.Qt.MouseButton.LeftButton:
                    if self.gesture == "pending":
                        if self.selection_mode:
                            picked = self.pick_surface(event.position().x(), event.position().y())
                            if picked is not None:
                                self.surface_picked.emit(picked)
                        else:
                            self.pick_measurement(event.position().x(), event.position().y())
                    else:
                        self._forward_mouse(event, self.gesture)
                    self.gesture = None
                    return True
        return super().eventFilter(watched, event)

    def _forward_mouse(self, event, mode):
        modifiers = QtCore.Qt.KeyboardModifier.ShiftModifier if mode == "pan" else QtCore.Qt.KeyboardModifier.NoModifier
        forwarded = QtGui.QMouseEvent(event.type(), event.position(), event.globalPosition(), event.button(), event.buttons(), modifiers)
        method = {
            QtCore.QEvent.Type.MouseButtonPress: self.plotter.interactor.mousePressEvent,
            QtCore.QEvent.Type.MouseMove: self.plotter.interactor.mouseMoveEvent,
            QtCore.QEvent.Type.MouseButtonRelease: self.plotter.interactor.mouseReleaseEvent,
        }[event.type()]
        method(forwarded)

    def pick_surface(self, x, y):
        widget = self.plotter.interactor
        px, py = qt_to_vtk_position(
            x, y, (widget.width(), widget.height()), self.plotter.render_window.GetSize(),
        )
        picker = vtkCellPicker()
        picker.SetTolerance(0.0005)
        picker.PickFromListOn()
        for actor in self.actors:
            if actor.GetVisibility():
                picker.AddPickList(actor)
        if not picker.Pick(px, py, 0, self.plotter.renderer) or picker.GetCellId() < 0:
            self.measurement_changed.emit("Keine sichtbare Oberfläche getroffen. Messpunkte bleiben erhalten.")
            return None
        index = self.actors.index(picker.GetActor())
        return {"point": tuple(picker.GetPickPosition()), "normal": tuple(picker.GetPickNormal()), "component_id": self.component_ids[index]}

    def pick_measurement(self, x, y):
        picked = self.pick_surface(x, y)
        if picked is None:
            return False
        self.record_measurement_point(picked["point"])
        return True

    def update_part_transform(self, index, transform):
        self.actors[index].user_matrix = transform
        if self.edge_actors[index] is not None:
            self.edge_actors[index].user_matrix = transform
        self.clear_measurement()
        self.plotter.render()

    def show_selection_points(self, points):
        self.clear_selection_points()
        if points:
            self.pick_actors.append(self.plotter.add_points(np.asarray(points), color="#f3c66b", point_size=14, render_points_as_spheres=True, pickable=False, reset_camera=False))
            self.pick_actors.append(self.plotter.add_point_labels(
                points, [f"P{i + 1}" for i in range(len(points))],
                text_color="#f3c66b", font_size=16, show_points=False,
                always_visible=True, shape=None, pickable=False, reset_camera=False,
            ))

    def clear_selection_points(self):
        for actor in self.pick_actors:
            self.plotter.remove_actor(actor, render=False)
        self.pick_actors.clear()

    def show_annotations(self, reference_set, marker=None, marker_transform=None, marker_visible=True):
        for actor in self.annotation_actors:
            self.plotter.remove_actor(actor, render=False)
        self.annotation_actors.clear()
        self.marker_body_actor = None
        self.reference_plane_actor = None
        if reference_set and self.parts:
            size = max(max(p.dimensions_mm) for p in self.parts) * 1.2
            plane = pv.Plane(center=(0, 0, 0), direction=(0, 0, 1), i_size=size, j_size=size, i_resolution=1, j_resolution=1)
            self.reference_plane_actor = self.plotter.add_mesh(plane, color="#7da9bc", opacity=0.15, pickable=False, reset_camera=False)
            self.annotation_actors.append(self.reference_plane_actor)
        if marker is not None and marker_transform is not None and marker_visible:
            half = marker.width_mm / 2
            if marker.thickness_mm > 0:
                body = pv.Box(bounds=(-half, half, -half, half, -marker.thickness_mm, 0))
                actor = self.plotter.add_mesh(body, color="#c3c8ce", show_edges=True,
                                              edge_color="#526273", pickable=False, reset_camera=False)
                actor.user_matrix = marker_transform
                self.marker_body_actor = actor
                self.annotation_actors.append(actor)
            plane = pv.PolyData([[-half, -half, 0], [half, -half, 0], [half, half, 0], [-half, half, 0]], [4, 0, 1, 2, 3])
            plane.active_texture_coordinates = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
            actor = self.plotter.add_mesh(plane, texture=pv.numpy_to_texture(marker_image(marker)), lighting=False, pickable=False, reset_camera=False)
            actor.user_matrix = marker_transform
            actor.mapper.SetResolveCoincidentTopologyToPolygonOffset()
            actor.mapper.SetRelativeCoincidentTopologyPolygonOffsetParameters(-1, -1)
            self.annotation_actors.append(actor)
            origin = marker_transform[:3, 3]
            for index, color in enumerate(("#ed6666", "#7dd58a", "#69a9ff")):
                end = origin + marker_transform[:3, index] * half
                self.annotation_actors.append(self.plotter.add_mesh(pv.Line(origin, end), color=color, line_width=3, pickable=False, reset_camera=False))
        self.plotter.render()

    def show_mounting(self, reference_set, surface, offset_mm=0.0, substrate_mm=0.0):
        """Schematischer Aufbau in F-mm; reale Kontaktfläche bleibt bei F-Z=0.

        Platten liegen deshalb unterhalb von F. Radius, XY und Spannplattendicke
        sind ausschließlich Darstellung; nur eingegebene Z-Abstände sind metrisch.
        Keine dieser Hilfsgeometrien ist mess-/auswählbar oder ein CAD-Asset.
        """
        for actor in self.mounting_actors:
            self.plotter.remove_actor(actor, render=False)
        self.mounting_actors.clear()
        self.mounting_preview = None
        if self.reference_plane_actor is not None:
            self.reference_plane_actor.SetVisibility(True)
        if not reference_set or not self.actors or surface not in ("support_plate", "substrate", "support_plate_offset"):
            self.plotter.render()
            return
        bounds = np.asarray([a.bounds for a in self.actors if a.GetVisibility()])
        if not len(bounds):
            self.plotter.render()
            return
        if self.reference_plane_actor is not None:
            self.reference_plane_actor.SetVisibility(False)
        lower, upper = bounds[:, ::2].min(axis=0), bounds[:, 1::2].max(axis=0)
        center = (lower + upper) / 2
        span = max(upper[0] - lower[0], upper[1] - lower[1], 10.0)
        # Nur ein unbekannter Substratwert erhält eine ausdrücklich schematische Dicke.
        gap = 0.0
        if surface == "support_plate_offset":
            gap = offset_mm
        elif surface == "substrate":
            gap = substrate_mm if substrate_mm > 0 else span * .08
        plate_top = -gap
        depth = span * .035
        radius = max(np.linalg.norm((upper - lower)[:2]) * .8, span * .8)
        self.mounting_preview = {"surface": surface, "contact_z_mm": 0.0, "plate_top_f_mm": plate_top,
                                 "substrate_thickness_known": substrate_mm > 0,
                                 "offset_mm": offset_mm if surface == "support_plate_offset" else 0.0}

        def mesh(data, color, opacity):
            actor = self.plotter.add_mesh(data, color=color, opacity=opacity, pickable=False, reset_camera=False)
            self.mounting_actors.append(actor)
            return actor

        def label(point, text, color="#c8e0ec"):
            actor = self.plotter.add_point_labels([point], [text], text_color=color, font_size=12,
                                                  show_points=False, always_visible=True, shape=None,
                                                  pickable=False, reset_camera=False)
            self.mounting_actors.append(actor)

        plate = pv.Cylinder(center=(center[0], center[1], plate_top - depth / 2), direction=(0, 0, 1),
                            radius=radius, height=depth, resolution=80)
        mesh(plate, "#88bdd6", .2)
        angle = np.linspace(0, 2 * np.pi, 81)
        rim = np.column_stack([center[0] + radius * np.cos(angle), center[1] + radius * np.sin(angle), np.full(81, plate_top)])
        self.mounting_actors.append(self.plotter.add_mesh(pv.lines_from_points(rim), color="#88bdd6", line_width=1.5,
                                                         pickable=False, reset_camera=False))
        label((center[0], center[1] - radius, plate_top), "Spannplatte · schematisch")
        if surface == "substrate":
            dx, dy = max(upper[0] - lower[0], span * .5) * .65, max(upper[1] - lower[1], span * .5) * .65
            substrate = pv.Box(bounds=(center[0] - dx, center[0] + dx, center[1] - dy, center[1] + dy, -gap, 0))
            mesh(substrate, "#d4b775", .22)
            self.mounting_actors.append(self.plotter.add_mesh(substrate.extract_feature_edges(), color="#d4b775",
                                                             line_width=1.5, pickable=False, reset_camera=False))
            text = f"Substrat d = {substrate_mm:g} mm · Vorschau" if substrate_mm > 0 else "Substrat · Dicke offen / schematisch"
            label((center[0], center[1] + dy, 0), text, "#edcf93")
        if surface == "support_plate_offset":
            x, y = upper[0] + span * .15, center[1]
            if abs(gap) > 1e-9:
                self.mounting_actors.append(self.plotter.add_mesh(pv.Line((x, y, -gap), (x, y, 0)),
                                                                 color="#f3c66b", line_width=3, pickable=False, reset_camera=False))
            for z in (-gap, 0):
                self.mounting_actors.append(self.plotter.add_mesh(pv.Line((x - span * .04, y, z), (x + span * .04, y, z)),
                                                                 color="#f3c66b", line_width=2, pickable=False, reset_camera=False))
            label((x, y, -gap / 2), f"ΔZ {gap:+g} mm", "#f3c66b")
        self.plotter.render()

    def record_measurement_point(self, point):
        point = np.asarray(point, dtype=float)
        if point.shape != (3,) or not np.isfinite(point).all():
            raise ValueError("Ungültiger Messpunkt.")
        if len(self.measurement_points) == 2:
            self.clear_measurement()
        self.measurement_points.append(tuple(point))
        for actor in self.measurement_actors:
            self.plotter.remove_actor(actor, render=False)
        self.measurement_actors.clear()
        actor = self.plotter.add_points(
            np.asarray(self.measurement_points), color="#ffdc64", point_size=12,
            render_points_as_spheres=True, pickable=False, reset_camera=False,
        )
        self.measurement_actors.append(actor)
        actor = self.plotter.add_point_labels(
            self.measurement_points, [f"P{i + 1}" for i in range(len(self.measurement_points))],
            text_color="#ffdc64", show_points=False, always_visible=True,
            shape=None, pickable=False, reset_camera=False,
        )
        self.measurement_actors.append(actor)
        if len(self.measurement_points) == 1:
            coords = ", ".join(f"{value:.3f}" for value in point)
            self.measurement_changed.emit(f"P1 = ({coords}) mm · zweiten Oberflächenpunkt wählen")
        else:
            distance, delta = point_distance(*self.measurement_points)
            actor = self.plotter.add_mesh(
                pv.Line(*self.measurement_points), color="#ffdc64", line_width=3,
                pickable=False, reset_camera=False,
            )
            self.measurement_actors.append(actor)
            self.measurement_changed.emit(
                f"Abstand: {distance:.3f} mm · ΔX {delta[0]:.3f} · ΔY {delta[1]:.3f} · ΔZ {delta[2]:.3f} mm"
                " · Vorschau-Mesh"
            )
        self.plotter.render()

    def clear_measurement(self):
        for actor in self.measurement_actors:
            self.plotter.remove_actor(actor, render=False)
        self.measurement_actors.clear()
        self.measurement_points.clear()
        self.measurement_changed.emit("Messen: STRG + zwei Oberflächenklicks oder Messmodus aktivieren.")
        self.plotter.render()

    def reset_view(self):
        self.plotter.view_isometric()
        # Text-/Label-Actors haben keine brauchbaren Körpergrenzen. Nur die
        # sichtbaren 3D-Geometrien für das Einpassen der Baugruppe verwenden.
        geometry = [a for a in [*self.actors, *self.annotation_actors, *self.mounting_actors]
                    if a.IsA("vtkActor") and a.GetVisibility() and a.GetBounds() is not None]
        bounds = np.asarray([a.GetBounds() for a in geometry], dtype=float)
        if len(bounds):
            limits = np.column_stack([bounds[:, ::2].min(axis=0), bounds[:, 1::2].max(axis=0)]).ravel()
            self.plotter.reset_camera(bounds=limits)
        else:
            self.plotter.reset_camera()

    def clear(self):
        self.clear_selection_points()
        self.clear_measurement()
        self.plotter.clear()
        self.parts.clear()
        self.actors.clear()
        self.edge_actors.clear()
        self.component_ids.clear()
        self.origin_actors.clear()
        self.annotation_actors.clear()
        self.mounting_actors.clear()
        self.mounting_preview = None
        self.marker_body_actor = None
        self.reference_plane_actor = None
        self.plotter.render()

    def shutdown(self):
        self.plotter.close()
