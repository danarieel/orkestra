from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / "workflows"


class RepositoryIntegrityTests(unittest.TestCase):
    def test_every_workflow_export_has_valid_nodes_and_connections(self) -> None:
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
                self.assertEqual(len(names), len(set(names)), f"{path.name}: duplicate node names")
                self.assertEqual(len(ids), len(set(ids)), f"{path.name}: duplicate node ids")

                known_names = set(names)
                for node in nodes:
                    if node.get("type") == "n8n-nodes-base.code":
                        code = node.get("parameters", {}).get("jsCode", "")
                        self.assertTrue(code.strip(), f"{path.name}: empty Code node {node['name']}")

                for source, outputs in workflow["connections"].items():
                    self.assertIn(source, known_names, f"{path.name}: unknown connection source {source}")
                    self.assertIsInstance(outputs, dict)
                    for groups in outputs.values():
                        self.assertIsInstance(groups, list)
                        for group in groups:
                            self.assertIsInstance(group, list)
                            for target in group:
                                self.assertIn(
                                    target.get("node"),
                                    known_names,
                                    f"{path.name}: {source} points to missing node {target.get('node')}",
                                )

    def test_runtime_workflows_are_exported_as_active(self) -> None:
        expected = ("pipeline-v0.json", "error-handler.json", "watchdog.json")
        for filename in expected:
            with self.subTest(workflow=filename):
                workflow = json.loads((WORKFLOWS / filename).read_text(encoding="utf-8"))
                self.assertIs(workflow.get("active"), True)

    def test_database_schema_keeps_core_relational_guards(self) -> None:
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
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, normalized)

    def test_compose_images_are_version_pinned(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        images = re.findall(r"^\s*image:\s*([^\s#]+)", compose, flags=re.MULTILINE)
        self.assertGreaterEqual(len(images), 4)
        for image in images:
            with self.subTest(image=image):
                self.assertIn(":", image, "Image must have an explicit version tag")
                self.assertFalse(image.endswith(":latest"), "Floating latest tags are not allowed")

    def test_agent_outputs_are_checked_before_result_composition(self) -> None:
        workflow = json.loads((WORKFLOWS / "pipeline-v0.json").read_text(encoding="utf-8"))
        code_nodes = {
            node["name"]: node.get("parameters", {}).get("jsCode", "")
            for node in workflow["nodes"]
            if node.get("type") == "n8n-nodes-base.code"
        }
        self.assertIn("Invalid Analyst output", code_nodes["Check Analyst"])
        self.assertIn("Invalid Reviewer output", code_nodes["Check Reviewer"])
        self.assertIn("non-approved result must identify a culprit", code_nodes["Check Reviewer"])

    def test_agent_prompts_match_the_current_grafana_setup(self) -> None:
        analyst = (ROOT / "prompts" / "analyst-prompt.js").read_text(encoding="utf-8")
        reviewer = (ROOT / "prompts" / "reviewer-prompt.js").read_text(encoding="utf-8")
        for prompt in (analyst, reviewer):
            self.assertIn("дашборд проекта", prompt)
            self.assertNotIn("дашбордов пока нет", prompt)

    def test_dispatcher_output_is_validated_before_field_mapping(self) -> None:
        workflow = json.loads((WORKFLOWS / "pipeline-v0.json").read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in workflow["nodes"]}
        assignments = nodes["Edit Fields"]["parameters"]["assignments"]["assignments"]
        names = {item["name"] for item in assignments}
        self.assertIn("type", names)
        self.assertIn("summary", names)
        self.assertNotIn("=type", names)
        self.assertNotIn("=summary", names)
        validator = nodes["Check Dispatcher"]
        self.assertIn("Invalid Dispatcher output", validator["parameters"]["jsCode"])
        self.assertEqual(validator.get("onError"), "continueErrorOutput")
        self.assertEqual(
            workflow["connections"]["Check Dispatcher"]["main"][1][0]["node"],
            "Log dispatcher failed",
        )
        success_targets = {
            target["node"]
            for target in workflow["connections"]["Check Dispatcher"]["main"][0]
        }
        self.assertEqual(success_targets, {"Edit Fields", "Log dispatcher"})
        self.assertEqual(
            workflow["connections"]["HTTP to Dispatcher"]["main"][0][0]["node"],
            "Check Dispatcher",
        )
        self.assertEqual(
            len(workflow["connections"]["HTTP to Dispatcher"]["main"][0]),
            1,
        )

    def test_dispatcher_failure_uses_the_same_stage_as_dispatcher_success(self) -> None:
        workflow = json.loads((WORKFLOWS / "pipeline-v0.json").read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in workflow["nodes"]}
        success_stage = nodes["Log dispatcher"]["parameters"]["columns"]["value"]["stage"]
        failed_stage = nodes["Log dispatcher failed"]["parameters"]["columns"]["value"]["stage"]
        self.assertEqual(success_stage, 1)
        self.assertEqual(failed_stage, success_stage)

    def test_watchdog_timeout_exceeds_the_pipeline_request_budget(self) -> None:
        workflow = json.loads((WORKFLOWS / "watchdog.json").read_text(encoding="utf-8"))
        query = next(
            node["parameters"]["query"]
            for node in workflow["nodes"]
            if node.get("name") == "Close stale runs"
        )
        self.assertIn("interval '35 minutes'", query)
        self.assertIn("within 35 minutes", query)

    def test_restore_check_validates_both_postgres_databases(self) -> None:
        script = (ROOT / "scripts" / "restore-check.sh").read_text(encoding="utf-8")
        self.assertIn("backups/n8n-*.sql.gz", script)
        self.assertIn("backups/orkestra-*.sql.gz", script)
        self.assertIn("workflow_entity", script)
        self.assertIn("credentials_entity", script)
        self.assertIn("execution_entity", script)
        self.assertIn("restore_check_n8n_", script)
        self.assertIn("restore_check_", script)

    def test_workflow_export_is_staged_and_does_not_prune_by_default(self) -> None:
        script = (ROOT / "scripts" / "export-workflows.sh").read_text(encoding="utf-8")
        self.assertIn("PRUNE_STALE", script)
        self.assertIn("workflow filename collision", script)
        self.assertIn("mktemp -d workflows/.export.", script)
        self.assertNotIn("rm -f workflows/*.json", script)
        self.assertIn("remote_file=", script)

    def test_example_environment_contains_only_placeholders_for_secrets(self) -> None:
        env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for line in env_example.splitlines():
            if not line or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if any(marker in key.upper() for marker in ("PASSWORD", "KEY", "TOKEN", "SECRET")):
                with self.subTest(key=key):
                    self.assertTrue(value.startswith("CHANGE_ME"), f"{key} must remain a placeholder")


if __name__ == "__main__":
    unittest.main()
