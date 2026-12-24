from pathlib import Path
import unittest


WORKER = (Path(__file__).resolve().parents[1] / "worker" / "src" / "index.js").read_text(encoding="utf-8")


def route_block(start_marker, end_marker):
    start = WORKER.index(start_marker)
    end = WORKER.index(end_marker, start)
    return WORKER[start:end]


class WorkerApprovalSecurityTests(unittest.TestCase):
    def test_direct_workspace_write_route_is_disabled(self):
        route = route_block(
            'if(url.pathname==="/api/workspace/write"&&request.method==="POST"){',
            'if(url.pathname==="/api/agent/plan"&&request.method==="POST"){',
        )
        self.assertIn("Direct workspace writes are disabled", route)
        self.assertNotIn('method:"PUT"', route)
        self.assertNotIn("githubRequest(env,path", route)

    def test_direct_test_dispatch_route_is_disabled(self):
        route = route_block(
            'if(url.pathname==="/api/tools/tests/run"&&request.method==="POST"){',
            'if(url.pathname==="/api/workspace/tree"&&request.method==="GET"){',
        )
        self.assertIn("Direct test dispatch is disabled", route)
        self.assertNotIn("/actions/workflows/runtime-checks.yml/dispatches", route)

    def test_agent_execution_claims_approval_atomically(self):
        route = route_block(
            'if(url.pathname==="/api/agent/execute"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        self.assertIn("SET status='in_progress' WHERE id=?1 AND status='pending' AND expires_at>?2 RETURNING action_json", route)
        self.assertIn("claimed", route)
        self.assertIn("status='indeterminate'", route)

    def test_write_approval_binds_repository_path_sha_and_content(self):
        self.assertIn('content_sha256:await sha256Hex(plan.args.content)', WORKER)
        self.assertIn('base_sha:plan.args.sha', WORKER)
        self.assertIn('contract.repo!==GH_REPO', WORKER)
        self.assertIn('contract.expires_at!==claimed.expires_at', WORKER)
        self.assertIn('contract.file_path!==path', WORKER)
        self.assertIn('existing.sha!==contract.base_sha', WORKER)
        self.assertIn('await sha256Hex(content)!==contract.content_sha256', WORKER)

    def test_write_and_test_dispatch_require_workspace_authorization(self):
        route = route_block(
            'if(url.pathname==="/api/agent/execute"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        self.assertIn('["workspace_write","test_dispatch","workspace_list","workspace_read"].includes(previewTool)&&!workspaceAuthorized(request,env)', route)

    def test_test_dispatch_is_an_approved_agent_action(self):
        self.assertIn('"test_dispatch"', WORKER)
        self.assertIn('op_type:"TEST_DISPATCH"', WORKER)
        self.assertIn('contract.workflow!=="runtime-checks.yml"', WORKER)


if __name__ == "__main__":
    unittest.main()
