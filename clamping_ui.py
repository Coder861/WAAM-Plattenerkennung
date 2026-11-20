"""Gemeinsame, mehrzeilige Tooltips für den Qt-Editor."""

import textwrap
from PySide6 import QtWidgets


def tooltip_text(text, width=64):
    # Echte Zeilenumbrüche verwenden: Qt zeigt Plain-Text sonst oft einzeilig.
    # Vorhandene Absätze erhalten; auch lange Dateipfade begrenzen.
    return "\n".join(textwrap.fill(line, width=width, break_on_hyphens=False) if line else ""
                     for line in str(text).split("\n"))


def wrap_tooltips(widget):
    for child in [widget, *widget.findChildren(QtWidgets.QWidget)]:
        if child.toolTip():
            child.setToolTip(tooltip_text(child.toolTip()))
