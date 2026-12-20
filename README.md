# GHXST

GHXST is a self-hosted FastAPI application that runs a local language model using **llama-cpp-python** with a **GGUF model file**. It does **not** use OpenAI, Anthropic, or any third-party inference API.

## How It Works

- **Inference:** GHXST uses `llama-cpp-python` to run a local GGUF model file. No external API calls are made.
- **Model path:** `/var/data/models/ghxst.gguf`
- **A GGUF model file must be placed on the persistent disk** at the path above before chat or learning features will work.
- **No model is bundled** with the repository and **no model is downloaded automatically**. You must supply the model file yourself.
- **SQLite memory** persists at `/var/data/ghxst.sqlite3`.
- **Teacher/Skeptic learning** calls the same local model twice and saves reviewed lessons as memory, not model-weight training.
- **No background autonomous jobs** are enabled yet.

## API

GHXST exposes its own REST API, hosted by GHXST itself, including an OpenAI-compatible endpoint:

- `POST /v1/chat/completions` — OpenAI-compatible chat completions endpoint

## Project Status

- **Source committed:** Yes
- **Deployment not live:** Yes — deployment is not yet live
- **No model file installed:** Yes — no GGUF model has been placed on disk yet

## Dockerfile

The Dockerfile builds **llama.cpp with CPU support** for running the local model.

## Local Development

```bash
python -m venv .venv
pip install -r requirements.txt
```

Set environment variables:

- `GHXST_MODEL_PATH` — path to your local GGUF model file
- `GHXST_ACCESS_USERNAME` — access control username
- `GHXST_ACCESS_PASSWORD` — access control password

Then run:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

## Render Deployment

The Render Blueprint uses a **paid Starter plan** with a **1GB persistent disk**. The deployment must be **reviewed and approved before any charges are incurred**.

For **private repository access**, you must connect your GitHub account in **Render → Git Deployment Credentials**.
