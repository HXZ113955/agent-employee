from time import time
from uuid import uuid4

import jwt
from pydantic import ValidationError

from app.config import Settings
from app.models import DocumentRequest, ObjectGrant, ServiceContext, request_uuid


class BoundaryError(Exception):
    def __init__(self, code: str, message: str, status: int = 401) -> None:
        self.code, self.message, self.status = code, message, status


class Tokens:
    def __init__(self, settings: Settings, state) -> None:
        self.settings, self.state = settings, state
        self.keys = {settings.jwt_service_key_id: settings.jwt_service_secret}
        if settings.jwt_service_previous_secret:
            self.keys[settings.jwt_service_previous_key_id] = settings.jwt_service_previous_secret

    def decode(self, token: str, audience: str, token_type: str, ttl: int) -> dict:
        try:
            header = jwt.get_unverified_header(token)
            key = self.keys.get(str(header.get("kid", "")))
            if not key or header.get("alg") != "HS256":
                raise ValueError("invalid key")
            claims = jwt.decode(
                token,
                key,
                algorithms=["HS256"],
                issuer="java-api",
                audience=audience,
                options={"require": ["iss", "aud", "sub", "iat", "nbf", "exp", "jti"]},
            )
            if claims.get("token_type") != token_type:
                raise ValueError("wrong token type")
            if any(type(claims[name]) is not int for name in ("exp", "iat", "nbf")):
                raise ValueError("invalid timestamps")
            if not 0 < claims["exp"] - claims["iat"] <= ttl or claims["nbf"] > claims["exp"]:
                raise ValueError("invalid lifetime")
            if not isinstance(claims["jti"], str) or not claims["jti"]:
                raise ValueError("invalid jti")
            return claims
        except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
            raise BoundaryError("AUTHENTICATION_FAILED", "invalid or expired signed token") from exc

    def service(self, token: str, request_id: str, scope: str, headers: dict) -> ServiceContext:
        claims = self.decode(token, "python-rag", "service", 60)
        try:
            request_uuid(request_id)
            if claims.get("sub") != request_id or claims.get("request_id") != request_id:
                raise ValueError("request mismatch")
            context = ServiceContext(
                **{k: claims[k] for k in ("tenant_id", "user_id", "request_id", "kb_ids", "scope")},
                department_ids=claims.get("department_ids", []),
            )
            if not context.kb_ids or any(type(i) is not int or i <= 0 for i in context.kb_ids):
                raise ValueError("invalid kb ids")
            if any(type(i) is not int or i <= 0 for i in context.department_ids):
                raise ValueError("invalid departments")
            for header, expected in (
                ("x-tenant-id", context.tenant_id),
                ("x-user-id", context.user_id),
            ):
                if header in headers and headers[header] != str(expected):
                    raise ValueError("diagnostic header mismatch")
        except (ValueError, KeyError, ValidationError) as exc:
            raise BoundaryError("AUTHENTICATION_FAILED", "invalid service context") from exc
        if scope not in context.scope:
            raise BoundaryError("FORBIDDEN", "required scope missing", 403)
        self.state.consume(claims["jti"], claims["exp"])
        return context

    def object_grant(
        self, token: str, context: ServiceContext, request: DocumentRequest
    ) -> ObjectGrant:
        claims = self.decode(token, "object-storage", "object_access", 600)
        try:
            grant = ObjectGrant(
                **{key: claims[key] for key in ObjectGrant.model_fields if key in claims}
            )
            if (grant.tenant_id, grant.kb_id, grant.doc_id, grant.document_version) != (
                context.tenant_id,
                request.knowledge_base_id,
                request.document_id,
                request.document_version,
            ):
                raise ValueError("object context mismatch")
            prefix = f"{grant.tenant_id}/{grant.kb_id}/{grant.doc_id}/{grant.document_version}"
            if grant.object_key != prefix or claims["sub"] != grant.object_key:
                raise ValueError("invalid object key")
            if grant.visibility == "DEPARTMENT" and grant.department_id is None:
                raise ValueError("department required")
            if grant.visibility == "USER" and grant.user_id is None:
                raise ValueError("user required")
            return grant
        except (ValueError, ValidationError) as exc:
            raise BoundaryError("FORBIDDEN", "object authorization mismatch", 403) from exc

    def callback(self, context: ServiceContext) -> str:
        if len(self.settings.jwt_callback_secret.encode()) < 32:
            raise BoundaryError("TASK_FAILED", "callback identity is not configured", 503)
        now = int(time())
        return jwt.encode(
            {
                "iss": "python-rag",
                "aud": "java-api",
                "sub": context.request_id,
                "token_type": "service",
                "request_id": context.request_id,
                "tenant_id": context.tenant_id,
                "user_id": context.user_id,
                "scope": ["task:callback"],
                "jti": str(uuid4()),
                "iat": now,
                "nbf": now,
                "exp": now + 60,
            },
            self.settings.jwt_callback_secret,
            algorithm="HS256",
            headers={"kid": self.settings.jwt_callback_key_id},
        )
