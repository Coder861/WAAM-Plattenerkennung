"""QtCore-Unterprozess für lokale IPC-Tests; öffnet kein Fenster."""

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6 import QtCore
from clamping_instance import EditorInstance


app = QtCore.QCoreApplication([])
app.setApplicationName("clamping-instance-test")
library, ready, events = map(Path, sys.argv[1:4])
instance = EditorInstance(library)
primary = instance.claim_or_activate()
ready.write_text(json.dumps({"primary": primary, "pid": os.getpid()}), encoding="utf-8")
if primary:
    def activate(request):
        with events.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "files": request["files"]}) + "\n")
    instance.set_handler(activate)
    QtCore.QTimer.singleShot(int(sys.argv[4]), app.quit)
    app.aboutToQuit.connect(instance.close)
    result = app.exec()
    instance.close()
    raise SystemExit(result)
