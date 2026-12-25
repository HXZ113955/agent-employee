"""Synchronize the private RAG contract; --check detects drift without writing."""

import argparse
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]  # PyYAML is bundled without its optional typing stubs.

from app.models import ChatRequest, DocumentRequest, ObjectGrant, ReindexRequest, RetrieveRequest

CONTRACT_VERSION = "1.2.1"
DEFAULT_CONTRACT = Path(__file__).resolve().parents[2] / "contracts/openapi/python-rag.yaml"
MODEL_METADATA = ("llm_model", "prompt_version", "usage", "generation_elapsed_ms")


def schema_ref(name: str) -> dict[str, str]:
    return {"$ref": f"#/components/schemas/{name}"}


def object_schema(properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": required if required is not None else list(properties),
        "properties": properties,
    }


def json_response(description: str, name: str) -> dict:
    return {
        "description": description,
        "content": {"application/json": {"schema": schema_ref(name)}},
    }


def synchronize(source: dict[str, Any]) -> dict[str, Any]:
    """Return a fresh canonical specification, preserving unrelated source entries."""
    spec = deepcopy(source)
    spec["info"]["version"] = CONTRACT_VERSION
    spec["security"] = [{"serviceJwt": []}]
    schemas = spec["components"]["schemas"]
    for model in (DocumentRequest, RetrieveRequest, ChatRequest, ReindexRequest):
        schema = model.model_json_schema()
        schema.pop("title", None)
        schemas[model.__name__] = schema
    schemas["ReindexRequest"]["allOf"] = [
        {
            "if": {"properties": {"operation": {"enum": ["UPSERT", "REINDEX"]}}},
            "then": {
                "required": ["document_id", "document_version", "object_access_token"],
                "properties": {
                    "document_id": {"type": "integer", "minimum": 1},
                    "document_version": {"type": "integer", "minimum": 1},
                    "object_access_token": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 16384,
                    },
                },
            },
        }
    ]
    schemas["DocumentRequest"]["properties"]["object_access_token"]["description"] = (
        "Java signed token_type=object_access, aud=object-storage, lifetime <=600 seconds. "
        "Contains exact object key, presigned GET URL, SHA256, filename and visibility; "
        "see ObjectAccessClaims."
    )
    grant = ObjectGrant.model_json_schema()
    grant.pop("title", None)
    # JWT claims may include extra identity/padding fields; ObjectGrant selects its own fields.
    grant["additionalProperties"] = True
    identity = {
        "iss": {"const": "java-api"},
        "aud": {"const": "object-storage"},
        "token_type": {"const": "object_access"},
        "sub": {"type": "string"},
        "iat": {"type": "integer"},
        "nbf": {"type": "integer"},
        "exp": {"type": "integer"},
        "jti": {"type": "string", "minLength": 1},
    }
    grant["properties"].update(identity)
    grant["required"].extend(identity)
    grant["allOf"] = [
        {
            "if": {"properties": {"visibility": {"const": visibility}}},
            "then": {
                "required": [owner],
                "properties": {owner: {"type": "integer", "minimum": 1}},
            },
        }
        for visibility, owner in (("USER", "user_id"), ("DEPARTMENT", "department_id"))
    ]
    grant["description"] = (
        "Signed with K-j2p and a current/previous j2p kid. sub=object_key=tenant/kb/doc/version. "
        "URLs match the configured MinIO origin and bucket/object path; no redirects. "
        "USER/DEPARTMENT require a non-null owner. The signed owner need not equal the caller; "
        "retrieval enforces the caller ACL. filename is 1-255 Unicode characters "
        "without path separators or C0/C1 controls."
    )
    schemas["ObjectAccessClaims"] = grant

    request_id = {"type": "string", "format": "uuid"}
    positive_id = {"type": "integer", "format": "int64", "minimum": 1}
    schemas["AckResponse"] = object_schema(
        {"request_id": request_id, "task_id": positive_id, "accepted": {"const": True}}
    )
    citation_properties = {
        "tenant_id": positive_id,
        "knowledge_base_id": positive_id,
        "document_id": positive_id,
        "document_version": {"type": "integer", "minimum": 1},
        "chunk_id": {"type": "string", "minLength": 1},
        "page": {"type": "integer", "minimum": 1},
        "source": {"type": "string", "minLength": 1, "maxLength": 255},
        "score": {"type": "number"},
        "embedding_model_version": {"type": "string", "minLength": 1},
        "quote": {"type": "string", "minLength": 1, "maxLength": 4096},
    }
    schemas["Citation"] = object_schema(citation_properties, list(citation_properties)[:-1])
    schemas["RetrieveResponse"] = object_schema(
        {
            "request_id": request_id,
            "candidates": {"type": "array", "items": schema_ref("Citation"), "maxItems": 50},
            "elapsed_ms": {"type": "number", "minimum": 0},
            "provider": {"const": "mock"},
        }
    )
    usage = object_schema(
        {
            **{
                name: {"type": "integer", "minimum": 0}
                for name in (
                    "prompt_tokens",
                    "completion_tokens",
                    "total_tokens",
                    "prompt_cache_hit_tokens",
                    "prompt_cache_miss_tokens",
                )
            },
            "prompt_tokens_details": object_schema(
                {"cached_tokens": {"type": "integer", "minimum": 0}}, []
            ),
        },
        ["prompt_tokens", "completion_tokens", "total_tokens"],
    )
    schemas["ChatResponse"] = object_schema(
        {
            "request_id": request_id,
            "answer": {"type": "string", "minLength": 1},
            "citations": {"type": "array", "items": schema_ref("Citation"), "maxItems": 50},
            "provider": {"type": "string", "enum": ["mock", "deepseek"]},
            "retrieval_provider": {"const": "mock"},
            "refusal_reason": {"const": "NO_RELIABLE_EVIDENCE"},
            "llm_model": {"type": "string", "minLength": 1},
            "prompt_version": {"type": "string", "minLength": 1},
            "usage": usage,
            "generation_elapsed_ms": {"type": "number", "minimum": 0},
        },
        ["request_id", "answer", "citations", "provider", "retrieval_provider"],
    )
    schemas["ChatResponse"]["allOf"] = [
        {
            "if": {"anyOf": [{"required": [name]} for name in MODEL_METADATA]},
            "then": {
                "required": list(MODEL_METADATA),
                "properties": {"provider": {"const": "deepseek"}},
            },
        },
        {
            "if": {"properties": {"provider": {"const": "deepseek"}}},
            "then": {
                "properties": {
                    "answer": {"maxLength": 8192},
                    "citations": {
                        "maxItems": 20,
                        "items": {"allOf": [schema_ref("Citation"), {"required": ["quote"]}]},
                    },
                }
            },
        },
        {
            "if": {
                "properties": {
                    "provider": {"const": "deepseek"},
                    "citations": {"minItems": 1},
                }
            },
            "then": {"required": list(MODEL_METADATA)},
        },
        {
            "if": {"required": ["refusal_reason"]},
            "then": {
                "properties": {
                    "citations": {"maxItems": 0},
                    "answer": {"const": "无法从知识库确认"},
                }
            },
        },
        {
            "if": {"properties": {"citations": {"maxItems": 0}}},
            "then": {"required": ["refusal_reason"]},
        },
    ]
    schemas["HealthResponse"] = object_schema(
        {
            "status": {"const": "UP"},
            "provider": {"const": "mock"},
            "retrieval_provider": {"const": "mock"},
            "llm_provider": {"type": "string", "enum": ["mock", "deepseek"]},
        }
    )
    schemas["ErrorResponse"] = object_schema(
        {
            "request_id": {"type": "string"},
            "code": {"type": "string"},
            "message": {"type": "string"},
            "data": {"type": "null"},
        }
    )
    schemas["ChatAnswerEvent"] = object_schema(
        {"event": {"const": "answer"}, "data": schema_ref("ChatResponse")}
    )
    schemas["ChatDoneEvent"] = object_schema(
        {"event": {"const": "done"}, "data": object_schema({"complete": {"const": True}})}
    )

    components = spec["components"]
    components.setdefault("headers", {})["RequestId"] = {
        "description": (
            "Effective UUID for this HTTP attempt. Invalid/missing input is replaced. "
            "An idempotent ACK body can retain the first request ID."
        ),
        "schema": request_id,
    }
    parameters = components["parameters"]
    parameters["RequestId"] = {
        "name": "X-Request-Id",
        "in": "header",
        "required": True,
        "schema": request_id,
    }
    parameters["IdempotencyKey"] = {
        "name": "Idempotency-Key",
        "in": "header",
        "required": True,
        "schema": {"type": "string", "minLength": 16, "maxLength": 128},
    }
    for name, header in (("DiagnosticTenantId", "X-Tenant-Id"), ("DiagnosticUserId", "X-User-Id")):
        parameters[name] = {
            "name": header,
            "in": "header",
            "required": False,
            "description": "Diagnostic only; if supplied, must equal the verified JWT ID in decimal.",
            "schema": positive_id,
        }
    components["securitySchemes"]["serviceJwt"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": (
            "Java-issued K-j2p HS256 service token, iss=java-api, aud=python-rag, "
            "lifetime <=60 seconds, kid=current/previous, token_type=service, "
            "sub=request_id=X-Request-Id (UUID), jti required. "
            "Redis prevents replay/revoked jti. Workers cannot self-issue identity. "
            "tenant_id/user_id and nonempty authorized kb_ids come from signed claims only."
        ),
    }
    diagnostic_parameters = [
        {"$ref": "#/components/parameters/DiagnosticTenantId"},
        {"$ref": "#/components/parameters/DiagnosticUserId"},
    ]
    routes = {
        "/rag/documents": ("rag:documents", "202", "AckResponse"),
        "/rag/reindex": ("rag:reindex", "202", "AckResponse"),
        "/rag/retrieve": ("rag:retrieve", "200", "RetrieveResponse"),
        "/rag/chat": ("rag:chat", "200", "ChatResponse"),
    }
    for route, (scope, status, response_name) in routes.items():
        operation = spec["paths"][route]["post"]
        operation["parameters"] = [{"$ref": "#/components/parameters/RequestId"}]
        if route in {"/rag/documents", "/rag/reindex"}:
            operation["parameters"].append({"$ref": "#/components/parameters/IdempotencyKey"})
        operation["parameters"].extend(deepcopy(diagnostic_parameters))
        operation["responses"] = {status: json_response("Successful response", response_name)}
        for code in (400, 401, 403, 409, 413, 422, 503, 504):
            operation["responses"][str(code)] = json_response("Sanitized failure", "ErrorResponse")
        operation["x-required-scope"] = scope
        operation["security"] = [{"serviceJwt": []}]
    spec["paths"]["/rag/documents"]["post"]["description"] = (
        "Process one document version. Authority comes only from verified JWT claims. "
        "Accepted into the execution inbox; Java remains task authority. "
        "Idempotency defaults to 24h (configurable TASK_TTL_SECONDS), fixed from first acceptance "
        "and scoped by tenant/user. Changed logical content returns 409. "
        "Renewed URL/token for identical content is allowed; retries return the original ACK."
    )
    spec["paths"]["/rag/reindex"]["post"]["description"] = (
        "UPSERT/REINDEX require a document ID/version and a 1-16384-character signed object token. "
        "Only the configured embedding version is accepted. Stage inactive chunks, verify, "
        "deactivate old, activate new; in-flight cross-storage publication fencing is not solved. "
        "DELETE removes tenant+KB+optional document/version vectors and verifies zero. "
        "This is not the full business deletion workflow. Model/dimension migration is not implemented."
    )
    spec["paths"]["/rag/retrieve"]["post"]["description"] = (
        "Authorized Mock candidates, total elapsed_ms and provider. Citation metadata only: "
        "no fragment text, quote, filtering summary or stage candidate counts."
    )
    chat = spec["paths"]["/rag/chat"]["post"]
    chat["description"] = (
        "Default Mock shows citations without factual generation. Explicit DeepSeek is limited "
        "to allowlisted synthetic dev/test tenants; retrieval remains lexical Mock. "
        "No candidates means refusal without an external call or model metadata. "
        "A completed model call returns the complete model metadata bundle and validated quotes. "
        "Provider failures return sanitized JSON errors before SSE, without Mock fallback. "
        "stream=true sends the fully validated answer then done; no incremental tokens or replay."
    )
    chat["responses"]["200"]["content"]["text/event-stream"] = {"schema": {"type": "string"}}
    chat["x-sse-events"] = {
        "answer": schema_ref("ChatAnswerEvent"),
        "done": schema_ref("ChatDoneEvent"),
    }
    chat["x-sse-order"] = ["answer", "done"]
    chat["x-sse-replay"] = False
    spec["paths"]["/health"] = {
        "get": {
            "security": [],
            "operationId": "health",
            "responses": {
                "200": json_response(
                    "Process health, not infrastructure readiness", "HealthResponse"
                ),
                "413": json_response("Request body limit", "ErrorResponse"),
                "503": json_response("Sanitized failure", "ErrorResponse"),
            },
        }
    }
    spec["paths"]["/metrics"] = {
        "get": {
            "operationId": "metrics",
            "security": [{"serviceJwt": []}],
            "x-required-scope": "rag:metrics",
            "parameters": [{"$ref": "#/components/parameters/RequestId"}]
            + deepcopy(diagnostic_parameters),
            "responses": {
                "200": {
                    "description": "Prometheus request latency/count metrics",
                    "content": {"text/plain": {"schema": {"type": "string"}}},
                },
                **{
                    str(code): json_response("Sanitized failure", "ErrorResponse")
                    for code in (401, 403, 413, 503)
                },
            },
        }
    }
    for path in spec["paths"].values():
        for method, operation in path.items():
            if method not in {"get", "post"}:
                continue
            for response in operation["responses"].values():
                response["headers"] = {"X-Request-Id": {"$ref": "#/components/headers/RequestId"}}
    spec["x-runtime-limits"] = {
        "request_bytes": 131072,
        "file_bytes": 20971520,
        "file_pages": 200,
        "parser_timeout_seconds": 30,
        "idempotency_seconds": 86400,
        "idempotency_description": "Configurable TASK_TTL_SECONDS default; fixed from first acceptance.",
        "inbox_outbox_ttl_seconds": 86400,
        "inbox_outbox_ttl_description": "Same configurable default; renewed from each successful save.",
        "task_ttl_setting": "TASK_TTL_SECONDS",
        "task_ttl_minimum_seconds": 600,
        "callback_timeout_seconds": 10,
        "callback_retry_seconds": 5,
        "callback_method": "POST /internal/rag/task-events",
        "callback_events": "persist encrypted; retry same event_id/sequence, fresh JWT",
        "llm_default_provider": "mock",
        "deepseek_scope": "explicit synthetic dev/test tenant allowlist only",
        "deepseek_default_timeout_seconds": 45,
        "deepseek_default_max_tokens": 1024,
        "deepseek_default_response_bytes": 131072,
        "deepseek_max_input_characters": 65536,
        "deepseek_max_evidence_count": 50,
        "deepseek_max_answer_characters": 8192,
        "deepseek_max_quote_characters": 4096,
        "deepseek_max_selected_evidence": 20,
    }
    return spec


def render(spec: dict[str, Any]) -> str:
    return yaml.safe_dump(spec, allow_unicode=True, sort_keys=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on drift; do not write any file")
    parser.add_argument(
        "--path", type=Path, default=DEFAULT_CONTRACT, help="OpenAPI file to synchronize"
    )
    options = parser.parse_args(argv)
    original = options.path.read_bytes()
    spec = yaml.safe_load(original.decode("utf-8"))
    expected = render(synchronize(spec)).encode("utf-8")
    if options.check:
        if original != expected:
            print("Python RAG OpenAPI drift detected; run sync_contract without --check")
            return 1
        print("Python RAG OpenAPI is synchronized")
        return 0
    options.path.write_bytes(expected)
    print("Python RAG OpenAPI synchronized")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
