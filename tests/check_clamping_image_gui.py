"""Native MainGUI-Bildprüfung mit synthetischer Szene und temporärer Bibliothek.

Keine Kameraenumeration/-aufnahme, keine Veränderung der Projektbibliothek.
Start: .venv/Scripts/python.exe tests/check_clamping_image_gui.py
"""

import ast
from functools import partial
from pathlib import Path
import sys
import tempfile
import time

import cv2
from PIL import ImageGrab

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from clamping_image_scene import create_scene
from visionPipeline import runFixtureLibraryPreview


def is_startup_call(node):
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    function = node.value.func
    return (isinstance(function, ast.Name) and function.id == "refresh_camera_list"
            or isinstance(function, ast.Attribute) and function.attr == "mainloop")


def wait_finished(root, namespace, errors):
    deadline = time.monotonic() + 45
    while namespace["library_preview_running"] and time.monotonic() < deadline:
        root.update()
        time.sleep(.01)
    root.update()
    assert not namespace["library_preview_running"], "GUI-Bildtest Zeitlimit"
    assert not errors, errors


def screenshot(window, path):
    window.update()
    x, y = window.winfo_rootx(), window.winfo_rooty()
    ImageGrab.grab(bbox=(x, y, x + window.winfo_width(), y + window.winfo_height()), all_screens=True).save(path)


with tempfile.TemporaryDirectory() as directory:
    image, info, calibration, library, expected = create_scene(directory)
    before = library.read_bytes()
    source = PROJECT / "mainGUI.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body if not is_startup_call(node)]
    namespace = {"__file__": str(source), "__name__": "native_main_gui_check"}
    exec(compile(tree, str(source), "exec"), namespace)
    root = namespace["root"]
    errors = []
    root.report_callback_exception = lambda kind, value, tb: errors.append(str(value))
    namespace["messagebox"].showerror = lambda title, message: errors.append(message)
    try:
        namespace.update(current_full_frame=image, camera_info=info, calibration_file=calibration, plate_thickness=10,
                         ask_plate_thickness=lambda: True,
                         runFixtureLibraryPreview=partial(runFixtureLibraryPreview, library_path=library))
        namespace["set_analyze_buttons_state"]("normal")
        namespace["set_display_frame"](image, reset_zoom=True, resize_window=True)
        root.update()
        namespace["library_preview_button"].invoke()
        assert namespace["library_preview_running"]
        assert str(namespace["capture_button"].cget("state")) == "disabled"
        wait_finished(root, namespace, errors)
        assert namespace["last_cad_data"] is None
        assert str(namespace["cad_button"].cget("state")) == "disabled"
        assert str(namespace["library_preview_button"].cget("state")) == "normal"
        report = namespace["library_report_window"]
        report_id = report.winfo_id()
        text = report.report_text.get("1.0", "end")
        assert "#1 Synthetischer Spannbock" in text
        assert "85.000" in text
        assert "WOKS" in text
        report.withdraw()
        root.update()
        screenshot(root, Path(tempfile.gettempdir()) / "waam_clamping_image_main.png")
        cv2.imwrite(str(Path(tempfile.gettempdir()) / "waam_clamping_image_overlay.png"), namespace["current_display_frame"])
        namespace["library_preview_button"].invoke()
        wait_finished(root, namespace, errors)
        assert namespace["library_report_window"].winfo_id() == report_id
        screenshot(report, Path(tempfile.gettempdir()) / "waam_clamping_image_report.png")
        assert library.read_bytes() == before
        print("Native MainGUI-Bildtest: echte Board-/Markererkennung, Overlay, Worker, Wiederholung und einzelner Bericht erfolgreich", flush=True)
        print("SCREENSHOTS", Path(tempfile.gettempdir()) / "waam_clamping_image_main.png", Path(tempfile.gettempdir()) / "waam_clamping_image_report.png", flush=True)
    finally:
        root.destroy()
