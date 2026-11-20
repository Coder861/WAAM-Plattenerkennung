import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from clamping_instance import instance_name


PROBE = Path(__file__).with_name("clamping_instance_probe.py")


class InstanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes = []
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for process in self.processes:
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=5)
        self.temporary.cleanup()

    def start(self, name, lifetime=2500):
        ready = self.root / (name + ".json")
        process = subprocess.Popen(
            [sys.executable, str(PROBE), str(self.root / "library.json"), str(ready), str(self.root / "events.jsonl"), str(lifetime)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        self.processes.append(process)
        return process, ready

    def wait_ready(self, process, ready):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if ready.exists():
                return json.loads(ready.read_text(encoding="utf-8"))
            if process.poll() is not None:
                self.fail(process.communicate()[0])
            time.sleep(0.03)
        self.fail("Instanztest: Startzeit überschritten")

    def test_simultaneous_starts_create_one_owner(self):
        probes = [self.start(str(index)) for index in range(4)]
        records = [self.wait_ready(process, ready) for process, ready in probes]
        self.assertEqual(sum(record["primary"] for record in records), 1)
        for process, _ in probes:
            output, _ = process.communicate(timeout=12)
            self.assertEqual(process.returncode, 0, output)
        events = [json.loads(line) for line in (self.root / "events.jsonl").read_text().splitlines()]
        self.assertEqual(len(events), 3)
        owner_pid = next(record["pid"] for record in records if record["primary"])
        self.assertTrue(all(event["pid"] == owner_pid for event in events))

    def test_crashed_owner_does_not_permanently_block_restart(self):
        process, ready = self.start("first", lifetime=30000)
        self.assertTrue(self.wait_ready(process, ready)["primary"])
        process.kill()
        process.communicate(timeout=5)
        restarted, ready = self.start("restarted", lifetime=500)
        self.assertTrue(self.wait_ready(restarted, ready)["primary"])
        output, _ = restarted.communicate(timeout=5)
        self.assertEqual(restarted.returncode, 0, output)

    def test_same_canonical_library_has_same_identity(self):
        self.assertEqual(instance_name(self.root / "folder" / ".." / "library.json"), instance_name(self.root / "library.json"))
        self.assertNotEqual(instance_name(self.root / "library.json"), instance_name(self.root / "other.json"))


if __name__ == "__main__":
    unittest.main()
