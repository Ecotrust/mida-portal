import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from shutil import copyfile


SCRIPT = Path(__file__).with_name("boostrap_development.py")
TEMPLATE = SCRIPT.parent.parent / "docker" / ".env.example"
SECRET_KEYS = (
    "SECRET_KEY",
    "DB_PASSWORD",
    "REDIS_PASSWORD",
    "DJANGO_SUPERUSER_PASSWORD",
)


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
        self.docker = self.app / "docker"
        self.docker.mkdir()
        copyfile(TEMPLATE, self.docker / ".env.example")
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
        self.assertFalse((self.docker / ".env").exists())
        self.assertFalse((self.docker / "static").exists())
        self.assertFalse((self.docker / "media").exists())
        self.assertFalse((self.docker / "backups").exists())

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

    def test_creates_configuration_and_preserves_it_on_rerun(self):
        result = self.bootstrap()
        self.assertEqual(result.returncode, 0, result.stderr)
        for directory in ("static", "media", "backups/sql"):
            self.assertTrue((self.docker / directory).is_dir())

        env = self.docker / ".env"
        content = env.read_text(encoding="utf-8")
        template = (self.docker / ".env.example").read_text(encoding="utf-8")
        template_lines = template.splitlines()
        env_lines = content.splitlines()
        self.assertEqual(len(template_lines), len(env_lines))
        tokens = []
        for original, configured in zip(template_lines, env_lines):
            key = original.partition("=")[0]
            if key in SECRET_KEYS:
                self.assertTrue(configured.startswith(key + "="))
                token = configured[len(key) + 1:]
                self.assertRegex(token, r"^[0-9a-f]{64}$")
                tokens.append(token)
            else:
                self.assertEqual(configured, original)
        self.assertEqual(len(set(tokens)), len(SECRET_KEYS))

        env.write_text(content + "\nCUSTOM_VALUE=keep\n", encoding="utf-8")
        result = self.bootstrap()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            env.read_text(encoding="utf-8"), content + "\nCUSTOM_VALUE=keep\n"
        )

    def test_missing_secret_in_template_is_reported(self):
        template = self.docker / ".env.example"
        template.write_text(
            template.read_text(encoding="utf-8").replace("DB_PASSWORD=\n", ""),
            encoding="utf-8",
        )
        result = self.bootstrap()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DB_PASSWORD", result.stderr)
        self.assertFalse((self.docker / ".env").exists())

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
