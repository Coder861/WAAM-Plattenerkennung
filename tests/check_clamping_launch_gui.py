"""Nativer Instanz-/Launcher-Test mit temporärer Bibliothek und echten Clients.

Öffnet einen Editor, minimiert ihn und aktiviert ihn über drei externe Aufrufe.
Vorhandene Projektbibliotheken und Kameras werden nicht verwendet.
"""

import os
from pathlib import Path
import sys
import tempfile
import time
import traceback

os.environ["QT_API"] = "pyside6"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6 import QtCore, QtGui, QtWidgets
from clamping_editor import ClampingManagementWindow
from clamping_instance import EditorInstance
from clamping_launcher import launch_clamping_management
from clamping_library import Fixture
from clamping_management import open_request


app = QtWidgets.QApplication([])
app.setFont(QtGui.QFont("Segoe UI", 10))
app.setQuitOnLastWindowClosed(False)
temporary = tempfile.TemporaryDirectory()
library = Path(temporary.name) / "library.json"
owner = EditorInstance(library)
assert owner.claim_or_activate()
window = ClampingManagementWindow(library)
fixture = Fixture("Ungespeicherter Testtyp", notes="Entwurf erhalten")
window.fixtures.append(fixture)
window._select_fixture(fixture)
window._mark_dirty()
activations = []
clients = []
errors = []
sys.excepthook = lambda kind, value, trace: errors.append(str(value))


def activate(request):
    open_request(window, request)
    activations.append(int(window.winId()))


owner.set_handler(activate)
window.show()
window_id = int(window.winId())
phase = 0
deadline = time.monotonic() + 35


def advance():
    global phase
    try:
        assert not errors, errors
        assert time.monotonic() < deadline, "Aktivierungsprüfung hat zu lange gedauert"
        if phase == 0:
            window.showMinimized()
            phase = 1
        elif phase == 1:
            assert window.isMinimized()
            # Derselbe echte Prozessstarter wie im MainGUI und Rhino-Skript.
            clients.extend(launch_clamping_management(library_path=str(library)) for _ in range(3))
            phase = 2
        elif phase == 2:
            if any(client.process.poll() is None for client in clients):
                return
            assert all(client.process.returncode == 0 for client in clients), [c.failure_details() for c in clients if c.process.returncode]
            assert len(activations) == 3, activations
            assert all(value == window_id for value in activations)
            assert not window.isMinimized() and window.isVisible()
            assert window.dirty
            assert window.current_fixture is fixture
            assert fixture.notes == "Entwurf erhalten"
            assert not library.exists(), "Aktivieren darf nicht speichern"
            assert len([w for w in app.topLevelWidgets() if isinstance(w, ClampingManagementWindow)]) == 1
            print("Activated existing window; dirty state preserved; active:", window.isActiveWindow(), flush=True)
            window.dirty = False
            window.close()
            owner.close()
            replacement = EditorInstance(library)
            assert replacement.claim_or_activate()
            replacement.close()
            timer.stop()
            print("Native launcher/single-instance test passed", flush=True)
            app.exit(0)
    except Exception as exc:
        print("CHECK FAILED:", repr(exc), flush=True)
        traceback.print_exc()
        for client in clients:
            if client.process.poll() is None:
                client.process.kill()
        window.dirty = False
        window.close()
        owner.close()
        timer.stop()
        app.exit(1)


timer = QtCore.QTimer()
timer.timeout.connect(advance)
timer.start(150)
result = app.exec()
sys.excepthook = sys.__excepthook__
for client in clients:
    client.process.wait(timeout=5)
for widget in app.topLevelWidgets():
    widget.deleteLater()
QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
app.processEvents()
temporary.cleanup()
raise SystemExit(result)
