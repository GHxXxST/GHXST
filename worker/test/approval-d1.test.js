import { env, exports } from "cloudflare:workers";
import { beforeEach, describe, expect, it } from "vitest";

const ORIGIN = "https://ghxst-workspace.onrender.com";
const FUTURE = "2999-12-31T23:59:59.000Z";

async function resetLegacyApprovalTable() {
  await env.DB.prepare("DROP TABLE IF EXISTS ghxst_agent_approvals").run();
  await env.DB.prepare(
    "CREATE TABLE ghxst_agent_approvals (id TEXT PRIMARY KEY, action_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, expires_at TEXT NOT NULL)",
  ).run();
}

async function insertAnswerApproval(id) {
  const action = JSON.stringify({ tool: "answer", args: { text: "D1 approval test" } });
  await env.DB.prepare(
    "INSERT INTO ghxst_agent_approvals (id, action_json, status, expires_at) VALUES (?1, ?2, 'pending', ?3)",
  ).bind(id, action, FUTURE).run();
}

function executeRequest(id, approved = true) {
  return new Request("https://ghxst-workspace.onrender.com/api/agent/execute", {
    method: "POST",
    headers: { Origin: ORIGIN, "Content-Type": "application/json" },
    body: JSON.stringify({ approval_id: id, approved }),
  });
}

describe("Worker approval ledger on local D1", () => {
  beforeEach(async () => {
    await resetLegacyApprovalTable();
  });

  it("migrates a legacy approval table and records the atomic claim timestamp", async () => {
    const id = "d1-migration-" + crypto.randomUUID();
    await insertAnswerApproval(id);

    const response = await exports.default.fetch(executeRequest(id), env);
    expect(response.status).toBe(200);

    const columns = await env.DB.prepare("PRAGMA table_info(ghxst_agent_approvals)").all();
    expect(columns.results.some((column) => column.name === "claimed_at")).toBe(true);

    const row = await env.DB.prepare(
      "SELECT status, claimed_at FROM ghxst_agent_approvals WHERE id = ?1",
    ).bind(id).first();
    expect(row.status).toBe("executed");
    expect(row.claimed_at).toBeTruthy();
  });

  it("allows exactly one concurrent execution to claim a single approval", async () => {
    await env.DB.prepare("ALTER TABLE ghxst_agent_approvals ADD COLUMN claimed_at TEXT").run();
    const id = "d1-race-" + crypto.randomUUID();
    await insertAnswerApproval(id);

    const responses = await Promise.all([
      exports.default.fetch(executeRequest(id), env),
      exports.default.fetch(executeRequest(id), env),
    ]);
    const statuses = responses.map((response) => response.status).sort((a, b) => a - b);

    expect(statuses).toEqual([200, 409]);
    const row = await env.DB.prepare(
      "SELECT status, claimed_at FROM ghxst_agent_approvals WHERE id = ?1",
    ).bind(id).first();
    expect(row.status).toBe("executed");
    expect(row.claimed_at).toBeTruthy();
  });

  it("rejects execution without explicit approval", async () => {
    const id = "d1-no-approval-" + crypto.randomUUID();
    await insertAnswerApproval(id);

    const response = await exports.default.fetch(executeRequest(id, false), env);
    expect(response.status).toBe(403);

    const row = await env.DB.prepare(
      "SELECT status FROM ghxst_agent_approvals WHERE id = ?1",
    ).bind(id).first();
    expect(row.status).toBe("pending");
  });
});
