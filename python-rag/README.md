# Python RAG Service

This service is the private Python boundary described by `contracts/openapi/python-rag.yaml`.
It must be called by Java/Worker with a short-lived service JWT and must not be exposed to
public clients.

## Local setup

```powershell
uv sync --dev
$env:JWT_SECRET = "replace-with-a-random-secret-at-least-32-bytes"
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The current slice implements the authentication and tenant-scope boundary, protected document
acknowledgement, retrieve/chat protocol responses, and explicit no-evidence refusal. The document
acknowledgement is not a replacement for Java task state, and retrieve currently has no Qdrant
backend. MinIO, Qdrant, parser isolation, callbacks, and model providers are subsequent slices.

`ReplayGuard` is process-local for development. Redis-backed replay protection is required before
multi-instance deployment.
