import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


class TestCommand(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("one", "two"):
            with ZipFile(self.root / (name + ".zip"), "w") as archive:
                archive.writestr("資料/" + name + ".txt", name)

    def cli(self, *args, code=0):
        cmd = [sys.executable, "-m", "de.pack", *args]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, code, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p

    def test_batch_report(self):
        rows = json.loads(self.cli("--json", "--file", self.root / "one.zip",
                                   self.root / "two.zip").stdout)
        for row, name in zip(rows, ("one", "two")):
            self.assertEqual(row["files"], [f"資料/{name}.txt"])
            self.assertEqual((self.root / "資料" / (name + ".txt")).read_text(), name)
        self.assertEqual(len(rows), 2)

    def test_partial_failure_and_existing_file(self):
        good = self.root / "two.zip"
        output = self.root / "out"
        p = self.cli("--outdir", output, self.root / "absent.zip", good, code=1)
        self.assertIn("absent.zip", p.stderr)
        self.assertIn("two.zip", p.stdout)
        existing = output / "資料" / "two.txt"
        existing.write_text("kept")
        self.cli(good, "--outdir", output, code=1)
        self.assertEqual(existing.read_text(), "kept")

    def test_usage(self):
        self.cli(code=2)
        self.cli("--flie", "absent.zip", code=2)
