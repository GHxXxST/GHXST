import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../worker/src/index.js", import.meta.url), "utf8");
const { default: worker } = await import("data:text/javascript;base64," + Buffer.from(source).toString("base64"));

function mockDatabase({ expiresAt = new Date(Date.now() + 60_000).toISOString() } = {}) {
  const state = {
    status: "pending",
    action_json: JSON.stringify({ tool: "answer", args: { text: "approval accepted once" } }),
    expires_at: expiresAt,
  };
  return {
    state,
    prepare(sql) {
      const statement = {
        async run() { return { meta: { changes: 0 } }; },
        bind(...values) {
          return {
            async run() {
              if (sql.includes("SET status='executed'")) {
                const changed = state.status === "executing";
                if (changed) state.status = "executed";
                return { meta: { changes: changed ? 1 : 0 } };
              }
              if (sql.includes("SET status='failed'")) {
                const changed = state.status === "executing";
                if (changed) state.status = "failed";
                return { meta: { changes: changed ? 1 : 0 } };
              }
              return { meta: { changes: 0 } };
            },
            async first() {
              if (sql.includes("SET status='executing'") && sql.includes("RETURNING action_json")) {
                const [id, now] = values;
                if (id !== "approval-test" || state.status !== "pending" || state.expires_at <= now) return null;
                // Model the D1 conditional UPDATE as one indivisible state transition.
                state.status = "executing";
                return { action_json: state.action_json };
              }
              return null;
            },
          };
        },
      };
      return statement;
    },
  };
}

function executeRequest() {
  return new Request("https://ghxst.test/api/agent/execute", {
    method: "POST",
    headers: {
      Origin: "https://ghxst-workspace.onrender.com",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ approval_id: "approval-test", approved: true }),
  });
}

test("one approval cannot be consumed by two concurrent execute requests", async () => {
  const DB = mockDatabase();
  const env = { DB };
  const responses = await Promise.all([
    worker.fetch(executeRequest(), env),
    worker.fetch(executeRequest(), env),
  ]);
  const statuses = responses.map((response) => response.status).sort((a, b) => a - b);
  const bodies = await Promise.all(responses.map((response) => response.clone().text()));
  assert.deepEqual(statuses, [200, 409], "Unexpected responses: " + bodies.join(" | "));
  assert.equal(DB.state.status, "executed");
  const success = responses.find((response) => response.status === 200);
  assert.equal((await success.json()).result.text, "approval accepted once");
});

test("expired approvals cannot be claimed", async () => {
  const DB = mockDatabase({ expiresAt: new Date(Date.now() - 60_000).toISOString() });
  const response = await worker.fetch(executeRequest(), { DB });
  assert.equal(response.status, 409, await response.clone().text());
  assert.equal(DB.state.status, "pending");
});

test("authorized direct workspace-write capability remains available", () => {
  assert.ok(source.includes('if(url.pathname==="/api/workspace/write"&&request.method==="POST")'));
  const route = source.slice(source.indexOf('if(url.pathname==="/api/workspace/write"&&request.method==="POST")'));
  assert.ok(route.indexOf('if(!workspaceAuthorized(request,env))') < route.indexOf('githubRequest(env,path,{method:"PUT"'));
});
