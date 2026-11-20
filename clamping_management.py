"""Standalone-Start der Spannmittelbibliothek; keine Vision-/Rhino-Übergabe.

Start: .\\.venv\\Scripts\\python.exe clamping_management.py
Optionale STEP-/STL-Pfade werden als Komponenten eines neuen Typs importiert.
"""

import os
import sys
import argparse
from pathlib import Path

os.environ["QT_API"] = "pyside6"

from PySide6 import QtCore, QtGui, QtWidgets

from clamping_instance import EditorInstance


def activate_window(window):
    if window.isMinimized():
        window.showNormal()
    else:
        window.show()
    target = QtWidgets.QApplication.activeModalWidget() or window
    target.raise_()
    target.activateWindow()


def open_request(window, request):
    activate_window(window)
    if request["files"]:
        if window.loader_thread is not None:
            raise RuntimeError("Ein Geometrieimport läuft. Bitte warten und die Dateien anschließend erneut öffnen.")
        window.load_files(request["files"], new_name="Importiertes Spannmittel")


def main():
    parser = argparse.ArgumentParser(description="Spannmittelverwaltung öffnen oder vorhandenes Fenster aktivieren.")
    parser.add_argument("--library", type=Path, default=Path(__file__).resolve().parent / "clamping_library" / "library.json")
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args()
    app = QtWidgets.QApplication([sys.argv[0]])
    app.setApplicationName("Spannmittelverwaltung")
    app.setFont(QtGui.QFont("Segoe UI", 10))
    instance = EditorInstance(args.library)
    files = [str(path.resolve()) for path in args.files]
    try:
        if not instance.claim_or_activate(files):
            return 0
        # Sekundäre Aufrufe benötigen weder VTK noch den CAD-/GUI-Aufbau.
        from clamping_editor import ClampingManagementWindow
        window = ClampingManagementWindow(args.library)
        instance.set_handler(lambda request: open_request(window, request))
        app.aboutToQuit.connect(instance.close)
        window.show()
        if files:
            QtCore.QTimer.singleShot(0, lambda: open_request(window, {"files": files}))
        return app.exec()
    except (OSError, ValueError, RuntimeError) as exc:
        print("Spannmittelverwaltung: " + str(exc), file=sys.stderr, flush=True)
        return 1
    finally:
        instance.close()


if __name__ == "__main__":
    raise SystemExit(main())
