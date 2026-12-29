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

test("persistent autonomous goals are stored with bounded cadence and execution history", () => {
  assert.match(source, /CREATE TABLE IF NOT EXISTS ghxst_autonomous_goals/);
  assert.match(source, /CREATE TABLE IF NOT EXISTS ghxst_autonomous_goal_runs/);
  assert.match(source, /cadence_hours/);
  assert.match(source, /runAutonomousGoalCycles\(env, scheduledAt\)/);
  assert.match(source, /LIMIT 3/);
  assert.match(source, /step<3/);
});

test("persistent goal management requires workspace authorization", () => {
  const start = source.indexOf('if(url.pathname==="/api/agent/goals"&&request.method==="GET")');
  const end = source.indexOf('if(url.pathname==="/api/agent/maintenance"', start);
  const routes = source.slice(start, end);
  assert.match(routes, /workspaceAuthorized\(request,env\)/);
  assert.match(routes, /cadence_hours/);
  assert.match(routes, /\[6,12,24\]/);
});

test("scheduled autonomous goals cannot write, deploy, or perform destructive actions", () => {
  const start = source.indexOf("async function runAutonomousGoalCycles");
  const end = source.indexOf("async function runScheduledMaintenance", start);
  const cycle = source.slice(start, end);
  assert.match(cycle, /\["answer","knowledge_search","web_search","workspace_list","workspace_read"\]/);
  assert.doesNotMatch(cycle, /workspace_write|delete|deploy/i);
});
