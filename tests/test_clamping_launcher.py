import ast
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from clamping_launcher import EditorLaunch, launch_clamping_management


PROJECT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def test_local_venv_and_isolated_environment_without_waiting(self):
        with tempfile.TemporaryDirectory(prefix="waam project ") as directory:
            root = Path(directory)
            python = root / ".venv" / "Scripts" / "python.exe"
            python.parent.mkdir(parents=True)
            python.touch()
            (root / "clamping_management.py").touch()
            process = Mock()
            with patch("clamping_launcher.subprocess.Popen", return_value=process) as popen, patch.dict("os.environ", {"PYTHONHOME": "wrong", "PYTHONPATH": "wrong", "PYTHONUSERBASE": "wrong", "QT_SCALE_FACTOR": "1.5"}):
                launch = launch_clamping_management(root)
            args, options = popen.call_args
            self.assertEqual(args[0][0], str(python))
            self.assertIn("-E", args[0])
            self.assertIn("-s", args[0])
            self.assertEqual(args[0][-2:], ["--library", str(root / "clamping_library" / "library.json")])
            self.assertEqual(options["cwd"], str(root))
            for name in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE"):
                self.assertNotIn(name, options["env"])
            self.assertEqual(options["env"]["QT_SCALE_FACTOR"], "1.5")
            self.assertIs(launch.process, process)
            process.wait.assert_not_called()
            process.communicate.assert_not_called()

    def test_missing_venv_or_script_does_not_spawn(self):
        with tempfile.TemporaryDirectory() as directory, patch("clamping_launcher.subprocess.Popen") as popen:
            with self.assertRaises(OSError):
                launch_clamping_management(directory)
            python = Path(directory) / ".venv" / "Scripts" / "python.exe"
            python.parent.mkdir(parents=True)
            python.touch()
            with self.assertRaises(OSError):
                launch_clamping_management(directory)
            popen.assert_not_called()

    def test_failure_log_is_readable_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "startup.log"
            path.write_text("old" * 3000 + "\nImportError: missing dependency", encoding="utf-8")
            text = EditorLaunch(Mock(), str(path)).failure_details()
            self.assertLessEqual(len(text), 6000)
            self.assertIn("ImportError", text)

    def _main_callback(self, launch_factory):
        tree = ast.parse((PROJECT / "mainGUI.py").read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "open_fixture_management")
        pending = []
        root = Mock()
        root.after.side_effect = lambda delay, callback: pending.append(callback)
        messages = Mock()
        namespace = {"root": root, "messagebox": messages, "launch_clamping_management": launch_factory}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "mainGUI.py", "exec"), namespace)
        namespace["open_fixture_management"]()
        return pending, root, messages

    def test_tk_callback_polls_via_after_without_waiting(self):
        process = Mock()
        process.poll.side_effect = [None, 0]
        pending, root, messages = self._main_callback(Mock(return_value=EditorLaunch(process, "log")))
        process.poll.assert_not_called()
        pending.pop(0)()
        pending.pop(0)()
        self.assertFalse(pending)
        process.wait.assert_not_called()
        messages.showerror.assert_not_called()

    def test_tk_reports_failed_start(self):
        process = Mock()
        process.poll.return_value = 1
        launch = Mock(process=process, log_path="startup.log")
        launch.failure_details.return_value = "ImportError: test"
        pending, root, messages = self._main_callback(Mock(return_value=launch))
        pending.pop(0)()
        messages.showerror.assert_called_once()
        self.assertIn("ImportError", messages.showerror.call_args.args[1])

    def test_rhino_launcher_uses_same_helper_and_nonblocking_timer(self):
        class Event:
            def __init__(self):
                self.handlers = []
            def __iadd__(self, callback):
                self.handlers.append(callback)
                return self
            def __isub__(self, callback):
                self.handlers.remove(callback)
                return self

        class Timer:
            def __init__(self):
                self.Elapsed = Event()
                self.started = False
            def Start(self):
                self.started = True
            def Stop(self):
                self.started = False

        forms = types.ModuleType("Eto.Forms")
        forms.UITimer = Timer
        eto = types.ModuleType("Eto")
        eto.Forms = forms
        rs = types.ModuleType("rhinoscriptsyntax")
        rs.MessageBox = Mock()
        process = Mock()
        process.poll.return_value = 0
        launch = EditorLaunch(process, "log")
        namespace = {"__name__": "launcher_test", "__file__": str(PROJECT / "rhinoClampingManagement.py")}
        with patch.dict("sys.modules", {"Eto": eto, "Eto.Forms": forms, "rhinoscriptsyntax": rs}), patch("clamping_launcher.launch_clamping_management", return_value=launch) as start:
            exec(compile((PROJECT / "rhinoClampingManagement.py").read_text(encoding="utf-8"), namespace["__file__"], "exec"), namespace)
            namespace["main"]()
            start.assert_called_once_with(str(PROJECT))
            timer = namespace["_clamping_launches"][0][0]
            self.assertTrue(timer.started)
            process.poll.assert_not_called()
            timer.Elapsed.handlers[0](None, None)
            self.assertFalse(timer.started)
            self.assertFalse(namespace["_clamping_launches"])
            rs.MessageBox.assert_not_called()


if __name__ == "__main__":
    unittest.main()
