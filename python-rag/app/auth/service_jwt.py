from __future__ import annotations

from collections.abc import Collection
from threading import Lock
from time import time
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.auth.context import ServiceContext
from app.config import Settings


class ServiceAuthError(Exception):
    def __init__(self, message: str, code: str = "AUTHENTICATION_FAILED") -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ReplayGuard:
    """Single-process guard for the MVP; Redis is required for multi-instance deployment."""

    def __init__(self) -> None:
        self._seen: dict[str, float] = {}
        self._lock = Lock()

    def consume(self, jti: str, expires_at: int) -> None:
        now = time()
        with self._lock:
            self._seen = {key: expiry for key, expiry in self._seen.items() if expiry > now}
            if jti in self._seen:
                raise ServiceAuthError("service token replay detected")
            self._seen[jti] = float(expires_at)


def _positive_int_claim(claims: dict[str, Any], name: str) -> int:
    value = claims.get(name)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ServiceAuthError(f"invalid {name} claim")
    return value


def _positive_int_list_claim(claims: dict[str, Any], name: str) -> tuple[int, ...]:
    value = claims.get(name)
    if not isinstance(value, Collection) or isinstance(value, (str, bytes)):
        raise ServiceAuthError(f"invalid {name} claim")
    result = tuple(item for item in value if isinstance(item, int) and not isinstance(item, bool) and item > 0)
    if len(result) != len(value) or not result:
        raise ServiceAuthError(f"invalid {name} claim")
    return result


def _string_list_claim(claims: dict[str, Any], name: str) -> frozenset[str]:
    value = claims.get(name)
    if not isinstance(value, Collection) or isinstance(value, (str, bytes)):
        raise ServiceAuthError(f"invalid {name} claim")
    result = frozenset(item for item in value if isinstance(item, str) and item)
    if len(result) != len(value) or not result:
        raise ServiceAuthError(f"invalid {name} claim")
    return result


class ServiceJwtValidator:
    def __init__(self, settings: Settings, replay_guard: ReplayGuard | None = None) -> None:
        if settings.jwt_algorithm != "HS256":
            raise ValueError("only HS256 is supported by the configured Java service boundary")
        self._settings = settings
        self._replay_guard = replay_guard or ReplayGuard()

    def validate(self, token: str, request_id: str, required_scope: str) -> ServiceContext:
        try:
            header = jwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise ServiceAuthError("invalid service token header") from exc
        if header.get("alg") != self._settings.jwt_algorithm or header.get("kid") != self._settings.jwt_key_id:
            raise ServiceAuthError("unsupported service token algorithm or key")

        try:
            claims = jwt.decode(
                token,
                self._settings.jwt_secret,
                algorithms=[self._settings.jwt_algorithm],
                audience=self._settings.jwt_audience,
                issuer=self._settings.jwt_issuer,
                options={"require": ["iss", "aud", "sub", "exp", "nbf", "iat", "jti"]},
            )
        except InvalidTokenError as exc:
            raise ServiceAuthError("invalid or expired service token") from exc

        if claims.get("token_type") != "service":
            raise ServiceAuthError("not a service token")
        token_request_id = claims.get("request_id")
        jti = claims.get("jti")
        if not isinstance(token_request_id, str) or token_request_id != claims.get("sub"):
            raise ServiceAuthError("request ID claim is invalid")
        if token_request_id != request_id:
            raise ServiceAuthError("request ID does not match the token")
        if not isinstance(jti, str) or not jti:
            raise ServiceAuthError("jti claim is missing")

        scopes = _string_list_claim(claims, "scope")
        if required_scope not in scopes:
            raise ServiceAuthError("required scope is missing", code="FORBIDDEN")
        context = ServiceContext(
            tenant_id=_positive_int_claim(claims, "tenant_id"),
            user_id=_positive_int_claim(claims, "user_id"),
            request_id=token_request_id,
            jti=jti,
            scopes=scopes,
            kb_ids=_positive_int_list_claim(claims, "kb_ids"),
            department_ids=self._optional_positive_int_list_claim(claims, "department_ids"),
        )
        expires_at = claims.get("exp")
        if not isinstance(expires_at, int):
            raise ServiceAuthError("exp claim is invalid")
        self._replay_guard.consume(jti, expires_at)
        return context

    @staticmethod
    def _optional_positive_int_list_claim(claims: dict[str, Any], name: str) -> tuple[int, ...]:
        value = claims.get(name, [])
        if not isinstance(value, Collection) or isinstance(value, (str, bytes)):
            raise ServiceAuthError(f"invalid {name} claim")
        result = tuple(item for item in value if isinstance(item, int) and not isinstance(item, bool) and item > 0)
        if len(result) != len(value):
            raise ServiceAuthError(f"invalid {name} claim")
        return result
