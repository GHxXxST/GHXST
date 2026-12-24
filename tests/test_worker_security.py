from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest


WORKER = (Path(__file__).resolve().parents[1] / "worker" / "src" / "index.js").read_text(encoding="utf-8")
FRONTEND = (Path(__file__).resolve().parents[1] / "public" / "index.html").read_text(encoding="utf-8")
WORKFLOW = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "runtime-checks.yml").read_text(encoding="utf-8")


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
        self.assertIn("SET status='in_progress', claimed_at=?3 WHERE id=?1 AND status='pending' AND expires_at>?2 RETURNING action_json", route)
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
        self.assertIn(r'replace(/^Bearer\s+/i, "")', WORKER)
        self.assertNotIn(r'replace(/^Bearer\\s+/i, "")', WORKER)

    def test_file_editor_uses_approval_flow_not_direct_write_route(self):
        start = FRONTEND.index("async function saveRepoFile(){")
        end = FRONTEND.index("function setMood", start)
        save = FRONTEND[start:end]
        self.assertIn('api("/api/agent/plan"', save)
        self.assertIn('pendingAgentApproval=d.approval_id', save)
        self.assertNotIn('api("/api/workspace/write"', save)


    def test_file_editor_rejects_modified_or_mismatched_plan(self):
        start = FRONTEND.index("async function saveRepoFile(){")
        end = FRONTEND.index("function setMood", start)
        save = FRONTEND[start:end]
        self.assertIn("d.args?.path!==currentFile", save)
        self.assertIn("d.args?.sha!==currentFileSha", save)
        self.assertIn("d.args?.content!==content", save)
        self.assertLess(save.index("d.args?.content!==content"), save.index("pendingAgentApproval=d.approval_id"))

    def test_indeterminate_write_reconciliation_is_read_only_and_content_bound(self):
        route = route_block(
            'if(url.pathname==="/api/agent/reconcile"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        self.assertIn('row.status!=="indeterminate"', route)
        self.assertIn('workspaceAuthorized(request,env,"write")', route)
        self.assertIn('contract.content_sha256', route)
        self.assertIn('actualHash!==contract.content_sha256', route)
        self.assertIn('/pulls?state=all&head=', route)
        self.assertIn("status='reconciled' WHERE id=?1 AND status IN ('indeterminate','in_progress')", route)
        self.assertNotIn('method:"POST"', route)
        self.assertNotIn('method:"PUT"', route)

    def test_reconciliation_can_recover_a_stale_in_progress_claim(self):
        route = route_block(
            'if(url.pathname==="/api/agent/reconcile"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        self.assertIn('row.claimed_at&&Date.parse(row.claimed_at)<Date.now()-120000', route)
        self.assertIn('status IN (\'indeterminate\',\'in_progress\')', route)
        self.assertIn('SET status=\'in_progress\', claimed_at=?3', WORKER)
        self.assertIn('ALTER TABLE ghxst_agent_approvals ADD COLUMN claimed_at TEXT', WORKER)

    def test_test_dispatch_reconciliation_never_guesses_a_matching_run(self):
        route = route_block(
            'if(url.pathname==="/api/agent/reconcile"&&request.method==="POST"){',
            'if(url.pathname==="/api/evolve/status"&&request.method==="GET"){',
        )
        dispatch = route[route.index('if(plan.tool==="test_dispatch")'):]
        self.assertIn('workspaceAuthorized(request,env,"test_dispatch")', dispatch)
        self.assertIn('display_title==="GHXST runtime checks · "+id', dispatch)
        self.assertIn('run_id:run.id', dispatch)
        self.assertIn('ghxst_approval_id:id', WORKER)
        self.assertIn("SET status='reconciled' WHERE id=?1 AND status IN ('indeterminate','in_progress')", dispatch)

    def test_frontend_exposes_reconciliation_after_execution_failure(self):
        self.assertIn('id="agentReconcile"', FRONTEND)
        self.assertIn("api('/api/agent/reconcile'", FRONTEND)
        self.assertIn("$('agentReconcile').classList.remove('hidden')", FRONTEND)
        self.assertIn("if(d.reconciled)", FRONTEND)
        self.assertIn("pendingAgentApproval", FRONTEND)

    def test_runtime_workflow_exposes_approval_id_in_run_title(self):
        self.assertIn("ghxst_approval_id:", WORKFLOW)
        self.assertIn("run-name: GHXST runtime checks", WORKFLOW)
        self.assertIn("inputs.ghxst_approval_id", WORKFLOW)
        self.assertIn("inputs:{ghxst_approval_id:id}", WORKER)

    def test_atomic_claim_allows_only_one_concurrent_winner(self):
        with tempfile.NamedTemporaryFile(suffix=".sqlite3") as db_file:
            setup = sqlite3.connect(db_file.name)
            setup.execute("CREATE TABLE approvals (id TEXT PRIMARY KEY, action_json TEXT NOT NULL, status TEXT NOT NULL, expires_at TEXT NOT NULL)")
            setup.execute("INSERT INTO approvals VALUES ('approval-1', '{}', 'pending', '9999-12-31T23:59:59.000Z')")
            setup.commit()
            setup.close()

            barrier = threading.Barrier(2)
            outcomes = []
            outcome_lock = threading.Lock()

            def claim():
                conn = sqlite3.connect(db_file.name, timeout=5)
                try:
                    barrier.wait()
                    row = conn.execute(
                        "UPDATE approvals SET status='in_progress' "
                        "WHERE id=? AND status='pending' AND expires_at>? "
                        "RETURNING action_json,expires_at",
                        ("approval-1", "2026-01-01T00:00:00.000Z"),
                    ).fetchone()
                    conn.commit()
                    with outcome_lock:
                        outcomes.append(row)
                finally:
                    conn.close()

            workers = [threading.Thread(target=claim) for _ in range(2)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=10)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            self.assertEqual(sum(row is not None for row in outcomes), 1)

            verify = sqlite3.connect(db_file.name)
            status = verify.execute("SELECT status FROM approvals WHERE id='approval-1'").fetchone()[0]
            verify.close()
            self.assertEqual(status, "in_progress")

if __name__ == "__main__":
    unittest.main()
