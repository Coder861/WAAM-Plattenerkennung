"""Kleine, lokal gezeichnete Vektorsymbole für den Qt-Editor (ohne Bildpakete)."""

from PySide6 import QtCore, QtGui, QtWidgets


def editor_icon(name, widget):
    icon = QtGui.QIcon()
    color = widget.palette().color(QtGui.QPalette.ColorRole.ButtonText)
    for size in (24, 32, 48, 64, 96):
        pixmap = QtGui.QPixmap(size, size)
        pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.scale(size / 32, size / 32)
        painter.setPen(QtGui.QPen(color, 1.8, QtCore.Qt.PenStyle.SolidLine,
                                QtCore.Qt.PenCapStyle.RoundCap, QtCore.Qt.PenJoinStyle.RoundJoin))

        def line(x1, y1, x2, y2):
            painter.drawLine(QtCore.QPointF(x1, y1), QtCore.QPointF(x2, y2))

        if name in ("measure", "clear_measure"):
            painter.save()
            painter.translate(16, 16)
            painter.rotate(-40)
            painter.drawRoundedRect(QtCore.QRectF(-13, -5, 26, 10), 1, 1)
            for x in (-8, -4, 0, 4, 8):
                line(x, -5, x, -1 if x % 8 else 1)
            painter.restore()
            if name == "clear_measure":
                painter.setPen(QtGui.QPen(QtGui.QColor("#dc4949"), 3))
                line(21, 21, 29, 29)
                line(29, 21, 21, 29)
        elif name in ("edges_on", "edges_off"):
            polygon = QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in
                                      ((16, 3), (28, 10), (28, 23), (16, 30), (4, 23), (4, 10))])
            painter.setBrush(QtGui.QColor("#8cb0c9"))
            if name == "edges_off":
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.drawPolygon(polygon)
            if name == "edges_off":
                for points, fill in (
                    (((16, 3), (28, 10), (16, 17), (4, 10)), "#b7cede"),
                    (((16, 17), (28, 10), (28, 23), (16, 30)), "#6594b5"),
                ):
                    painter.setBrush(QtGui.QColor(fill))
                    painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in points]))
            if name == "edges_on":
                line(4, 10, 16, 17)
                line(28, 10, 16, 17)
                line(16, 17, 16, 30)
        elif name == "pan":
            path = QtGui.QPainterPath(QtCore.QPointF(9, 23))
            path.lineTo(5, 17)
            path.cubicTo(4, 14, 7, 14, 9, 17)
            path.lineTo(10, 18)
            path.lineTo(10, 9)
            path.cubicTo(10, 6, 13, 6, 13, 9)
            path.lineTo(13, 14)
            path.lineTo(13, 6)
            path.cubicTo(13, 3, 16, 3, 16, 6)
            path.lineTo(16, 14)
            path.lineTo(16, 8)
            path.cubicTo(16, 5, 19, 5, 19, 8)
            path.lineTo(19, 15)
            path.lineTo(19, 11)
            path.cubicTo(19, 8, 22, 8, 22, 11)
            path.lineTo(22, 20)
            path.lineTo(19, 24)
            path.closeSubpath()
            painter.drawPath(path)
            line(4, 29, 28, 29)
            for x, d in ((4, 1), (28, -1)):
                line(x, 29, x + d * 3, 26)
                line(x, 29, x + d * 3, 31)
        elif name == "fit":
            for x, y, dx, dy in ((3, 3, 1, 1), (29, 3, -1, 1), (3, 29, 1, -1), (29, 29, -1, -1)):
                line(x, y, x + dx * 7, y)
                line(x, y, x, y + dy * 7)
            painter.drawRect(QtCore.QRectF(10, 10, 12, 12))
        elif name == "surface":
            painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in ((3, 20), (15, 26), (29, 17), (17, 11))]))
            line(17, 4, 17, 17)
            line(17, 17, 13, 13)
            line(17, 17, 21, 13)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def icon_button(name, text, parent=None, checkable=False):
    button = QtWidgets.QToolButton(parent)
    button.setText(text)
    button.setAccessibleName(text)
    button.setToolTip(text)
    button.setIcon(editor_icon(name, button))
    button.setIconSize(QtCore.QSize(26, 26))
    button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
    button.setCheckable(checkable)
    button.setMinimumSize(36, 34)
    return button
