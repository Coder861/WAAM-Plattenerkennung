"""Gemeinsamer asynchroner Prozessstart aus Tkinter und Rhino (nur stdlib).

Keine Qt-/CV-/Rhino-Imports im aufrufenden Prozess, keine Geometrieübergabe.
Die Wiederverwendung einer vorhandenen Instanz entscheidet der externe Editor.
"""

import hashlib
import io
import os
import subprocess
import tempfile


class EditorLaunch:
    def __init__(self, process, log_path):
        self.process = process
        self.log_path = log_path

    def failure_details(self):
        try:
            with io.open(self.log_path, "rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - 6000))
                return handle.read(6000).decode("utf-8", errors="replace")
        except OSError:
            return "Startprotokoll: " + self.log_path


def launch_clamping_management(project_dir=None, library_path=None):
    """Startet/aktiviert den Editor, ohne auf ihn zu warten. Nutzt immer die Projekt-venv."""
    project_dir = os.path.realpath(project_dir or os.path.dirname(os.path.abspath(__file__)))
    python_path = os.path.join(project_dir, ".venv", "Scripts", "python.exe")
    script_path = os.path.join(project_dir, "clamping_management.py")
    library_path = os.path.realpath(library_path or os.path.join(project_dir, "clamping_library", "library.json"))
    if not os.path.isfile(python_path):
        raise OSError("Projektlokale Python-Umgebung fehlt: " + python_path)
    if not os.path.isfile(script_path):
        raise OSError("Spannmittelverwaltung fehlt: " + script_path)

    # Rhino kann eigene Python-Pfade setzen. Die externe Umgebung bleibt isoliert.
    environment = os.environ.copy()
    for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE"):
        environment.pop(name, None)
    environment["PYTHONNOUSERSITE"] = "1"
    key = hashlib.sha256(os.path.normcase(project_dir).encode("utf-8")).hexdigest()[:20]
    log_path = os.path.join(tempfile.gettempdir(), "waam-clamping-" + key + ".log")
    with io.open(log_path, "a", encoding="utf-8") as output:
        process = subprocess.Popen(
            [python_path, "-E", "-s", script_path, "--library", library_path],
            cwd=project_dir, env=environment, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
    return EditorLaunch(process, log_path)
