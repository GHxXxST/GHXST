# GHXST

GHXST is a self-hosted FastAPI assistant runtime. It runs a local GGUF language model through `llama-cpp-python`; it does not require OpenAI, Anthropic, or another hosted inference API.

## Current runtime

- Local GGUF inference; the model file is supplied by the operator.
- Persistent SQLite storage for chat messages, saved notes, and learning-cycle records.
- Conversation IDs keep separate chat histories and recent turns are included in the prompt.
- A small saved-note context is added to chat prompts.
- OpenAI-compatible non-streaming endpoint: `POST /v1/chat/completions`.
- Basic HTTP authentication is enabled when both access credentials are configured.
- Health endpoint: `GET /health` (intentionally public for hosting-platform health checks).

## Model setup

Set `GHXST_MODEL_PATH` to an existing GGUF file. The default is:

```text
/var/data/models/ghxst.gguf
```

No model is bundled or downloaded automatically. Chat and learning endpoints return HTTP 503 until a valid model file is installed.

Runtime settings:

| Variable | Default | Purpose |
|---|---:|---|
| `GHXST_MODEL_PATH` | `/var/data/models/ghxst.gguf` | GGUF model path |
| `GHXST_CHAT_DB` | `ghxst.db` | SQLite database path |
| `GHXST_DB_PATH` | fallback | Legacy database-path setting |
| `GHXST_N_CTX` | `4096` | llama.cpp context window |
| `GHXST_N_THREADS` | CPU count | CPU inference threads |
| `GHXST_MAX_TOKENS` | `512` | Maximum generated tokens, capped at 2048 |
| `GHXST_ACCESS_USERNAME` | empty | Basic-auth username |
| `GHXST_ACCESS_PASSWORD` | empty | Basic-auth password |

Choose context size and thread count based on the available RAM and CPU. Larger context windows consume more memory.

## API

- `GET /health` — hosting health check.
- `GET /api/status` — runtime, model, and storage counts.
- `POST /api/chat` — chat with optional `conversation_id`; returns the ID for follow-up turns.
- `GET /api/conversations/{conversation_id}` — retrieve one conversation.
- `GET /api/memory` and `POST /api/memory` — list and save reference notes.
- `POST /api/learn` — teacher/critic/revision workflow that saves a reviewed note.
- `POST /v1/chat/completions` — OpenAI-compatible non-streaming chat endpoint.

Example chat request:

```json
{
  "message": "Remember this conversation context",
  "conversation_id": null
}
```

The first response includes a generated `conversation_id`; send it with later messages to continue that conversation.

## Autonomous task planning (Benchmark 005)

- `POST /api/agent/plan` accepts an objective and asks the local model to produce a structured, ordered plan.
- `GET /api/agent/tasks` lists the latest 50 persisted plans.
- Plans are validated and stored in SQLite. Malformed model output is rejected without saving.
- Planning is not execution: this milestone does not run tools, access external targets, or modify project files.
- Every task is marked as requiring separate approval before any future tool execution. Security-testing plans must be scoped to systems the operator owns or is explicitly authorized to assess, including isolated labs and CTFs.
- Task records survive process restarts through the existing SQLite database.

Example request:

```json
{"objective":"Audit my local demo API for authentication and input-validation weaknesses"}
```

Benchmark 005 starts with durable planning and review. Autonomous execution, recovery, and tool orchestration require separate implementation and tests.

## Learning is not model training

The learning cycle generates a draft lesson, critiques it, and stores a revised note in SQLite. It does **not** fine-tune or change the GGUF model weights. Real fine-tuning requires a separate dataset, training pipeline, and suitable compute.

## Deployment

The included Render Blueprint uses a paid Starter web service and persistent disk. Review the plan and any charges in Render before creating or deploying the service. The repository does not include a GGUF model, and the service will not provide model inference until one is installed at the configured path.

## Development and tests

```bash
python -m venv .venv
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
python -m unittest discover -s tests -v
```


## Free browser + AI deployment

The browser workspace is published at https://ghxst-workspace.onrender.com. It is a static site and does not itself run a model.

The optional Cloudflare Workers AI adapter is in `worker/`:
- Model: `@cf/google/gemma-4-26b-a4b-it` (Gemma 4 26B A4B; reasoning, function calling, vision, 256K context)
- Worker routes: `/health`, `/api/status`, `/api/chat`, and `/api/learn`
- The browser stores conversation history locally and sends recent turns to the worker.
- Cloudflare Workers AI currently includes a daily free allocation; usage is limited and requests fail when the free allowance is exhausted. See the current [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/).

### One-time Cloudflare deployment setup

