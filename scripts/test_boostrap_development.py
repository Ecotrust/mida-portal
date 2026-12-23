import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from shutil import copyfile


SCRIPT = Path(__file__).with_name("boostrap_development.py")


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / "source"
        self.source.mkdir()
        self.git(self.source, "init", "-b", "main")
        self.git(self.source, "config", "user.email", "test@example.invalid")
        self.git(self.source, "config", "user.name", "Test")
        self.commit("first")
        self.app = root / "workspace" / "madrona-apps" / "mida-portal"
        self.scripts = self.app / "scripts"
        self.scripts.mkdir(parents=True)
        copyfile(SCRIPT, self.scripts / SCRIPT.name)
        manifest = {
            "repositories": [
                {
                    "name": "component",
                    "url": self.source.as_uri(),
                    "path": "../component",
                    "branch": "main",
                }
            ]
        }
        (self.scripts / "development_repositories.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        self.checkout = self.app.parent / "component"

    def git(self, directory, *arguments):
        return subprocess.run(
            ["git", "-C", str(directory), *arguments],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, content):
        (self.source / "file.txt").write_text(content, encoding="utf-8")
        self.git(self.source, "add", "file.txt")
        self.git(self.source, "commit", "-m", content)

    def bootstrap(self, *arguments):
        return subprocess.run(
            [sys.executable, str(self.scripts / SCRIPT.name), *arguments],
            capture_output=True,
            text=True,
        )

    def test_clone_dry_run_and_safe_update(self):
        result = self.bootstrap("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.checkout.exists())

        result = self.bootstrap()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.checkout / "file.txt").read_text(), "first")

        self.commit("second")
        result = self.bootstrap()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.checkout / "file.txt").read_text(), "first")

        (self.checkout / "file.txt").write_text("local", encoding="utf-8")
        result = self.bootstrap("--update-existing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local changes", result.stderr)
        self.assertEqual((self.checkout / "file.txt").read_text(), "local")

        self.git(self.checkout, "restore", "file.txt")
        result = self.bootstrap("--update-existing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.checkout / "file.txt").read_text(), "second")

    def test_rejects_non_checkout_destination(self):
        self.checkout.mkdir()
        result = self.bootstrap()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not a Git checkout", result.stderr)

    def test_rejects_wrong_branch_and_origin(self):
        self.assertEqual(self.bootstrap().returncode, 0)
        self.git(self.checkout, "checkout", "-b", "feature")
        result = self.bootstrap("--update-existing")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("switch to 'main'", result.stderr)

        self.git(self.checkout, "remote", "set-url", "origin", "wrong")
        result = self.bootstrap()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected", result.stderr)


if __name__ == "__main__":
    unittest.main()
