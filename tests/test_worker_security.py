from pathlib import Path
import unittest


WORKER = (Path(__file__).resolve().parents[1] / "worker" / "src" / "index.js").read_text(encoding="utf-8")
FRONTEND = (Path(__file__).resolve().parents[1] / "public" / "index.html").read_text(encoding="utf-8")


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
        self.assertIn('executePermission=previewTool==="workspace_write"?"write":previewTool==="test_dispatch"?"test_dispatch":"read"', route)
        self.assertIn('workspaceAuthorized(request,env,executePermission)', route)

    def test_test_dispatch_is_an_approved_agent_action(self):
        self.assertIn('"test_dispatch"', WORKER)
        self.assertIn('op_type:"TEST_DISPATCH"', WORKER)
        self.assertIn('contract.workflow!=="runtime-checks.yml"', WORKER)

    def test_permission_scopes_use_independent_server_secrets(self):
        self.assertIn('env.GHXST_WRITE_KEY', WORKER)
        self.assertIn('env.GHXST_TEST_DISPATCH_KEY', WORKER)
        self.assertIn('env.GHXST_READ_KEY', WORKER)
        self.assertIn('workspaceAuthorized(request,env,requiredPermission)', WORKER)

    def test_expiry_contract_mismatch_invalidates_claimed_approval(self):
        route = route_block(
            'if(url.pathname==="/api/agent/execute"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        self.assertIn("status='invalid' WHERE id=?1 AND status='in_progress'", route)
        self.assertIn('Approval contract expiry does not match', route)


    def test_bearer_read_key_parsing_uses_whitespace_match(self):
        self.assertIn('replace(/^Bearer\\\\s+/i, "")', WORKER)
        self.assertNotIn('replace(/^Bearer\\\\\\\\s+/i, "")', WORKER)

    def test_file_editor_uses_approval_flow_not_direct_write_route(self):
        start = FRONTEND.index("async function saveRepoFile(){")
        end = FRONTEND.index("\\nfunction setMood", start)
        save = FRONTEND[start:end]
        self.assertIn('api("/api/agent/plan"', save)
        self.assertIn('pendingAgentApproval=d.approval_id', save)
        self.assertNotIn('api("/api/workspace/write"', save)

if __name__ == "__main__":
    unittest.main()
