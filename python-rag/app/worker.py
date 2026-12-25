import logging
from threading import Event, Thread
from time import time
from uuid import uuid4

import httpx

from app.config import Settings
from app.engine import Engine
from app.models import ObjectGrant, ServiceContext
from app.objects import Objects
from app.security import BoundaryError, Tokens
from app.state import State


class Worker:
    def __init__(
        self,
        settings: Settings,
        state: State,
        engine: Engine,
        objects: Objects,
        tokens: Tokens,
        callback_client: httpx.Client | None = None,
    ) -> None:
        self.settings, self.state, self.engine = settings, state, engine
        self.objects, self.tokens = objects, tokens
        self.client = callback_client or httpx.Client(
            timeout=10, follow_redirects=False, trust_env=False
        )
        self.stop = Event()
        self.thread: Thread | None = None

    def start(self) -> None:
        self.thread = Thread(target=self.run, daemon=True, name="rag-worker")
        self.thread.start()

    def close(self) -> None:
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=self.settings.parse_timeout_seconds + 60)
        self.client.close()

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception:
                # No credentials, URLs, parser content or upstream exception bodies in logs.
                logging.getLogger(__name__).warning("worker cycle failed; will retry")
            self.stop.wait(self.settings.worker_poll_seconds)

    def save(self, job: dict, lease: tuple[str, str]) -> None:
        self.state.save_job(job, self.settings.task_ttl_seconds, lease)

    def event(
        self,
        job: dict,
        status: str,
        progress: int,
        lease: tuple[str, str],
        error: str | None = None,
    ) -> None:
        event = {
            "event_id": str(uuid4()),
            "sequence": len(job["events"]) + 1,
            "task_id": job["payload"]["task_id"],
            "status": status,
            "progress": progress,
            "request_id": job["context"]["request_id"],
            "index_version": self.engine.provider.model_name,
        }
        if error:
            event["error_code"] = error
            event["error_message"] = "document task failed; renew grant and retry through Java"
        job["events"].append(event)
        job["status"] = status
        self.save(job, lease)

    def flush(self, job: dict, lease: tuple[str, str], check_lease) -> None:
        context = ServiceContext(**job["context"])
        for event in job["events"][job["sent"] :]:
            check_lease()
            try:
                response = self.client.post(
                    self.settings.java_callback_url,
                    json=event,
                    headers={
                        "Authorization": f"Bearer {self.tokens.callback(context)}",
                        "X-Request-Id": context.request_id,
                        "X-Tenant-Id": str(context.tenant_id),
                        "X-User-Id": str(context.user_id),
                    },
                )
                if response.status_code != 204:
                    break
            except (httpx.HTTPError, BoundaryError):
                break
            job["sent"] += 1
            self.save(job, lease)

    def tick(self) -> None:
        for key in self.state.jobs():
            if self.stop.is_set():
                break
            job = self.state.read_job(key)
            if not job or job["next_attempt"] > time():
                continue
            context = ServiceContext(**job["context"])
            payload = job["payload"]
            lease = f"tenant:{context.tenant_id}:kb:{payload['knowledge_base_id']}:lease"
            owner = self.state.acquire(lease, ttl=self.settings.parse_timeout_seconds + 120)
            if not owner:
                continue
            execution_lease = (lease, owner)
            heartbeat_stop = Event()
            lease_valid = Event()
            lease_valid.set()

            def check_lease(lease_valid=lease_valid, lease=lease, owner=owner):
                if not lease_valid.is_set() or self.state.get(lease) != owner:
                    raise BoundaryError("STATE_CONFLICT", "execution lease lost", 409)

            def heartbeat(
                heartbeat_stop=heartbeat_stop, lease_valid=lease_valid, lease=lease, owner=owner
            ):
                while not heartbeat_stop.wait(5):
                    try:
                        if not self.state.renew(
                            lease, owner, self.settings.parse_timeout_seconds + 120
                        ):
                            lease_valid.clear()
                            return
                    except Exception:
                        lease_valid.clear()
                        return

            lease_thread = Thread(target=heartbeat, daemon=True)
            lease_thread.start()
            try:
                # Reread after locking: another worker may have completed it.
                job = self.state.read_job(key)
                if not job:
                    continue
                if job["status"] not in {"SUCCESS", "FAILED"}:
                    self.execute(job, context, execution_lease, check_lease)
                check_lease()
                self.flush(job, execution_lease, check_lease)
                if job["sent"] < len(job["events"]):
                    job["next_attempt"] = time() + 5
                    self.save(job, execution_lease)
            finally:
                heartbeat_stop.set()
                lease_thread.join(timeout=4)
                self.state.release(lease, owner)

    def execute(
        self, job: dict, context: ServiceContext, lease: tuple[str, str], check_lease
    ) -> None:
        payload = job["payload"]

        def check_execution():
            check_lease()
            if payload.get("operation") != "DELETE" and job["resource_epoch"] != self.state.epochs(
                context.tenant_id, payload["knowledge_base_id"], payload.get("document_id")
            ):
                raise BoundaryError("STATE_CONFLICT", "execution superseded by deletion", 409)

        try:
            check_execution()
            # A process can stop after persisting an intermediate event. Signal the
            # resumed attempt so Java never sees INDEXING -> PROCESSING directly.
            if job["status"] in {"PROCESSING", "INDEXING"}:
                self.event(job, "RETRYING", 0, lease)
            self.event(job, "PROCESSING", 10, lease)
            if payload.get("operation") == "DELETE":
                self.state.fence_delete(
                    context.tenant_id,
                    payload["knowledge_base_id"],
                    payload.get("document_id"),
                    self.settings.task_ttl_seconds,
                    lease,
                )
                self.event(job, "INDEXING", 70, lease)
                check_lease()
                self.engine.delete(
                    context,
                    payload["knowledge_base_id"],
                    payload.get("document_id"),
                    payload.get("document_version"),
                    check_lease=check_execution,
                )
            else:
                grant = ObjectGrant(**{k: v for k, v in job["grant"].items() if k != "expiry"})
                content = self.objects.download(grant, job["grant"]["expiry"])
                self.event(job, "INDEXING", 50, lease)
                self.engine.ingest(context, grant, content, check_lease=check_execution)
            self.event(job, "SUCCESS", 100, lease)
        except BoundaryError as exc:
            # Lost owners must abandon their snapshot, including failure/outbox
            # writes. A resource conflict under a valid lease is a task failure.
            check_lease()
            self.event(job, "FAILED", 0, lease, exc.code)
        except Exception:
            check_lease()
            job["attempts"] += 1
            if job["attempts"] >= 3:
                self.event(job, "FAILED", 0, lease, "TASK_FAILED")
            else:
                self.event(job, "RETRYING", 0, lease)
                job["next_attempt"] = time() + 2 ** job["attempts"]
                self.save(job, lease)
