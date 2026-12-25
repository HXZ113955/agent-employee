import hashlib
import json
from threading import RLock
from time import time
from typing import Any
from uuid import uuid4

from cryptography.fernet import Fernet
from redis import Redis
from redis.exceptions import RedisError

from app.security import BoundaryError


class State:
    """Execution inbox, not Java task authority. Payloads are encrypted at rest."""

    def __init__(self, url: str = "", encryption_key: str = "", client=None) -> None:
        self.redis: Any = client or (
            Redis.from_url(url, decode_responses=True, socket_timeout=3, socket_connect_timeout=3)
            if url
            else None
        )
        self.cipher = Fernet(encryption_key.encode() if encryption_key else Fernet.generate_key())
        self.memory: dict[str, tuple[float, str]] = {}
        self.lock = RLock()

    def get(self, key: str) -> str | None:
        if self.redis is not None:
            try:
                return self.redis.get(key)
            except RedisError as exc:
                raise BoundaryError("TASK_FAILED", "execution store unavailable", 503) from exc
        value = self.memory.get(key)
        return value[1] if value and value[0] > time() else None

    def put(self, key: str, value: str, ttl: int, nx: bool = False) -> bool:
        if self.redis is not None:
            try:
                return bool(self.redis.set(key, value, ex=ttl, nx=nx))
            except RedisError as exc:
                raise BoundaryError("TASK_FAILED", "execution store unavailable", 503) from exc
        with self.lock:
            self.memory = {k: v for k, v in self.memory.items() if v[0] > time()}
            if nx and self.get(key) is not None:
                return False
            self.memory[key] = (time() + ttl, value)
            return True

    def consume(self, jti: str, expiry: int) -> None:
        identifier = hashlib.sha256(jti.encode()).hexdigest()
        if self.get(f"security:revoked:{identifier}") or not self.put(
            f"security:replay:{identifier}", "1", max(1, expiry - int(time())), nx=True
        ):
            raise BoundaryError("AUTHENTICATION_FAILED", "revoked or replayed service token")

    def seal(self, value: dict) -> str:
        payload = {key: item for key, item in value.items() if key != "_stored_value"}
        return self.cipher.encrypt(json.dumps(payload).encode()).decode()

    def read_job(self, key: str) -> dict | None:
        value = self.get(key)
        if not value:
            return None
        job = json.loads(self.cipher.decrypt(value.encode()))
        job["_stored_value"] = value
        return job

    def save_job(self, job: dict, ttl: int, lease: tuple[str, str]) -> None:
        """Fence encrypted inbox/outbox writes by lease owner and snapshot CAS."""
        lease_key, owner = lease
        expected = job["_stored_value"]
        replacement = self.seal(job)
        if self.redis is not None:
            try:
                saved = self.redis.eval(
                    """
                    if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end
                    if redis.call('GET', KEYS[2]) ~= ARGV[2] then return 0 end
                    redis.call('SET', KEYS[2], ARGV[3], 'EX', ARGV[4])
                    return 1
                    """,
                    2,
                    lease_key,
                    job["key"],
                    owner,
                    expected,
                    replacement,
                    str(ttl),
                )
            except RedisError as exc:
                raise BoundaryError("TASK_FAILED", "execution store unavailable", 503) from exc
        else:
            with self.lock:
                saved = self.get(lease_key) == owner and self.get(job["key"]) == expected
                if saved:
                    self.put(job["key"], replacement, ttl)
        if not saved:
            raise BoundaryError("STATE_CONFLICT", "execution lease or snapshot lost", 409)
        job["_stored_value"] = replacement

    def submit(
        self, context: dict, payload: dict, grant: dict | None, idempotency_key: str, ttl: int
    ) -> dict:
        # Atomic task reservation includes payload fingerprint and acknowledgement.
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        digest = hashlib.sha256(idempotency_key.encode()).hexdigest()
        tenant, user, task = context["tenant_id"], context["user_id"], payload["task_id"]
        idem_key = f"tenant:{tenant}:user:{user}:idem:{digest}"
        job_key = f"tenant:{tenant}:task:{task}:execution"
        ack = {"request_id": context["request_id"], "task_id": task, "accepted": True}
        job: dict = {
            "context": context,
            "payload": payload,
            "grant": grant,
            "ack": ack,
            "fingerprint": fingerprint,
            "status": "PENDING",
            "events": [],
            "sent": 0,
            "attempts": 0,
            "next_attempt": 0,
            "key": job_key,
            "resource_epoch": self.epochs(
                tenant, payload["knowledge_base_id"], payload.get("document_id")
            ),
        }
        if self.redis is not None:
            try:
                result = int(
                    self.redis.eval(
                        """
                  local existing = redis.call('GET', KEYS[1])
                  if existing then return 0 end
                  if redis.call('EXISTS', KEYS[2]) == 1 then return 2 end
                  redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[3])
                  redis.call('SET', KEYS[2], ARGV[2], 'EX', ARGV[3])
                  return 1
                """,
                        2,
                        idem_key,
                        job_key,
                        json.dumps({"fingerprint": fingerprint, "ack": ack}),
                        self.seal(job),
                        str(ttl),
                    )
                )
            except RedisError as exc:
                raise BoundaryError("TASK_FAILED", "execution store unavailable", 503) from exc
        else:
            with self.lock:
                result = 0 if self.get(idem_key) else 2 if self.get(job_key) else 1
                if result == 1:
                    self.put(job_key, self.seal(job), ttl)
                    self.put(idem_key, json.dumps({"fingerprint": fingerprint, "ack": ack}), ttl)
        if result == 2:
            raise BoundaryError("IDEMPOTENCY_CONFLICT", "task already reserved", 409)
        if result == 0:
            previous = json.loads(self.get(idem_key) or "{}")
            if previous.get("fingerprint") != fingerprint:
                raise BoundaryError("IDEMPOTENCY_CONFLICT", "idempotency payload mismatch", 409)
            return previous["ack"]
        return ack

    def jobs(self) -> list[str]:
        if self.redis is not None:
            return list(self.redis.scan_iter("tenant:*:task:*:execution"))
        return [key for key in self.memory if key.endswith(":execution") and self.get(key)]

    def acquire(self, key: str, ttl: int = 120) -> str | None:
        owner = str(uuid4())
        return owner if self.put(key, owner, ttl, nx=True) else None

    def release(self, key: str, owner: str) -> None:
        if self.redis is not None:
            self.redis.eval(
                "if redis.call('GET', KEYS[1]) == ARGV[1] then "
                "return redis.call('DEL', KEYS[1]) end return 0",
                1,
                key,
                owner,
            )
        else:
            with self.lock:
                if self.get(key) == owner:
                    self.memory.pop(key, None)

    def renew(self, key: str, owner: str, ttl: int) -> bool:
        if self.redis is not None:
            return bool(
                self.redis.eval(
                    "if redis.call('GET', KEYS[1]) == ARGV[1] then "
                    "return redis.call('EXPIRE', KEYS[1], ARGV[2]) end return 0",
                    1,
                    key,
                    owner,
                    str(ttl),
                )
            )
        with self.lock:
            if self.get(key) != owner:
                return False
            self.put(key, owner, ttl)
            return True

    def epoch_key(self, tenant: int, kb: int, doc: int | None = None) -> str:
        return f"tenant:{tenant}:kb:{kb}:execution-epoch" + (
            f":doc:{doc}" if doc is not None else ""
        )

    def epochs(self, tenant: int, kb: int, doc: int | None) -> list[str]:
        return [
            self.get(self.epoch_key(tenant, kb)) or "0",
            self.get(self.epoch_key(tenant, kb, doc)) or "0",
        ]

    def fence_delete(
        self, tenant: int, kb: int, doc: int | None, ttl: int, lease: tuple[str, str]
    ) -> None:
        # Cancel previously queued executions, not Java's authoritative document state.
        key = self.epoch_key(tenant, kb, doc)
        lease_key, owner = lease
        if self.redis is not None:
            fenced = self.redis.eval(
                "if redis.call('GET', KEYS[1]) ~= ARGV[1] then return 0 end "
                "redis.call('INCR', KEYS[2]); return redis.call('EXPIRE', KEYS[2], ARGV[2])",
                2,
                lease_key,
                key,
                owner,
                str(ttl),
            )
        else:
            with self.lock:
                fenced = self.get(lease_key) == owner
                if fenced:
                    self.put(key, str(int(self.get(key) or "0") + 1), ttl)
        if not fenced:
            raise BoundaryError("STATE_CONFLICT", "execution lease lost", 409)
