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
- `POST /api/tools/tests/run` — disabled; test dispatch must use the approved agent workflow.

Chat requests mentioning a source audit, repository inspection, project files, architecture, dependencies, or tests automatically retrieve live GitHub evidence and add it to the model context. The evidence includes source blob SHAs so GHXST can distinguish current repository content from guesses.

Repository reads are restricted to the configured allowlist and require the read permission key on the authenticated workspace endpoints. Test dispatch is not available through a direct endpoint. When enabled, it must be proposed through `POST /api/agent/plan` and separately approved through `POST /api/agent/execute`; the Worker also requires the dedicated test-dispatch key and a server-side GitHub token with narrowly scoped Actions permission.

The bridge is deliberately read-only for repository contents. It does not expose shell execution, secrets, arbitrary filesystem paths, repository writes, merges, or production deployments. File access is restricted to `README.md`, `main.py`, `requirements.txt`, `Dockerfile`, `render.yaml`, and the `.github/workflows`, `public`, `worker/src`, and `tests` directories. File reads are limited to 500 KB; automatic chat audit context is limited to 15 KB. The bridge source itself is readable at `ghxst_tools.py`.

The Docker image must include both `main.py` and `ghxst_tools.py`. GitHub Actions runs the bridge security tests on pull requests and supports manual runtime-test dispatch.


### Live Worker inspection

The Cloudflare Worker also exposes read-only inspection endpoints under `/api/tools/` and automatically attaches live GitHub repository evidence to chat requests that ask for a source audit, project files, architecture, dependencies, or tests. This read-only chat inspection works against the public repository without the workspace key. It reads the allowlisted project tree and selected files, includes GitHub blob SHAs, and marks truncated or unavailable files.

- `GET /api/tools/manifest`
- `GET /api/tools/workspace/tree`
- `GET /api/tools/workspace/file?path=worker/src/index.js`
- `GET /api/tools/actions/recent`
- `POST /api/tools/tests/run` — intentionally disabled; use the approved agent proposal and execution endpoints for test dispatch.

Repository writes and test dispatch remain behind the agent proposal and explicit approval flow, with separate read, write, and test-dispatch permission keys. Public read-only inspection does not grant write access or expose secret values. The Worker still cannot inspect its own deployed bundle or model weights; it inspects the repository source that is available on GitHub.

## Approval security (current hardening branch)

The Cloudflare Worker uses D1 as the authoritative approval ledger for agent actions. Approval execution is claimed with a conditional SQL update from `pending` to `in_progress`; only the request that changes one row may continue. Write approvals bind the repository, target branch, file path, original blob SHA, proposed-content SHA-256, operation type, approval ID, and expiry. A changed file invalidates the approval. Ambiguous external-operation failures are locked as `indeterminate` to prevent unsafe replay. `POST /api/agent/reconcile` verifies write approvals against the deterministic isolated branch, exact approved file-content SHA-256, and matching pull request; it marks a write `reconciled` only when all are confirmed. Execution claims record `claimed_at`, allowing reconciliation of a Worker crash that left an approval `in_progress` for at least two minutes. If a branch exists without a matching PR, it reports a partial result and leaves the approval locked. Test dispatches now pass the approval ID as a `workflow_dispatch` input, and the workflow run name carries that ID; reconciliation marks the dispatch reconciled only when exactly one matching Actions run is found. This confirms run correlation, not successful test completion. Reconciliation never retries writes, creates PRs, dispatches workflows, merges, or deploys.

Direct `POST /api/workspace/write` and `POST /api/tools/tests/run` are disabled. Repository writes and test dispatch must be proposed through `POST /api/agent/plan` and separately approved through `POST /api/agent/execute`. Chat text alone cannot dispatch tests.

### Worker permission secrets

Configure these as Cloudflare Worker secrets (not GitHub repository files or browser source):

- `GHXST_READ_KEY` — repository listing and file-reading permissions.
- `GHXST_WRITE_KEY` — approval-proposal and execution permission for repository writes.
- `GHXST_TEST_DISPATCH_KEY` — approval-proposal and execution permission for GitHub Actions test dispatch.
- `GHXST_GITHUB_TOKEN` — GitHub API credential with only the repository contents, pull-request read, and Actions permissions required by the enabled operations.
- `GHXST_WORKSPACE_KEY` — legacy read-only key accepted for compatibility; it does not grant write or test-dispatch permission.

The browser's **Connect repository** action accepts the read, write, and test-dispatch keys separately. Leave elevated keys unset to keep those operations unavailable. Keys are held in the current browser session and are not persisted in local storage. The file editor additionally verifies that the planner's proposed path, base SHA, and complete content exactly match the visible editor before exposing the approval button.

The FastAPI `/api/tools/tests/run` endpoint is disabled. The FastAPI GitHub bridge is read-only. Worker approval state is stored in D1; SQLite is not consulted for Worker approval authorization.

These controls are source-level behavior until this branch is merged and deployed. GitHub Actions checks on a pull request do not prove Cloudflare production is running the branch.
