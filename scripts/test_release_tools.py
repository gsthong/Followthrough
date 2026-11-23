"""Isolated release guardrail tests: no Docker execution or user data."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("package_submission", Path(__file__).with_name("package_submission.py"))
PACKAGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGE)


class ReleaseGuardTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.manifest = self.root / "scripts/release_files.json"
        self.required = ["README.md", "backend/pyproject.toml", "frontend/package.json", "data/demo_cases.json", "docs/PROJECT_STATE.md", "scripts/release_files.json"]
        for name in self.required:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}" if path.suffix == ".json" else "synthetic fixture\n")
        (self.root / "data/demo_cases.json").write_text('[{"synthetic":true}]')
        self.manifest.write_text(json.dumps(self.required))
        self.patches = [patch.object(PACKAGE, "ROOT", self.root), patch.object(PACKAGE, "MANIFEST", self.manifest)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def add_candidate(self, name, content="not real user content"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        self.manifest.write_text(json.dumps(self.required + [name]))
        return path

    def test_exact_manifest_excludes_unlisted_private_data(self):
        (self.root / "data/private-chat.txt").write_text("fictional secret test")
        names = {rel.as_posix() for _, rel in PACKAGE.selected_files()}
        self.assertEqual(names, set(self.required))

    def test_dotenv_rejected(self):
        self.add_candidate("frontend/.env")
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_credential_filename_rejected(self):
        self.add_candidate("docs/credentials.json")
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_nonsynthetic_data_rejected(self):
        (self.root / "data/demo_cases.json").write_text('[{"synthetic":false}]')
        with self.assertRaises((SystemExit, AssertionError)):
            PACKAGE.selected_files()

    def test_unreviewed_data_file_rejected(self):
        self.add_candidate("data/arbitrary.json", '[]')
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_private_key_extension_rejected(self):
        self.add_candidate("backend/key.pem")
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_symlink_rejected(self):
        path = self.add_candidate("docs/link.md")
        # Explicitly verified local temporary target; unlink only the test-created file.
        self.assertEqual(path.resolve().parent, self.root / "docs")
        path.unlink()
        path.symlink_to(self.root / "README.md")
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_path_traversal_rejected(self):
        self.manifest.write_text(json.dumps(self.required + ["../outside.md"]))
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()

    def test_duplicate_manifest_rejected(self):
        self.manifest.write_text(json.dumps(self.required + ["README.md"]))
        with self.assertRaises(SystemExit):
            PACKAGE.selected_files()


if __name__ == "__main__":
    unittest.main()
