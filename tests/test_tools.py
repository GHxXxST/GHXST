import base64
import os
import unittest
from unittest.mock import patch

import ghxst_tools


class WorkspaceToolTests(unittest.TestCase):
    def test_path_allowlist_rejects_traversal_and_secrets(self):
        self.assertEqual(ghxst_tools.safe_repo_path("tests/test_runtime.py"), "tests/test_runtime.py")
        for path in ("../.env", ".env", "worker/../../secrets", "private/key.txt", "/etc/passwd"):
            with self.subTest(path=path):
                with self.assertRaises(ghxst_tools.WorkspaceError):
                    ghxst_tools.safe_repo_path(path)

    def test_tree_filters_non_allowlisted_paths(self):
        payload = {
            "sha": "tree-sha",
            "truncated": False,
            "tree": [
                {"path": "README.md", "type": "blob", "sha": "a"},
                {"path": "tests/test_runtime.py", "type": "blob", "sha": "b"},
                {"path": ".env", "type": "blob", "sha": "c"},
                {"path": "private/secret.txt", "type": "blob", "sha": "d"},
            ],
        }
        with patch.object(ghxst_tools, "github_json", return_value=payload):
            result = ghxst_tools.workspace_tree()
        paths = [item["path"] for item in result["items"]]
        self.assertEqual(paths, ["README.md", "tests/test_runtime.py"])
        self.assertEqual(result["tree_sha"], "tree-sha")

    def test_file_read_decodes_github_content(self):
        encoded = base64.b64encode(b"# actual README").decode("ascii")
        payload = {"type": "file", "path": "README.md", "sha": "blob-sha", "content": encoded}
        with patch.object(ghxst_tools, "github_json", return_value=payload):
            result = ghxst_tools.read_workspace_file("README.md")
        self.assertEqual(result["content"], "# actual README")
        self.assertEqual(result["sha"], "blob-sha")

    def test_manifest_never_exposes_token_value(self):
        secret = "ghp-never-return-this"
        with patch.dict(os.environ, {"GHXST_GITHUB_TOKEN": secret}):
            result = ghxst_tools.manifest()
        self.assertNotIn("test_dispatch_configured", result)
        self.assertNotIn(secret, repr(result))

    def test_fastapi_bridge_does_not_expose_test_dispatch(self):
        manifest = ghxst_tools.manifest()
        names = [tool["name"] for tool in manifest["tools"]]
        self.assertNotIn("dispatch_runtime_tests", names)
        self.assertFalse(hasattr(ghxst_tools, "dispatch_runtime_tests"))


if __name__ == "__main__":
    unittest.main()
