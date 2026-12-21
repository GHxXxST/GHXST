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


if __name__ == "__main__":
    unittest.main()
