"""MainGUI-Callback im echten Hintergrundthread, Tk-Schnittstellen nachgebildet."""

import ast
from concurrent.futures import Future
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import Mock

import numpy as np


class Widget:
    def __init__(self, state="normal"):
        self.values = {"state": state}
        self.owner = threading.get_ident()

    def config(self, **values):
        assert threading.get_ident() == self.owner, "Tk-Aufruf im Worker"
        self.values.update(values)

    def cget(self, key):
        assert threading.get_ident() == self.owner, "Tk-Aufruf im Worker"
        return self.values[key]


class ImageTestCallbackTests(unittest.TestCase):
    def callback_environment(self, fail=False):
        source = Path(__file__).resolve().parents[1] / "mainGUI.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        names = {"start_library_image_test", "set_analyze_buttons_state"}
        module = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names], type_ignores=[])
        pending, started, release = [], threading.Event(), threading.Event()
        owner = threading.get_ident()
        seen = []

        def work(frame, info, calibration, thickness):
            assert threading.get_ident() != owner
            started.set()
            release.wait(3)
            seen.append((frame, info, calibration, thickness))
            if fail:
                raise ValueError("Ungültiger Montagebezug")
            return frame, {"clamp_count": 2, "status": "Bildtest fertig", "report": "Prüfbericht"}

        namespace = {
            "current_full_frame": np.zeros((20, 30, 3), np.uint8),
            "camera_info": {"resolution_width": 30, "resolution_height": 20},
            "calibration_file": "camera.npz", "plate_thickness": 10,
            "library_preview_running": False, "assisted_mode_active": False,
            "last_cad_data": {"old": "must not export"},
            "ask_plate_thickness": Mock(return_value=True),
            "runFixtureLibraryPreview": work, "Future": Future, "Thread": threading.Thread,
            "root": Mock(), "messagebox": Mock(), "exit_assisted_polygon_mode": Mock(),
            "update_preview_base_width": Mock(), "set_display_frame": Mock(),
            "show_library_test_report": Mock(),
        }
        for name in ("capture_button", "camRefreshButton", "camCalibButton", "camSettingsButton", "cad_button", "assisted_analyze_button", "auto_analyze_button", "library_preview_button", "info_statusmsg", "info_plattenerkennung", "info_spanneisen"):
            namespace[name] = Widget()
        namespace["camCalibButton"].values["state"] = "disabled"
        namespace["camera_combo"] = Widget("readonly")
        namespace["root"].after.side_effect = lambda delay, callback: pending.append(callback)
        exec(compile(module, str(source), "exec"), namespace)
        self.addCleanup(release.set)
        return namespace, pending, started, release, seen

    def finish(self, namespace, pending):
        deadline = time.monotonic() + 3
        while namespace["library_preview_running"] and time.monotonic() < deadline:
            if pending:
                pending.pop(0)()
            time.sleep(.001)
        self.assertFalse(namespace["library_preview_running"])

    def test_worker_snapshot_exclusive_controls_and_no_cad_output(self):
        namespace, pending, started, release, seen = self.callback_environment()
        namespace["start_library_image_test"]()
        self.assertTrue(started.wait(2))
        self.assertTrue(namespace["library_preview_running"])
        self.assertIsNone(namespace["last_cad_data"])
        for name in ("capture_button", "camera_combo", "assisted_analyze_button", "auto_analyze_button", "library_preview_button", "cad_button"):
            self.assertEqual(namespace[name].values["state"], "disabled")
        namespace["start_library_image_test"]()  # Kein zweiter Auftrag.
        namespace["ask_plate_thickness"].assert_called_once()
        namespace["current_full_frame"][:] = 255
        namespace["camera_info"]["resolution_width"] = 99
        release.set()
        self.finish(namespace, pending)
        self.assertTrue(np.all(seen[0][0] == 0))
        self.assertEqual(seen[0][1]["resolution_width"], 30)
        self.assertEqual(namespace["camera_combo"].values["state"], "readonly")
        self.assertEqual(namespace["camCalibButton"].values["state"], "disabled")
        self.assertEqual(namespace["cad_button"].values["state"], "disabled")
        namespace["show_library_test_report"].assert_called_once_with("Prüfbericht")
        namespace["messagebox"].showerror.assert_not_called()

    def test_failure_restores_controls_and_can_be_retried(self):
        namespace, pending, started, release, seen = self.callback_environment(fail=True)
        namespace["start_library_image_test"]()
        self.assertTrue(started.wait(2))
        release.set()
        self.finish(namespace, pending)
        namespace["messagebox"].showerror.assert_called_once_with("Bibliotheksprüfung", "Ungültiger Montagebezug")
        namespace["set_display_frame"].assert_not_called()
        self.assertEqual(namespace["library_preview_button"].values["state"], "normal")
        self.assertEqual(namespace["cad_button"].values["state"], "disabled")
        self.assertIsNone(namespace["last_cad_data"])

    def test_cancel_and_missing_capture_do_not_start_worker(self):
        namespace, pending, started, release, seen = self.callback_environment()
        namespace["ask_plate_thickness"].return_value = False
        namespace["start_library_image_test"]()
        self.assertFalse(pending)
        self.assertFalse(started.is_set())
        namespace["current_full_frame"] = None
        namespace["start_library_image_test"]()
        namespace["messagebox"].showinfo.assert_called_once()


if __name__ == "__main__":
    unittest.main()
