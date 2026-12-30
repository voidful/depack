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

    def cli(self, *args, code=0, cwd=None, isolated=False):
        cmd = [sys.executable, "-m", "de.pack", *args]
        if cwd is not None or isolated:
            cmd = [sys.executable, Path(__file__).resolve().parents[1] / "de" / "pack.py", *args]
        if isolated:
            cmd[1:1] = ["-I", "-S"]  # No environment or installed packages.
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20, cwd=cwd)
        self.assertEqual(p.returncode, code, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p

    def test_checkout_help_and_zip_creation_without_patool(self):
        self.assertIn("--separate", self.cli("--help", isolated=True).stdout)
        self.cli("--unknown", code=2, isolated=True)
        output = self.root / "bundle.zip"
        self.cli("--create", output, self.root / "one.zip", isolated=True)
        with ZipFile(output) as archive:
            self.assertEqual(archive.namelist(), ["one.zip"])

    def test_backend_install_hint_without_patool(self):
        target = self.root / "out"
        first = self.root / "one.zip"
        p = self.cli("--json", "--outdir", target, first, self.root / "two.zip",
                     code=1, isolated=True)
        self.assertEqual(p.stderr, "")
        rows = json.loads(p.stdout)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertFalse(row["ok"])
            self.assertIn('pip install "patool>=2.0"', row["error"])
        self.assertFalse(target.exists())
        p = self.cli("--create", self.root / "bundle.tar", first, code=1, isolated=True)
        self.assertIn('pip install "patool>=2.0"', p.stderr)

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
        self.cli("--create", "example.zip", "--separate", "one.zip", code=2)

    def test_separate_batch_same_filename_and_retry(self):
        out = self.root / "review"
        inputs = []
        for name in ("lesson 1", "課堂二"):
            path = self.root / (name + ".zip")
            with ZipFile(path, "w") as archive:
                archive.writestr("notes/readme.txt", name)
            inputs.append(path)
        rows = json.loads(self.cli("--json", "--separate", "--outdir", out, *inputs).stdout)
        self.assertEqual(len(rows), 2)
        for row, path in zip(rows, inputs):
            folder = out / path.stem
            self.assertEqual(Path(row["directory"]), folder)
            self.assertEqual(row["files"], ["notes/readme.txt"])
            self.assertEqual((folder / "notes/readme.txt").read_text(), path.stem)
        kept = out / "課堂二/notes/readme.txt"
        kept.write_text("kept")
        result = self.cli("--separate", "--outdir", out, *inputs, self.root / "two.zip", code=1)
        self.assertIn("fresh --outdir", result.stderr)
        self.assertEqual(kept.read_text(), "kept")
        self.assertEqual((out / "two/資料/two.txt").read_text(), "two")

    def test_separate_tarball_name(self):
        import tarfile
        archive = self.root / "lecture.v2.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(self.root / "one.zip", arcname="sample.zip")
        self.cli("--separate", archive)
        self.assertEqual((self.root / "lecture.v2/sample.zip").read_bytes(),
                         (self.root / "one.zip").read_bytes())

    def test_zip_absolute_inputs_and_empty_directory(self):
        source = self.root / "source" / "課程 A"
        (source / "empty").mkdir(parents=True)
        (source / "hello.txt").write_text("hello")
        archive = self.root / "handoff.ZIP"
        self.cli("--create", archive, source, self.root / "one.zip")
        with ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()),
                             {"課程 A/", "課程 A/empty/", "課程 A/hello.txt", "one.zip"})
            self.assertEqual(z.read("課程 A/hello.txt"), b"hello")
        out = self.root / "recipient"
        self.cli("--outdir", out, archive)
        self.assertEqual((out / "課程 A/hello.txt").read_text(), "hello")
        self.assertTrue((out / "課程 A/empty").is_dir())

    def test_zip_relative_layout_and_parent_paths(self):
        folder = self.root / "app"
        (folder / "notes").mkdir(parents=True)
        (folder / "notes" / "day.txt").write_bytes(b"today")
        archive = folder / "handoff.zip"
        self.cli("--create", archive, "notes/day.txt", "../one.zip", cwd=folder)
        with ZipFile(archive) as z:
            self.assertEqual(z.namelist(), ["notes/day.txt", "one.zip"])

    def test_zip_conflicting_names_do_not_leave_archive(self):
        other = self.root / "other"
        other.mkdir()
        (other / "one.zip").write_bytes(b"other")
        archive = self.root / "handoff.zip"
        p = self.cli("--json", "--create", archive, self.root / "one.zip",
                     other / "one.zip", code=1)
        self.assertIn("duplicate ZIP path", json.loads(p.stdout)[0]["error"])
        self.assertFalse(archive.exists())
        archive.write_bytes(b"mine")
        self.cli("--create", archive, self.root / "one.zip", code=1)
        self.assertEqual(archive.read_bytes(), b"mine")

    def test_zip_inside_source_does_not_include_itself(self):
        archive = self.root / "everything.zip"
        self.cli("--create", archive, ".", cwd=self.root)
        with ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()), {"one.zip", "two.zip"})
