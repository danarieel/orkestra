from __future__ import annotations

import gzip
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RESTORE_SCRIPT = ROOT / "scripts" / "restore-check.sh"


class RestoreCheckIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.project = Path(self.temporary_directory.name)
        (self.project / "scripts").mkdir()
        backups = self.project / "backups"
        backups.mkdir()
        shutil.copy2(RESTORE_SCRIPT, self.project / "scripts" / "restore-check.sh")

        for database in ("orkestra", "n8n"):
            archive = backups / f"{database}-synthetic.sql.gz"
            archive.write_bytes(gzip.compress(b"-- synthetic database dump\n"))

        self.bin_directory = self.project / "bin"
        self.bin_directory.mkdir()
        docker = self.bin_directory / "docker"
        docker.write_text(
            "#!/usr/bin/env python3\n"
            "import os\n"
            "import sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "command = args[6] if len(args) > 6 else ''\n"
            "database = args[8] if len(args) > 8 else ''\n"
            "query = args[9] if len(args) > 9 else ''\n"
            "log = Path(os.environ['FAKE_RESTORE_LOG'])\n"
            "if 'SELECT 1 FROM pg_database' in query:\n"
            "    raise SystemExit(0)\n"
            "if 'CREATE DATABASE' in query or 'DROP DATABASE' in query:\n"
            "    action = 'CREATE DATABASE' if 'CREATE DATABASE' in query else 'DROP DATABASE'\n"
            "    with log.open('a', encoding='utf-8') as stream:\n"
            "        stream.write(action + ' ' + query.split()[-1] + '\\n')\n"
            "    raise SystemExit(0)\n"
            "if 'information_schema.tables' in query:\n"
            "    print('1')\n"
            "    raise SystemExit(0)\n"
            "if 'SELECT count(*)' in query:\n"
            "    print('1')\n"
            "    raise SystemExit(0)\n"
            "if '-q' in command:\n"
            "    sys.stdin.read()\n"
            "    fail_database = os.environ.get('FAIL_RESTORE_DATABASE', '')\n"
            "    if fail_database == 'orkestra' and database.startswith('restore_check_') and not database.startswith('restore_check_n8n_'):\n"
            "        raise SystemExit(25)\n"
            "    if fail_database == 'n8n' and database.startswith('restore_check_n8n_'):\n"
            "        raise SystemExit(25)\n"
            "    raise SystemExit(0)\n"
            "raise SystemExit(0)\n",
            encoding="utf-8",
        )
        docker.chmod(0o755)
        self.log_file = self.project / "restore-actions.log"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_restore_check(self, **environment: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PATH"] = f"{self.bin_directory}{os.pathsep}{env['PATH']}"
        env["FAKE_RESTORE_LOG"] = str(self.log_file)
        env.update(environment)
        return subprocess.run(
            ["bash", str(self.project / "scripts" / "restore-check.sh")],
            cwd=self.project,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

    def test_restores_both_databases_and_drops_only_temporary_databases(self) -> None:
        result = self.run_restore_check()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("restore-check: OK (Orkestra and n8n)", result.stdout)
        actions = self.log_file.read_text(encoding="utf-8").splitlines()
        created = [line for line in actions if line.startswith("CREATE DATABASE")]
        dropped = [line for line in actions if line.startswith("DROP DATABASE")]
        self.assertEqual(len(created), 2)
        self.assertEqual(len(dropped), 2)
        self.assertEqual(
            {line.split()[-1] for line in created},
            {line.split()[-1] for line in dropped},
        )

    def test_failed_restore_still_cleans_up_temporary_databases(self) -> None:
        result = self.run_restore_check(FAIL_RESTORE_DATABASE="orkestra")

        self.assertNotEqual(result.returncode, 0)
        actions = self.log_file.read_text(encoding="utf-8").splitlines()
        created = [line for line in actions if line.startswith("CREATE DATABASE")]
        dropped = [line for line in actions if line.startswith("DROP DATABASE")]
        self.assertEqual(len(created), 2)
        self.assertEqual(len(dropped), 2)
        self.assertEqual(
            {line.split()[-1] for line in created},
            {line.split()[-1] for line in dropped},
        )


if __name__ == "__main__":
    unittest.main()
