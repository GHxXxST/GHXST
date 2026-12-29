import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
const source=await readFile(new URL("../worker/src/index.js",import.meta.url),"utf8");
const {default:worker}=await import("data:text/javascript;base64,"+Buffer.from(source).toString("base64"));
test("Cloudflare worker exposes persistent multi-step task lifecycle without replacing single-action approvals",()=>{
  for(const route of ['/api/agent/tasks','/api/agent/tasks/plan','/steps/','/api/agent/plan','/api/agent/execute'])assert.ok(source.includes(route),route+" route missing");
  assert.match(source,/UPDATE ghxst_agent_tasks SET plan_json=.*WHERE id=\\?1 AND plan_json=\\?6/);
  assert.match(source,/step\\.approved!==true/);
  assert.match(source,/step\\.evidence=evidence/);
  assert.match(source,/step\\.approved=false/);
});
test("task planner rejects malformed requests before inference or persistence",async()=>{
  const request=new Request("https://ghxst.test/api/agent/tasks/plan",{method:"POST",headers:{Origin:"https://ghxst-workspace.onrender.com","Content-Type":"application/json"},body:JSON.stringify({objective:"x"})});
  const response=await worker.fetch(request,{});assert.equal(response.status,400);
});
test("task detail route rejects malformed identifiers without querying storage",async()=>{
  const request=new Request("https://ghxst.test/api/agent/tasks/not-a-uuid",{headers:{Origin:"https://ghxst-workspace.onrender.com"}});
  const response=await worker.fetch(request,{});assert.equal(response.status,404);
});
