from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

from src.pii_mask import (
    _added_lines,
    _is_forbidden_path,
    _is_historical_warning,
    _forbidden_paths,
    mask_sensitive_text,
    scan_text,
)

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / "workflows"


def load_json(path: Path) -> dict:
    """Load a UTF-8 JSON file from the repository."""
    return json.loads(path.read_text(encoding="utf-8"))


class RepositoryIntegrityTests(unittest.TestCase):
    def test_all_workflow_exports_have_unique_nodes_and_valid_connections(self) -> None:
        workflow_files = sorted(WORKFLOWS.glob("*.json"))
        self.assertTrue(workflow_files, "No workflow exports found")

        for path in workflow_files:
            with self.subTest(workflow=path.name):
                workflow = json.loads(path.read_text(encoding="utf-8"))
                self.assertIsInstance(workflow.get("nodes"), list)
                self.assertIsInstance(workflow.get("connections"), dict)

                nodes = workflow["nodes"]
                names = [node.get("name") for node in nodes]
                ids = [node.get("id") for node in nodes]
                self.assertTrue(all(names), f"{path.name}: node without a name")
                self.assertTrue(all(ids), f"{path.name}: node without an id")
                self.assertEqual(
                    len(names), len(set(names)), f"{path.name}: duplicate names"
                )
                self.assertEqual(len(ids), len(set(ids)), f"{path.name}: duplicate ids")

                known_names = set(names)
                for node in nodes:
                    if node.get("type") == "n8n-nodes-base.code":
                        code = node.get("parameters", {}).get("jsCode", "")
                        self.assertTrue(
                            code.strip(), f"{path.name}: empty Code node {node['name']}"
                        )

                for source, outputs in workflow["connections"].items():
                    self.assertIn(
                        source, known_names, f"{path.name}: unknown source {source}"
                    )
                    for groups in outputs.values():
                        for group in groups:
                            for target in group:
                                self.assertIn(
                                    target.get("node"),
                                    known_names,
                                    f"{path.name}: missing target {target.get('node')}",
                                )

    def test_runtime_workflows_are_exported_as_active(self) -> None:
        for filename in (
            "pipeline-v0.json",
            "dispatcher-v0.json",
            "error-handler.json",
            "watchdog.json",
        ):
            with self.subTest(workflow=filename):
                workflow = load_json(WORKFLOWS / filename)
                self.assertIs(workflow.get("active"), True)

    def test_prompt_sources_match_embedded_code_nodes(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        analyst = (ROOT / "prompts" / "analyst-prompt.js").read_text(encoding="utf-8")
        reviewer = (ROOT / "prompts" / "reviewer-prompt.js").read_text(encoding="utf-8")
        self.assertEqual(nodes["Analyst prompt"]["parameters"]["jsCode"], analyst)
        self.assertEqual(nodes["Reviewer prompt"]["parameters"]["jsCode"], reviewer)

        reviewer_workflow = load_json(WORKFLOWS / "reviewer-v0.json")
        reviewer_node = next(
            node
            for node in reviewer_workflow["nodes"]
            if node["name"] == "Reviewer input"
        )
        self.assertEqual(reviewer_node["parameters"]["jsCode"], reviewer)

    def test_dispatcher_fields_are_mapped_without_invalid_leading_equals(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        assignments = nodes["Edit Fields"]["parameters"]["assignments"]["assignments"]
        names = {item["name"] for item in assignments}
        self.assertTrue({"thought", "type", "summary", "needs_clarification"} <= names)
        self.assertFalse(any(name.startswith("=") for name in names))
        self.assertIn(
            "Invalid Dispatcher output",
            nodes["Check Dispatcher"]["parameters"]["jsCode"],
        )
        self.assertEqual(
            workflow["connections"]["HTTP to Dispatcher"]["main"][0][0]["node"],
            "Check Dispatcher",
        )
        self.assertEqual(
            workflow["connections"]["Check Dispatcher"]["main"][1][0]["node"],
            "Mask dispatcher failure",
        )

    def test_analyst_and_reviewer_outputs_have_runtime_validation(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        self.assertIn(
            "Invalid Analyst output", nodes["Check Analyst"]["parameters"]["jsCode"]
        )
        self.assertIn(
            "Invalid Reviewer output", nodes["Check Reviewer"]["parameters"]["jsCode"]
        )
        self.assertEqual(nodes["Check Analyst"].get("onError"), "continueErrorOutput")
        self.assertEqual(nodes["Check Reviewer"].get("onError"), "continueErrorOutput")

    def test_audit_masker_is_embedded_in_all_database_write_paths(self) -> None:
        helper = (ROOT / "prompts" / "audit-mask.js").read_text(encoding="utf-8")
        pipeline = load_json(WORKFLOWS / "pipeline-v0.json")
        pipeline_nodes = {node["name"]: node for node in pipeline["nodes"]}
        mask_nodes = (
            "Mask input",
            "Mask dispatcher audit",
            "Mask analyst audit",
            "Mask reviewer audit",
            "Mask dispatcher failure",
            "Mask analyst failure",
            "Mask reviewer failure",
        )
        for name in mask_nodes:
            with self.subTest(node=name):
                self.assertEqual(pipeline_nodes[name]["parameters"]["jsCode"], helper)

        values = {
            name: node["parameters"].get("columns", {}).get("value", {})
            for name, node in pipeline_nodes.items()
            if node.get("type") == "n8n-nodes-base.postgres"
        }
        self.assertIn("Mask input", values["Create run"]["input"])
        self.assertIn("4000", helper)
        self.assertIn("Form input is empty", helper)
        self.assertIn("Form input must be a string", helper)
        self.assertIn(
            "Mask input",
            pipeline_nodes["HTTP to Dispatcher"]["parameters"]["jsonBody"],
        )
        assignments = (
            pipeline_nodes["Edit Fields"]["parameters"]["assignments"]["assignments"]
        )
        thought_assignment = next(
            item for item in assignments if item["name"] == "thought"
        )
        self.assertIn("Mask input", thought_assignment["value"])
        self.assertIn("Mask dispatcher audit", values["Log dispatcher"]["output"])
        self.assertIn("Mask analyst audit", values["Log analyst"]["output"])
        self.assertIn("Mask reviewer audit", values["Log reviewer"]["output"])
        self.assertIn("Mask input", values["Log dispatcher failed"]["input"])
        self.assertIn("Mask input", values["Log analyst failed"]["input"])
        self.assertIn("Mask input", values["Log reviewer failed"]["input"])

        error_workflow = load_json(WORKFLOWS / "error-handler.json")
        error_nodes = {node["name"]: node for node in error_workflow["nodes"]}
        self.assertEqual(error_nodes["Mask error"]["parameters"]["jsCode"], helper)
        self.assertIn(
            "audit_payload",
            error_nodes["Mark run failed"]["parameters"]["columns"]["value"]["error"],
        )

    def test_agent_schemas_and_runtime_validators_enforce_size_limits(self) -> None:
        analyst_schema = load_json(ROOT / "prompts" / "analyst.schema.json")
        reviewer_schema = load_json(ROOT / "prompts" / "reviewer.schema.json")
        self.assertIs(analyst_schema["additionalProperties"], False)
        self.assertEqual(analyst_schema["properties"]["rationale"]["maxLength"], 1500)
        self.assertEqual(analyst_schema["properties"]["answer"]["maxLength"], 3000)
        self.assertIs(reviewer_schema["additionalProperties"], False)
        self.assertEqual(reviewer_schema["properties"]["summary"]["maxLength"], 1000)
        detail_schema = (
            reviewer_schema["properties"]["issues"]["items"]["properties"]["detail"]
        )
        self.assertEqual(detail_schema["maxLength"], 1000)

        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        self.assertIn(
            "unexpected field", nodes["Check Dispatcher"]["parameters"]["jsCode"]
        )
        self.assertIn("1500", nodes["Check Analyst"]["parameters"]["jsCode"])
        self.assertIn("3000", nodes["Check Analyst"]["parameters"]["jsCode"])
        self.assertIn("1000", nodes["Check Reviewer"]["parameters"]["jsCode"])

    def test_active_dispatcher_masks_and_validates_persisted_data(self) -> None:
        helper = (ROOT / "prompts" / "audit-mask.js").read_text(encoding="utf-8")
        validator = (ROOT / "prompts" / "dispatcher-validate.js").read_text(
            encoding="utf-8"
        )
        workflow = load_json(WORKFLOWS / "dispatcher-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        self.assertEqual(nodes["Mask input"]["parameters"]["jsCode"], helper)
        self.assertEqual(nodes["Mask dispatcher audit"]["parameters"]["jsCode"], helper)
        self.assertEqual(nodes["Check Dispatcher"]["parameters"]["jsCode"], validator)
        self.assertEqual(
            workflow["connections"]["On form submission"]["main"][0][0]["node"],
            "Mask input",
        )
        self.assertEqual(
            workflow["connections"]["HTTP Request"]["main"][0][0]["node"],
            "Check Dispatcher",
        )
        self.assertEqual(
            workflow["connections"]["Check Dispatcher"]["main"][0][0]["node"],
            "Mask dispatcher audit",
        )
        insert = nodes["Insert rows in a table"]["parameters"]["columns"]
        self.assertIn("Mask input", insert["value"]["input"])
        self.assertIn("Mask dispatcher audit", insert["value"]["result"])
        self.assertIn("$execution.id", insert["value"]["n8n_execution_id"])

    def test_dispatcher_failure_uses_stage_one(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        failed_stage = (
            nodes["Log dispatcher failed"]["parameters"]["columns"]["value"]["stage"]
        )
        self.assertEqual(failed_stage, 1)

    def test_failure_summary_uses_sanitized_agent_task_error(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        error_value = (
            nodes["Finish run failed"]["parameters"]["columns"]["value"]["error"]
        )
        self.assertEqual(
            error_value,
            "Agent execution failed. See the sanitized agent task record for details.",
        )
        self.assertNotIn("$json.error", error_value)

    def test_watchdog_timeout_covers_configured_pipeline_request_budget(self) -> None:
        workflow = json.loads((WORKFLOWS / "watchdog.json").read_text(encoding="utf-8"))
        query = next(
            node["parameters"]["query"]
            for node in workflow["nodes"]
            if node.get("name") == "Close stale runs"
        )
        self.assertIn("interval '35 minutes'", query)

    def test_database_schema_keeps_relational_guards(self) -> None:
        schema = (ROOT / "db" / "01-schema.sql").read_text(encoding="utf-8")
        normalized = re.sub(r"\s+", " ", schema.lower())
        for fragment in (
            "create table agents",
            "create table pipeline_runs",
            "create table agent_tasks",
            "references pipeline_runs(id) on delete cascade",
            "references agents(id)",
            "unique (run_id, stage, attempt)",
            "check (status in",
            "create index idx_runs_status",
            "create index idx_tasks_run",
            "create index idx_runs_execution_id",
            "create table schema_migrations",
            "constraint agent_tasks_stage_positive check (stage > 0)",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, normalized)

    def test_markdown_relative_links_and_images_resolve(self) -> None:
        markdown_files = sorted(ROOT.rglob("*.md"))
        self.assertTrue(markdown_files, "No Markdown documentation found")
        root = ROOT.resolve()

        for markdown_file in markdown_files:
            content = markdown_file.read_text(encoding="utf-8")
            for match in re.finditer(r"!?\[[^\]]*\]\(([^)]+)\)", content):
                target = match.group(1).strip().split(maxsplit=1)[0].strip("<>")
                parsed = urlsplit(target)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue

                relative_target = Path(unquote(parsed.path))
                resolved = (markdown_file.parent / relative_target).resolve()
                with self.subTest(document=markdown_file.relative_to(ROOT), target=target):
                    self.assertTrue(
                        resolved.is_relative_to(root),
                        "Relative link escapes the repository root",
                    )
                    self.assertTrue(resolved.exists(), "Broken relative link or image")

    def test_readme_references_existing_architecture_screenshots(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        screenshots = re.findall(r"!\\[[^\\]]*\\]\\((docs/img/[^)]+)\\)", readme)

        self.assertIn("docs/img/n8n-canvas.png", screenshots)
        self.assertIn("docs/img/grafana-dashboard.png", screenshots)
        for screenshot in screenshots:
            image_path = ROOT / screenshot
            with self.subTest(screenshot=screenshot):
                self.assertTrue(image_path.is_file(), "README references a missing screenshot")

    def test_readme_contains_required_english_engineering_sections(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for heading in (
            "## Description",
            "## Stack",
            "## Architecture",
            "## Agent Roles",
            "## Workflow Lifecycle",
            "## Database",
            "## Configuration",
            "## Quick Start",
            "## Operations",
            "## Backup and Restore",
            "## Testing",
            "## Security",
            "## Limitations",
            "## Troubleshooting",
            "## License",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, readme)
        self.assertIn("```mermaid", readme)
        self.assertNotIn("## Русский", readme)

    def test_workflow_guide_uses_safe_dynamic_run_queries(self) -> None:
        guide = (ROOT / "docs" / "how-it-works.md").read_text(encoding="utf-8")
        self.assertNotIn("id = 75", guide)
        self.assertIn("WHERE id = (SELECT max(id) FROM pipeline_runs)", guide)
        self.assertIn("WHERE id = -1", guide)

    def test_n8n_does_not_persist_raw_execution_payloads(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        n8n = compose.split("  n8n:", 1)[1].split("  grafana:", 1)[0]
        self.assertIn('EXECUTIONS_DATA_SAVE_ON_SUCCESS: "none"', n8n)
        self.assertIn('EXECUTIONS_DATA_SAVE_ON_ERROR: "none"', n8n)
        self.assertIn('EXECUTIONS_DATA_SAVE_ON_PROGRESS: "false"', n8n)
        self.assertIn('EXECUTIONS_DATA_SAVE_MANUAL_EXECUTIONS: "false"', n8n)
        self.assertIn('EXECUTIONS_DATA_MAX_AGE: "336"', n8n)

    def test_postgres_healthcheck_waits_for_both_databases(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        postgres = compose.split("  postgres:", 1)[1].split("  ollama:", 1)[0]
        self.assertIn("-d orkestra", postgres)
        self.assertIn("-d n8n", postgres)
        self.assertIn("start_period: 30s", postgres)

    def test_compose_services_disable_privilege_escalation(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        for service in ("postgres", "ollama", "n8n", "grafana"):
            block = compose.split(f"  {service}:\n", 1)[1]
            block = block.split("\n\n  ", 1)[0]
            with self.subTest(service=service):
                self.assertIn('security_opt: ["no-new-privileges:true"]', block)

    def test_compose_images_are_pinned_and_ports_are_loopback_only(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        images = re.findall(r"^\s*image:\s*([^\s#]+)", compose, flags=re.MULTILINE)
        self.assertEqual(len(images), 4)
        self.assertIn("ollama/ollama:0.40.21", images)
        self.assertIn("n8nio/n8n:2.50.7", images)
        self.assertIn("grafana/grafana-oss:13.3.2", images)
        self.assertIn('N8N_BLOCK_ENV_ACCESS_IN_NODE: "true"', compose)
        self.assertIn('N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS: "true"', compose)
        for image in images:
            with self.subTest(image=image):
                self.assertIn(":", image)
                self.assertFalse(image.endswith(":latest"))
        published_ports = re.findall(
            r'^\s*-\s*"([^"]+:\d+)"', compose, flags=re.MULTILINE
        )
        self.assertTrue(published_ports)
        self.assertTrue(all(port.startswith("127.0.0.1:") for port in published_ports))

    def test_export_script_is_staged_and_stale_pruning_is_opt_in(self) -> None:
        script = (ROOT / "scripts" / "export-workflows.sh").read_text(encoding="utf-8")
        self.assertIn("mktemp /tmp/orkestra-workflows.", script)
        self.assertIn("mktemp -d workflows/.export.", script)
        self.assertIn("PRUNE_STALE", script)
        self.assertNotIn("rm -f workflows/*.json", script)
        self.assertIn("--check-files", script)

    def test_restore_check_validates_both_databases(self) -> None:
        script = (ROOT / "scripts" / "restore-check.sh").read_text(encoding="utf-8")
        for marker in (
            "backups/orkestra-*.sql.gz",
            "backups/n8n-*.sql.gz",
            "workflow_entity",
            "credentials_entity",
            "execution_entity",
            "restore_check_n8n_",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, script)

    def test_grafana_role_password_is_read_from_container_environment(self) -> None:
        script = (ROOT / "db" / "02-grafana-ro.sh").read_text(encoding="utf-8")
        self.assertIn("\\getenv pw GRAFANA_DB_PASSWORD", script)
        self.assertNotIn("-v pw=", script)

    def test_grafana_run_variable_is_not_custom_and_sql_is_parameterized(self) -> None:
        dashboard = load_json(ROOT / "grafana" / "dashboards" / "orkestra.json")
        variable = next(
            item
            for item in dashboard["spec"]["variables"]
            if item["spec"]["name"] == "run"
        )
        self.assertIs(variable["spec"]["allowCustomValue"], False)
        variable_sql = variable["spec"]["query"]["spec"]["rawSql"]
        self.assertNotIn("input->>'thought'", variable_sql)
        self.assertNotIn("Хочу добавить", variable["spec"]["current"]["text"])

        for panel_id in ("panel-11", "panel-12", "panel-9"):
            element = dashboard["spec"]["elements"][panel_id]
            query_spec = (
                element["spec"]["data"]["spec"]["queries"][0]["spec"]["query"]["spec"]
            )
            query = query_spec["rawSql"]
            with self.subTest(panel=panel_id):
                self.assertIn("${run:sqlstring}", query)
                self.assertIn("^[0-9]+$", query)
                self.assertNotIn("$run", query)

        metadata = dashboard["metadata"]
        self.assertNotIn("grafana.app/createdBy", metadata.get("annotations", {}))
        self.assertNotIn("grafana.app/updatedBy", metadata.get("annotations", {}))

    def test_database_migrations_are_transactional_and_non_destructive(self) -> None:
        migration_dir = ROOT / "db" / "migrations"
        migrations = sorted(migration_dir.glob("*.sql"))
        self.assertTrue(migrations)
        for migration in migrations:
            sql = migration.read_text(encoding="utf-8").lower()
            with self.subTest(migration=migration.name):
                self.assertIn("begin;", sql)
                self.assertIn("commit;", sql)
                self.assertIn("insert into schema_migrations", sql)
                self.assertNotIn("drop table", sql)
                self.assertNotIn("drop database", sql)

        runner = (ROOT / "scripts" / "migrate-db.sh").read_text(encoding="utf-8")
        self.assertIn("ON_ERROR_STOP=1", runner)
        self.assertIn("schema_migrations", runner)
        self.assertNotIn("down -v", runner)
        self.assertNotIn("rm -rf", runner)

    def test_backup_retention_is_validated_and_archives_are_private(self) -> None:
        script = (ROOT / "scripts" / "backup-db.sh").read_text(encoding="utf-8")
        self.assertIn("umask 077", script)
        self.assertIn("PRUNE_BACKUPS", script)
        self.assertIn("KEEP must be between 1 and 1000", script)
        self.assertIn("gzip -t", script)
        self.assertIn("mktemp --suffix=.sql.gz", script)
        self.assertIn('if [ "${PRUNE_BACKUPS:-0}" = "1" ]', script)

    def test_thinking_fixtures_are_synthetic_and_cover_both_paths(self) -> None:
        without_thinking = load_json(ROOT / "tests" / "thinking" / "false.txt")
        with_thinking = load_json(ROOT / "tests" / "thinking" / "true.txt")
        self.assertNotIn("thinking", without_thinking["message"])
        self.assertEqual(
            with_thinking["message"]["thinking"],
            "synthetic reasoning payload used only to test the presence "
            "of the thinking field",
        )
        self.assertEqual(with_thinking["model"], "synthetic-model")

    def test_tracked_files_exclude_local_secrets_and_database_dumps(self) -> None:
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        paths = result.stdout.decode("utf-8").split("\0")
        for path in paths:
            if not path:
                continue
            with self.subTest(path=path):
                self.assertNotEqual(path, ".env")
                self.assertFalse(path.startswith("backups/"))
                self.assertFalse(path.startswith("private/"))
                self.assertFalse(
                    path.endswith((".sql.gz", ".dump", ".sqlite", ".sqlite3"))
                )

    def test_sensitive_scanner_masks_json_secret_fields_and_pii(self) -> None:
        samples = (
            ('{"password": "' + "synthetic-secret" + '"}', "[REDACTED_SECRET]"),
            ("email=" + "user" + "@example.test", "[REDACTED_EMAIL_ADDRESS]"),
            ("phone=+370 612 34567", "[REDACTED_PHONE_NUMBER]"),
            ("address=203.0.113." + "42", "[REDACTED_IPV4_ADDRESS]"),
        )
        for source, expected in samples:
            with self.subTest(expected=expected):
                masked = mask_sensitive_text(source)
                self.assertIn(expected, masked)
                self.assertNotIn("synthetic-secret", masked)
                self.assertNotIn("user" + "@example.test", masked)
                self.assertNotIn("612 34567", masked)
                self.assertNotIn("203.0.113." + "42", masked)

    def test_change_me_placeholders_are_not_reported_as_secrets(self) -> None:
        self.assertEqual(scan_text("POSTGRES_PASSWORD=CHANGE_ME"), [])

    def test_history_diff_parser_tracks_added_lines_and_paths(self) -> None:
        patch = (
            "diff --git a/config.txt b/config.txt\n"
            "--- a/config.txt\n"
            "+++ b/config.txt\n"
            "@@ -1,0 +2 @@\n"
            "+synthetic value\n"
        )
        self.assertEqual(
            list(_added_lines(patch)), [("config.txt", 2, "synthetic value")]
        )

    def test_legacy_history_warnings_are_limited_to_known_lines(self) -> None:
        self.assertTrue(
            _is_historical_warning("workflows/error-handler.json", "email address", 197)
        )
        self.assertFalse(
            _is_historical_warning("workflows/error-handler.json", "email address", 198)
        )
        self.assertFalse(
            _is_historical_warning("workflows/error-handler.json", "private key", 197)
        )
        self.assertTrue(
            _is_historical_warning("tests/test_pii_mask.py", "email address", 83)
        )
        self.assertTrue(_is_historical_warning("README.md", "secret assignment", 103))
        self.assertTrue(_is_historical_warning("README.md", "secret assignment", 109))
        self.assertTrue(_is_historical_warning("README.md", "secret assignment", 273))
        self.assertTrue(
            _is_historical_warning("docs/readme-ru.md", "secret assignment", 103)
        )
        self.assertFalse(
            _is_historical_warning("README.md", "secret assignment", 110)
        )
        self.assertFalse(
            _is_historical_warning("tests/test_pii_mask.py", "email address", 84)
        )

    def test_binary_diff_paths_are_checked_without_unified_headers(self) -> None:
        binary_diff = (
            "diff --git a/backups/private.sql.gz b/backups/private.sql.gz\n"
            "new file mode 100644\n"
            "Binary files /dev/null and b/backups/private.sql.gz differ\n"
        )
        self.assertEqual(
            _forbidden_paths(binary_diff, ["backups/private.sql.gz"]),
            {"backups/private.sql.gz"},
        )
        self.assertEqual(
            _forbidden_paths(binary_diff, ["nested/.env.production"]),
            {"nested/.env.production"},
        )

    def test_local_secret_and_dump_paths_are_forbidden(self) -> None:
        for path in (
            ".env",
            ".env.production",
            "nested/.env",
            "nested/.env.production",
            "nested/.envrc",
            "nested/.secrets",
            "backups/db.sql.gz",
            "backups/database.backup",
            "data/old.bak",
            "logs/app.log",
            "logs/app.log.1",
            "private/notes.md",
            "data/state.db",
        ):
            with self.subTest(path=path):
                self.assertTrue(_is_forbidden_path(path))
        self.assertFalse(_is_forbidden_path(".env.example"))
        self.assertFalse(_is_forbidden_path("nested/.env.example"))
        self.assertFalse(_is_forbidden_path("db/01-schema.sql"))


    def test_watchdog_only_closes_orphaned_runs_without_execution_ids(self) -> None:
        workflow = load_json(WORKFLOWS / "watchdog.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        query = nodes["Close stale runs"]["parameters"]["query"]
        self.assertIn("status = 'running'", query)
        self.assertIn("n8n_execution_id IS NULL", query)
        self.assertIn("created_at < now() - interval '35 minutes'", query)
        self.assertNotIn("n8n_execution_id IS NOT NULL", query)

    def test_all_pipeline_llm_calls_have_bounded_retries(self) -> None:
        workflow = load_json(WORKFLOWS / "pipeline-v0.json")
        nodes = {node["name"]: node for node in workflow["nodes"]}
        for name in ("HTTP to Dispatcher", "HTTP to Analyst", "HTTP to Reviewer"):
            with self.subTest(node=name):
                node = nodes[name]
                self.assertIs(node.get("retryOnFail"), True)
                self.assertEqual(node.get("maxTries"), 2)
                self.assertEqual(node.get("waitBetweenTries"), 3000)
                self.assertGreater(node["parameters"]["options"]["timeout"], 0)


if __name__ == "__main__":
    unittest.main()