1. Create a Cloudflare API token with permission to edit Workers Scripts for this account. Follow [Cloudflare's Workers AI REST/API setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) for token creation and account permissions.
2. In GitHub, open **Settings → Secrets and variables → Actions** for this repository and add a repository secret named `CLOUDFLARE_API_TOKEN` containing that token.
3. Push a change under `worker/` or manually run the **Deploy GHXST AI Worker** workflow from the Actions tab.
4. In Cloudflare, open Workers & Pages → `ghxst-core` and copy its `workers.dev` URL into the GHXST workspace's Cloudflare Worker URL field.

Do not put the API token in source code, the HTML page, or a chat message. The workflow deploys the existing `ghxst-core` Worker; it does not create a paid Render service. Cloudflare free AI usage is capped and not unlimited.

The worker is not live until the Cloudflare deployment workflow succeeds and its health endpoint responds.

## Workspace tool bridge

The self-hosted FastAPI runtime includes a restricted GitHub workspace bridge so GHXST can inspect its real project instead of inventing a local shell or filesystem.

- `GET /api/tools/manifest` — lists available tools and their permissions.
- `GET /api/tools/workspace/tree` — reads the allowlisted repository tree.
- `GET /api/tools/workspace/file?path=README.md` — reads an allowlisted UTF-8 project file.
- `GET /api/tools/actions/recent` — reads recent GitHub Actions results.
- `POST /api/tools/tests/run` — dispatches the runtime test workflow on the configured branch.

Chat requests mentioning a source audit, repository inspection, project files, architecture, dependencies, or tests automatically retrieve live GitHub evidence and add it to the model context. The evidence includes source blob SHAs so GHXST can distinguish current repository content from guesses.

Repository reads work for this public repository without a token. Test dispatch requires an optional server-side `GHXST_GITHUB_TOKEN` with Actions write permission. Configure it only in the hosting provider's secret/environment settings; never put it in chat, source code, or frontend JavaScript. Without that token, GHXST can inspect the repository and report recent CI runs but cannot trigger a new run.

The bridge is deliberately read-only for repository contents. It does not expose shell execution, secrets, arbitrary filesystem paths, repository writes, merges, or production deployments. File access is restricted to `README.md`, `main.py`, `requirements.txt`, `Dockerfile`, `render.yaml`, and the `.github/workflows`, `public`, `worker/src`, and `tests` directories. File reads are limited to 500 KB; automatic chat audit context is limited to 15 KB. The bridge source itself is readable at `ghxst_tools.py`.

The Docker image must include both `main.py` and `ghxst_tools.py`. GitHub Actions runs the bridge security tests on pull requests and supports manual runtime-test dispatch.


### Live Worker inspection

The Cloudflare Worker also exposes read-only inspection endpoints under `/api/tools/` and automatically attaches live GitHub repository evidence to chat requests that ask for a source audit, project files, architecture, dependencies, or tests. This read-only chat inspection works against the public repository without the workspace key. It reads the allowlisted project tree and selected files, includes GitHub blob SHAs, and marks truncated or unavailable files.

- `GET /api/tools/manifest`
- `GET /api/tools/workspace/tree`
- `GET /api/tools/workspace/file?path=worker/src/index.js`
- `GET /api/tools/actions/recent`
- `POST /api/tools/tests/run` — requires the existing workspace access key and GitHub token; dispatches the runtime test workflow on `main`.

Repository writes remain behind the existing agent proposal and explicit approval flow. Public read-only inspection does not grant write access or expose secret values. The Worker still cannot inspect its own deployed bundle or model weights; it inspects the repository source that is available on GitHub.


## Controlled tool orchestration (Benchmark 006)

- GET /api/agent/tools publishes the explicit tool registry and intended scope.
- Registered tools: bounded answer generation, saved-knowledge search, allowlisted workspace listing/reading, and version-checked workspace writes that create a review branch and pull request.
- POST /api/agent/plan validates model-proposed tool names and argument shapes before creating a short-lived approval.
- POST /api/agent/execute revalidates the stored action at execution time, atomically consumes its approval, executes only a registered tool, and records completion or failure.
- GET /api/agent/executions returns the latest 50 execution records and requires workspace authorization.
- Execution records retain bounded result summaries; full action output is not copied wholesale into the audit log.
- No shell, arbitrary URL fetch, secrets access, unrestricted filesystem, or automatic production deployment tool is registered. Workspace writes remain reviewable pull requests, not direct changes to main.


## Persistent task lifecycle and recovery (Benchmark 007)

- Task plans now initialize each step as `planned`, unapproved, with an attempt counter and evidence/error fields.
- `GET /api/agent/tasks/{id}` retrieves one task and its full step state.
- `POST /api/agent/tasks/{id}/steps/{index}/approve` records an explicit approval or blocks the step.
- `POST .../start` refuses to start unless the step has been approved.
- `POST .../complete` requires a running step and bounded completion evidence.
- `POST .../fail` records a bounded failure reason; `POST .../retry` resets a failed or blocked step to planned and clears its approval, requiring fresh approval.
- Task state is recalculated from step states and persisted transactionally in SQLite. The database migration preserves existing task records.
- These endpoints track and recover workflow state; they do not execute tools. Actual tool execution remains in the Worker tool registry and its separate single-use approval flow.


## Cloudflare persistent task lifecycle (Benchmark 008)

The Cloudflare Worker mirrors the FastAPI task lifecycle in D1, without requiring the paid Render backend:
- `POST /api/agent/tasks/plan` creates and persists a 3–10 step plan; planning never executes tools.
- `GET /api/agent/tasks` lists the latest 50 tasks; `GET /api/agent/tasks/:id` retrieves one task.
- `POST /api/agent/tasks/:id/steps/:index/approve` explicitly approves or blocks a planned step.
- `/start`, `/complete`, `/fail`, and `/retry` transitions track progress, evidence, errors, and attempts.
- Each step must be approved before start; completion requires evidence; retry clears approval and requires fresh review.
- D1 updates use compare-and-swap on the stored plan JSON to reject concurrent stale transitions. Existing single-use tool approvals and execution logging remain unchanged.
- Task lifecycle state is separate from tool execution. Starting a task step does not run a tool; execution continues through the existing approved `/api/agent/execute` flow.

## Autonomous tool execution (Benchmark 009 — in progress)

- `POST /api/agent/run` lets GHXST choose and execute a bounded registered tool in one request, without a separate per-tool approval for routine actions.
- `POST /api/agent/loop` lets GHXST chain up to five registered tool actions, use each result as evidence for the next step, and return a final answer without per-tool approval.
- Autonomous tools: bounded answer generation, saved-knowledge search, live web search (requires the `TAVILY_API_KEY` Worker secret), and authorized allowlisted repository listing/reading.
- Each action is recorded in the execution log with its tool, status, bounded result, or failure.
- Repository access still requires the configured workspace authorization key.
- Repository writes remain review-required and are never auto-merged or deployed. GHXST may prepare a version-checked change for review, but production deployment and destructive external changes are not autonomous actions.
- The tool registry is explicit; model output cannot invent new tools, paths, credentials, or permissions. No arbitrary shell, unrestricted filesystem, secret access, or unbounded network access is exposed.
- The existing `/api/agent/plan` and `/api/agent/execute` approval workflow remains available for legacy clients. New autonomous clients should use `/api/agent/loop` for multi-step work or `/api/agent/run` for a single action.

## Continuous autonomous operations (Benchmark 010 — in progress)

- Cloudflare Cron invokes a bounded maintenance cycle every six hours.
- Each cycle checks the D1 knowledge store, task store, recent task/execution status counts, and the current public GitHub `main` revision.
- Workers AI produces a concise health assessment and prioritized, reviewable next actions from that verified snapshot.
- Each run is persisted in D1 with timestamps, status, source revision, report, and any failure.
- Authenticated operators can inspect the latest 20 runs at `GET /api/agent/maintenance` using the configured workspace authorization key.
- A daily GitHub Actions schedule reruns syntax, browser, Worker concurrency, task lifecycle, maintenance wiring, and Python regression tests.
- The maintenance analyst reports recommendations; it does not silently rewrite source, merge pull requests, deploy production, access secrets, or make external changes. Repository modifications remain version-controlled and reviewable.
- Scheduled execution requires the Cloudflare Worker to be deployed with the updated `worker/wrangler.toml` Cron Trigger and D1/Workers AI bindings.

This is continuous scheduled self-monitoring and improvement planning, not unbounded background execution or automatic model-weight training.


### Enable production deployment

The repository includes a Cloudflare Worker deployment workflow. To enable it, add a GitHub Actions repository secret named `CLOUDFLARE_API_TOKEN` with permission to edit/deploy Workers for the configured Cloudflare account. The workflow deploys `worker/wrangler.toml`, including its six-hour Cron Trigger. If the secret is absent, deployment is explicitly skipped rather than pretending it succeeded.

For autonomous public-web research, configure `TAVILY_API_KEY` as a Cloudflare Worker secret separately. Repository workspace tools additionally require `GHXST_GITHUB_TOKEN` and `GHXST_WORKSPACE_KEY` Worker secrets with only the repository permissions required by the workspace integration. Never commit these values to source control.


## Persistent autonomous objectives (Benchmark 011)

- Operators can create durable research/maintenance objectives through the Test Center's Continuous Autonomy panel or the authenticated `POST /api/agent/goals` endpoint.
- Objectives run on the six-hour Cloudflare Cron Trigger, respecting configured 6-, 12-, or 24-hour cadence.
- Each scheduled cycle processes at most three due objectives and performs at most three bounded tool actions per objective.
- Allowed scheduled actions: saved-knowledge search, configured public-web search, authorized repository listing/reading, and final reporting.
- Every run is persisted with its trace, result, status, and timestamps. Operators can inspect objectives through authenticated `GET /api/agent/goals`.
- The scheduler does not execute arbitrary shell commands, modify source, merge changes, deploy, access secrets, or perform destructive actions. Code fixes remain proposals for review and testing.
- Public web research requires the `TAVILY_API_KEY` Worker secret; repository inspection requires the configured workspace key and GitHub token.
