from __future__ import annotations

import gzip
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKUP_SCRIPT = ROOT / "scripts" / "backup-db.sh"


class BackupScriptIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary_directory.name)
        (self.project / "scripts").mkdir()
        (self.project / "backups").mkdir()
        shutil.copy2(BACKUP_SCRIPT, self.project / "scripts" / "backup-db.sh")

        self.bin_directory = self.project / "bin"
        self.bin_directory.mkdir()
        docker = self.bin_directory / "docker"
        docker.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "database=\"$9\"\n"
            "if [[ \"${FAIL_DATABASE:-}\" == \"$database\" ]]; then\n"
            "  printf '%s\\n' 'synthetic pg_dump failure' >&2\n"
            "  exit 23\n"
            "fi\n"
            "printf 'synthetic dump for %s\\n' \"$database\"\n",
            encoding="utf-8",
        )
        docker.chmod(0o755)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_backup(self, **environment: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PATH"] = f"{self.bin_directory}{os.pathsep}{env['PATH']}"
        env.update(environment)
        return subprocess.run(
            ["bash", str(self.project / "scripts" / "backup-db.sh")],
            cwd=self.project,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_creates_private_valid_archives_for_both_databases(self) -> None:
        result = self.run_backup()

        self.assertEqual(result.returncode, 0, result.stderr)
        archives = sorted((self.project / "backups").glob("*.sql.gz"))
        self.assertEqual(len(archives), 2)

        for archive in archives:
            with self.subTest(archive=archive.name):
                self.assertIn(archive.name.split("-", 1)[0], {"orkestra", "n8n"})
                self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
                restored_text = gzip.decompress(archive.read_bytes()).decode("utf-8")
                self.assertIn("synthetic dump for", restored_text)

        self.assertFalse(list((self.project / "backups").glob(".*.??????.sql.gz")))

    def test_failed_second_dump_does_not_publish_partial_archive(self) -> None:
        result = self.run_backup(FAIL_DATABASE="n8n")

        self.assertNotEqual(result.returncode, 0)
        archives = list((self.project / "backups").glob("*.sql.gz"))
        self.assertEqual(len(archives), 1)
        self.assertTrue(archives[0].name.startswith("orkestra-"))
        self.assertFalse(list((self.project / "backups").glob(".n8n.*")))

    def test_backup_retention_is_opt_in(self) -> None:
        backups = self.project / "backups"
        for database in ("orkestra", "n8n"):
            old_archive = backups / f"{database}-old.sql.gz"
            old_archive.write_bytes(b"old synthetic archive")
            os.utime(old_archive, (1, 1))

        result = self.run_backup()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((backups / "orkestra-old.sql.gz").exists())
        self.assertTrue((backups / "n8n-old.sql.gz").exists())

        result = self.run_backup(PRUNE_BACKUPS="1", KEEP="1")

        self.assertEqual(result.returncode, 0, result.stderr)
        for database in ("orkestra", "n8n"):
            archives = list(backups.glob(f"{database}-*.sql.gz"))
            with self.subTest(database=database):
                self.assertEqual(len(archives), 1)
                self.assertNotEqual(archives[0].name, f"{database}-old.sql.gz")


if __name__ == "__main__":
    unittest.main()
