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
