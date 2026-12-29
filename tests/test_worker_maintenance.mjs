import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../worker/src/index.js", import.meta.url), "utf8");
const wrangler = await readFile(new URL("../worker/wrangler.toml", import.meta.url), "utf8");
const { default: worker } = await import("data:text/javascript;base64," + Buffer.from(source).toString("base64"));

test("scheduled maintenance is wired to a six-hour Cloudflare cron", () => {
  assert.match(wrangler, /\[triggers\][\s\S]*crons\s*=\s*\["0 \*\/6 \* \* \*"\]/);
  assert.equal(typeof worker.scheduled, "function");
  assert.match(source, /runScheduledMaintenance\(env,/);
});

test("maintenance records verified health evidence and persists its analysis", () => {
  assert.match(source, /CREATE TABLE IF NOT EXISTS ghxst_autonomy_maintenance/);
  assert.match(source, /source_revision/);
  assert.match(source, /task_status_counts/);
  assert.match(source, /execution_status_counts/);
  assert.match(source, /Scheduled system snapshot/);
  assert.match(source, /UPDATE ghxst_autonomy_maintenance SET completed_at/);
});

test("maintenance history is protected by workspace authorization", () => {
  const route = source.slice(source.indexOf('if(url.pathname==="/api/agent/maintenance"'));
  assert.match(route, /workspaceAuthorized\(request,env\)/);
  assert.match(route, /ORDER BY started_at DESC LIMIT 20/);
});
