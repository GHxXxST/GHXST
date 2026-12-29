import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db_path = main.DB_PATH
        main.DB_PATH = Path(self.tmp.name) / "ghxst-test.sqlite3"

    def tearDown(self):
        main.DB_PATH = self.old_db_path
        self.tmp.cleanup()


    def test_agent_plan_persists_reviewable_tasks_without_execution(self):
        import json

        plan = {
            "summary": "Inspect a sample application safely",
            "tasks": [
                {"title": f"Task {i}", "description": "Review evidence", "success_criteria": "Evidence recorded", "risk": "low", "requires_approval": False}
                for i in range(1, 4)
            ],
        }
        with patch.object(main, "generate", return_value=json.dumps(plan)):
            result = main.agent_plan(main.AgentPlanBody(objective="Audit my test application"))
        self.assertEqual(result["status"], "planned")
        self.assertIn("No tools were executed", result["execution"])
        self.assertTrue(all(task["requires_approval"] for task in result["plan"]["tasks"]))
        saved = main.agent_tasks()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["objective"], "Audit my test application")

    def test_agent_plan_rejects_invalid_model_output_without_saving(self):
        with patch.object(main, "generate", return_value="not JSON"):
            with self.assertRaises(main.HTTPException) as error:
                main.agent_plan(main.AgentPlanBody(objective="Plan a useful task"))
        self.assertEqual(error.exception.status_code, 502)
        self.assertEqual(main.agent_tasks(), [])

    def test_chat_keeps_context_between_turns(self):
        prompts = []

        def fake_generate(prompt, max_tokens=None):
            prompts.append(prompt)
            return f"reply-{len(prompts)}"

        with patch.object(main, "generate", side_effect=fake_generate):
            first = main.chat(main.Body(message="My project is GHXST", conversation_id="test-thread"))
            second = main.chat(main.Body(message="What is my project?", conversation_id="test-thread"))

        self.assertEqual(first["conversation_id"], "test-thread")
        self.assertEqual(second["reply"], "reply-2")
        self.assertIn("My project is GHXST", prompts[1])
        self.assertIn("reply-1", prompts[1])

    def test_conversations_are_isolated(self):
        prompts = []

        def fake_generate(prompt, max_tokens=None):
            prompts.append(prompt)
            return "ok"

        with patch.object(main, "generate", side_effect=fake_generate):
            main.chat(main.Body(message="private thread A", conversation_id="thread-a"))
            main.chat(main.Body(message="thread B", conversation_id="thread-b"))

        self.assertNotIn("private thread A", prompts[1])

    def test_empty_chat_is_rejected(self):
        with self.assertRaises(main.HTTPException) as error:
            main.chat(main.Body(message="   "))
        self.assertEqual(error.exception.status_code, 400)

    def test_legacy_database_gets_conversation_column(self):
        import sqlite3

        legacy_path = Path(self.tmp.name) / "legacy.sqlite3"
        connection = sqlite3.connect(legacy_path)
        connection.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY, role TEXT, content TEXT, ts REAL)"
        )
        connection.commit()
        connection.close()
        main.DB_PATH = legacy_path

        connection = main.db()
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(messages)")}
        connection.close()

        self.assertIn("conversation_id", columns)


    def _create_task_for_lifecycle(self):
        import json
        plan = {
            "summary": "Lifecycle test",
            "tasks": [
                {"title": f"Step {i}", "description": "Do work", "success_criteria": "Evidence saved",
                 "risk": "low", "requires_approval": True, "status": "planned",
                 "approved": False, "attempts": 0, "evidence": None, "last_error": None}
                for i in range(3)
            ],
        }
        c = main.db()
        try:
            cur = c.execute(
                "INSERT INTO agent_tasks (objective, plan_json, status, created_at, updated_at) VALUES (?, ?, 'planned', ?, ?)",
                ("Test lifecycle objective", json.dumps(plan), 1.0, 1.0),
            )
            c.commit()
            return cur.lastrowid
        finally:
            c.close()

    def test_step_requires_approval_and_persists_completion_evidence(self):
        task_id = self._create_task_for_lifecycle()
        with self.assertRaises(main.HTTPException) as error:
            main.agent_task_step_start(task_id, 0)
        self.assertEqual(error.exception.status_code, 409)
        approved = main.agent_task_step_approve(task_id, 0, main.TaskStepApprovalBody(approved=True))
        self.assertEqual(approved["step"]["status"], "approved")
        started = main.agent_task_step_start(task_id, 0)
        self.assertEqual(started["step"]["status"], "running")
        self.assertEqual(started["step"]["attempts"], 1)
        completed = main.agent_task_step_complete(task_id, 0, main.TaskStepEvidenceBody(evidence="Validated expected output"))
        self.assertEqual(completed["step"]["status"], "completed")
        detail = main.agent_task_detail(task_id)
        self.assertEqual(detail["plan"]["tasks"][0]["evidence"], "Validated expected output")
        self.assertEqual(detail["status"], "in_progress")

    def test_failed_step_retry_clears_approval_and_requires_reapproval(self):
        task_id = self._create_task_for_lifecycle()
        main.agent_task_step_approve(task_id, 1, main.TaskStepApprovalBody(approved=True))
        main.agent_task_step_start(task_id, 1)
        failed = main.agent_task_step_fail(task_id, 1, main.TaskStepFailureBody(error="Temporary dependency failure"))
        self.assertEqual(failed["status"], "failed")
        reset = main.agent_task_step_retry(task_id, 1)
        self.assertEqual(reset["step"]["status"], "planned")
        self.assertFalse(reset["step"]["approved"])
        self.assertEqual(reset["status"], "planned")
        with self.assertRaises(main.HTTPException) as error:
            main.agent_task_step_start(task_id, 1)
        self.assertEqual(error.exception.status_code, 409)

    def test_task_detail_and_missing_step_are_handled(self):
        task_id = self._create_task_for_lifecycle()
        self.assertEqual(main.agent_task_detail(task_id)["id"], task_id)
        with self.assertRaises(main.HTTPException) as error:
            main.agent_task_step_approve(task_id, 99, main.TaskStepApprovalBody(approved=True))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
