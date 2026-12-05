from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION_SCRIPT = ROOT / "scripts" / "migrate-db.sh"
MIGRATION_FILE = ROOT / "db" / "migrations" / "001-integrity-constraints.sql"


class MigrationRunnerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary_directory.name)
        (self.project / "scripts").mkdir()
        migration_directory = self.project / "db" / "migrations"
        migration_directory.mkdir(parents=True)
        shutil.copy2(MIGRATION_SCRIPT, self.project / "scripts" / "migrate-db.sh")
        shutil.copy2(MIGRATION_FILE, migration_directory / MIGRATION_FILE.name)

        self.bin_directory = self.project / "bin"
        self.bin_directory.mkdir()
        docker = self.bin_directory / "docker"
        docker.write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            "import re\n"
            "import sys\n"
            "from pathlib import Path\n"
            "arguments = sys.argv[1:]\n"
            "command = ' '.join(arguments)\n"
            "state = Path(os.environ['FAKE_MIGRATIONS_STATE'])\n"
            "if 'CREATE TABLE IF NOT EXISTS schema_migrations' in command:\n"
            "    raise SystemExit(0)\n"
            "if '-tA' in command:\n"
            "    version = arguments[-1]\n"
            "    applied = state.read_text(encoding='utf-8').splitlines() if state.exists() else []\n"
            "    if version in applied:\n"
            "        print('1')\n"
            "    raise SystemExit(0)\n"
            "sql = sys.stdin.read()\n"
            "match = re.search(r\"VALUES\\s*\\('([^']+)'\\)\", sql)\n"
            "if not match:\n"
            "    print('migration version missing', file=sys.stderr)\n"
            "    raise SystemExit(24)\n"
            "with state.open('a', encoding='utf-8') as stream:\n"
            "    stream.write(match.group(1) + '\\n')\n",
            encoding="utf-8",
        )
        docker.chmod(0o755)
        self.state_file = self.project / "applied-migrations.txt"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_migrations(self) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PATH"] = f"{self.bin_directory}{os.pathsep}{env['PATH']}"
        env["FAKE_MIGRATIONS_STATE"] = str(self.state_file)
        return subprocess.run(
            ["bash", str(self.project / "scripts" / "migrate-db.sh")],
            cwd=self.project,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_migration_runner_applies_each_version_once(self) -> None:
        first = self.run_migrations()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("apply: 001-integrity-constraints", first.stdout)
        self.assertEqual(
            self.state_file.read_text(encoding="utf-8").splitlines(),
            ["001-integrity-constraints"],
        )

        second = self.run_migrations()

        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("skip: 001-integrity-constraints already applied", second.stdout)
        self.assertEqual(
            self.state_file.read_text(encoding="utf-8").splitlines(),
            ["001-integrity-constraints"],
        )


if __name__ == "__main__":
    unittest.main()
