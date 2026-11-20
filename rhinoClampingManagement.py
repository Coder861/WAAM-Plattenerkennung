#! python 3
"""Rhino-8-Startpunkt für den externen Spannmittel-Editor, ohne CAD-Import.

Rhino-Button: ! _-ScriptEditor _Run "<Projektordner>\\rhinoClampingManagement.py"
Die Qt-/CAD-Pakete werden ausschließlich in der externen Projekt-venv geladen.
"""

import os
import sys
import time

import Eto.Forms as Forms
import rhinoscriptsyntax as rs


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from clamping_launcher import launch_clamping_management


_clamping_launches = globals().get("_clamping_launches", [])


def main():
    try:
        launch = launch_clamping_management(SCRIPT_DIR)
    except OSError as exc:
        rs.MessageBox(str(exc), 0, "Spannmittelverwaltung konnte nicht starten")
        return

    timer = Forms.UITimer()
    timer.Interval = 0.3
    deadline = time.monotonic() + 15
    entry = (timer, launch)
    _clamping_launches.append(entry)

    def check_start(sender, event):
        result = launch.process.poll()
        if result is None and time.monotonic() < deadline:
            return
        timer.Stop()
        timer.Elapsed -= check_start
        _clamping_launches.remove(entry)
        if result is not None and result != 0:
            rs.MessageBox(
                "Bitte Projektumgebung und Startprotokoll prüfen.\n\n"
                + launch.failure_details() + "\n\nProtokoll: " + launch.log_path,
                0, "Spannmittelverwaltung konnte nicht geöffnet werden",
            )

    timer.Elapsed += check_start
    timer.Start()


if __name__ == "__main__":
    main()
