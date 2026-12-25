"""Disposable four-store HTTP acceptance; seeded users bypass the unfinished login persistence.

Requires java-api target executable jar, Java/Python test Compose stacks on isolated ports.
No business credentials or database names are accepted. Output contains assertions only.
"""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep, time
from uuid import uuid4

import httpx
import jwt
import pymysql
import yaml
from cryptography.fernet import Fernet
from jsonschema import Draft202012Validator, FormatChecker
from minio import Minio
from qdrant_client import QdrantClient

from app.config import Settings
from app.models import ServiceContext
from app.security import Tokens
from app.state import State

USER = "business-user-fixture-key-012345678901234567890"
SERVICE = "business-service-fixture-key-012345678901234567"
CALLBACK = "business-callback-fixture-key-01234567890123456"


def port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for(predicate, description: str, timeout: int = 60):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        try:
            value = predicate()
            if value:
                return value
        except (httpx.HTTPError, pymysql.Error):
            pass
        sleep(0.25)
    raise AssertionError(f"timed out: {description}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Save a separate report without replacing history"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    jar = root / "java-api/target/java-api-0.0.1-SNAPSHOT.jar"
    assert jar.is_file(), "build executable Java jar before acceptance"
    reports = root / "python-rag/reports"
    reports.mkdir(exist_ok=True)
    ignored = root / "java-api/target/business-acceptance"
    ignored.mkdir(exist_ok=True)
    java_port, python_port = port(), port()
    java_url, python_url = f"http://127.0.0.1:{java_port}", f"http://127.0.0.1:{python_port}"
    tenant = int(time() * 1000000)
    other_tenant, owner, outsider, peer = tenant + 1, tenant + 2, tenant + 3, tenant + 4
    kb, role = tenant + 5, tenant + 6
    bucket, collection = f"business-{uuid4().hex}", f"business_{uuid4().hex}"
    encryption = Fernet.generate_key().decode()
    database = pymysql.connect(
        host="127.0.0.1",
        port=13306,
        user="acceptance",
        password="acceptance-only-password",
        database="acceptance",
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )
    objects = Minio(
        "127.0.0.1:19000",
        access_key="integration-only",
        secret_key="integration-only-disposable-password",
        secure=False,
    )
    qdrant = QdrantClient(url="http://127.0.0.1:16333")
    state = State("redis://127.0.0.1:16379/14", encryption)
    specification = yaml.safe_load(
        (root / "contracts/openapi/java-api.yaml").read_text(encoding="utf-8")
    )
    response_checks: list[dict] = []

    def verify_java_response(response: httpx.Response) -> None:
        if str(response.request.url).startswith(java_url) and response.request.url.path.startswith(
            "/api/v1/"
        ):
            for route, methods in specification["paths"].items():
                pattern = re.sub(r"\{\w+\}", r"[^/]+", route)
                operation = methods.get(response.request.method.lower())
                if not operation or not re.fullmatch(pattern, response.request.url.path):
                    continue
                response.read()
                request_id = response.headers.get("X-Request-Id")
                assert request_id, "Java response missing request ID"
                if response.status_code == 204:
                    assert response.content == b"", "204 must have no body"
                else:
                    definition = operation["responses"].get(str(response.status_code))
                    if definition and "$ref" in definition:
                        definition = specification["components"]["responses"][
                            definition["$ref"].split("/")[-1]
                        ]
                    schema = (
                        definition["content"]["application/json"]["schema"]
                        if definition
                        else {"$ref": "#/components/schemas/ErrorResponse"}
                    )
                    body = response.json()
                    validator = Draft202012Validator(
                        {"allOf": [schema], "components": specification["components"]},
                        format_checker=FormatChecker(),
                    )
                    assert validator.is_valid(body), "Java response violates OpenAPI"
                    assert body["request_id"] == request_id, "HTTP request ID mismatch"
                response_checks.append(
                    {"operation": operation["operationId"], "status": response.status_code}
                )
                return
            raise AssertionError("Java acceptance used an undocumented public operation")

    http = httpx.Client(
        timeout=15, trust_env=False, event_hooks={"response": [verify_java_response]}
    )
    processes, streams, checks = {}, [], []
    trigger = "acceptance_" + uuid4().hex
    settings = Settings(app_env="test", jwt_service_secret=SERVICE, jwt_callback_secret=CALLBACK)
    tokens = Tokens(settings, state)

    def record(name: str):
        checks.append(name)
        print(f"PASS {name}", flush=True)

    def sql(statement, args=()):
        with database.cursor() as cursor:
            cursor.execute(statement, args)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def stop(name):
        process = processes.pop(name, None)
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)

    def start_java():
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(
                ("DB_", "JWT_", "SPRING_", "DOCUMENT_", "JAVA_MINIO_", "RAG_", "AUTH_")
            )
        } | {
            "SPRING_PROFILES_ACTIVE": "mysql,test",
            "DB_HOST": "127.0.0.1",
            "DB_PORT": "13306",
            "DB_NAME": "acceptance",
            "DB_URL": "jdbc:mysql://127.0.0.1:13306/acceptance?allowPublicKeyRetrieval=true&useSSL=false&serverTimezone=UTC",
            "DB_USERNAME": "acceptance",
            "DB_PASSWORD": "acceptance-only-password",
            "JWT_USER_SECRET": USER,
            "JWT_SERVICE_SECRET": SERVICE,
            "JWT_CALLBACK_SECRET": CALLBACK,
            "DOCUMENT_INGEST_ENABLED": "true",
            "JAVA_MINIO_ENDPOINT": "http://127.0.0.1:19000",
            "JAVA_MINIO_ACCESS_KEY": "integration-only",
            "JAVA_MINIO_SECRET_KEY": "integration-only-disposable-password",
            "MINIO_BUCKET": bucket,
            "RAG_BASE_URL": python_url,
        }
        log = (ignored / f"java-{len(streams)}.log").open("w", encoding="utf-8")
        streams.append(log)
        processes["java"] = subprocess.Popen(
            ["java", "-jar", str(jar), f"--server.port={java_port}"],
            cwd=root / "java-api",
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        wait_for(lambda: http.get(java_url + "/api/v1/health").status_code == 200, "Java readiness")

    def start_python(worker: bool):
        # Keep Java user signing secret out of the Python service environment.
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("JWT_", "JAVA_MINIO", "MINIO_ROOT", "DB_", "SPRING_"))
            and key not in {"MINIO_ACCESS_KEY", "MINIO_SECRET_KEY"}
        }
        env.update(
            {
                "APP_ENV": "test",
                "PROVIDER": "mock",
                "JWT_SERVICE_SECRET": SERVICE,
                "JWT_CALLBACK_SECRET": CALLBACK,
                "REDIS_URL": "redis://127.0.0.1:16379/14",
                "EXECUTION_ENCRYPTION_KEY": encryption,
                "QDRANT_URL": "http://127.0.0.1:16333",
                "QDRANT_COLLECTION": collection,
                "MINIO_ALLOWED_ORIGINS": '["http://127.0.0.1:19000"]',
                "MINIO_BUCKET": bucket,
                "JAVA_CALLBACK_URL": java_url + "/internal/rag/task-events",
                "WORKER_ENABLED": str(worker).lower(),
            }
        )
        log = (ignored / f"python-{len(streams)}.log").open("w", encoding="utf-8")
        streams.append(log)
        processes["python"] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app_factory",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(python_port),
            ],
            cwd=root / "python-rag",
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        wait_for(lambda: http.get(python_url + "/health").status_code == 200, "Python readiness")

    def user_token(user=owner, selected_tenant=tenant):
        now = int(time())
        return jwt.encode(
            {
                "iss": "java-api",
                "aud": "java-api",
                "sub": str(user),
                "user_id": user,
                "tenant_id": selected_tenant,
                "token_type": "user",
                "iat": now,
                "nbf": now,
                "exp": now + 900,
                "jti": str(uuid4()),
            },
            USER,
            algorithm="HS256",
            headers={"kid": "user-v1"},
        )

    def upload(
        key,
        content=b"Business policy LIVE-JAVA-2026 requires manager approval.",
        user=owner,
        selected_tenant=tenant,
    ):
        return http.post(
            java_url + "/api/v1/documents",
            headers={
                "Authorization": "Bearer " + user_token(user, selected_tenant),
                "Idempotency-Key": key,
            },
            data={"knowledge_base_id": str(kb)},
            files={"file": ("policy.txt", content, "text/plain")},
        )

    def query(task_id, user=owner, selected_tenant=tenant):
        return http.get(
            java_url + f"/api/v1/tasks/{task_id}",
            headers={"Authorization": "Bearer " + user_token(user, selected_tenant)},
        )

    def callback(event, user=owner, selected_tenant=tenant):
        context = ServiceContext(
            tenant_id=selected_tenant,
            user_id=user,
            request_id=event["request_id"],
            kb_ids=[kb],
            scope=["rag:documents"],
        )
        return http.post(
            java_url + "/internal/rag/task-events",
            json=event,
            headers={
                "Authorization": "Bearer " + tokens.callback(context),
                "X-Request-Id": event["request_id"],
            },
        )

    try:
        objects.make_bucket(bucket)
        start_java()  # Flyway applies V1/V2 before synthetic seed data.
        sql(
            "INSERT INTO tenant(id,tenant_code,name) VALUES(%s,%s,'Synthetic acceptance'),(%s,%s,'Synthetic outsider')",
            (tenant, str(tenant), other_tenant, str(other_tenant)),
        )
        for user in (owner, outsider, peer):
            sql(
                "INSERT INTO app_user(id,email) VALUES(%s,%s)", (user, f"{user}@acceptance.invalid")
            )
        sql(
            "INSERT INTO tenant_user(tenant_id,user_id) VALUES(%s,%s),(%s,%s),(%s,%s)",
            (tenant, owner, tenant, peer, other_tenant, outsider),
        )
        sql(
            "INSERT INTO `role`(id,tenant_id,code,name) VALUES(%s,%s,'acceptance','Synthetic role'),(%s,%s,'acceptance','Synthetic outsider role')",
            (role, tenant, role + 1, other_tenant),
        )
        sql(
            "INSERT INTO user_role(tenant_id,user_id,role_id) VALUES(%s,%s,%s),(%s,%s,%s)",
            (tenant, owner, role, other_tenant, outsider, role + 1),
        )
        for tid, rid in ((tenant, role), (other_tenant, role + 1)):
            sql(
                "INSERT INTO role_permission(tenant_id,role_id,permission_id) SELECT %s,%s,id FROM permission WHERE code IN ('document:write','task:read')",
                (tid, rid),
            )
        sql(
            "INSERT INTO knowledge_base(id,tenant_id,owner_user_id,name,created_by) VALUES(%s,%s,%s,'Synthetic private KB',%s)",
            (kb, tenant, owner, owner),
        )
        key = str(uuid4())
        response = upload(key)
        assert response.status_code == 202, f"upload failed: {response.status_code}"
        task = response.json()["data"]
        task_id = task["task_id"]
        assert upload(key).json()["data"] == task
        assert upload(key, b"different bytes").status_code == 409
        assert upload(str(uuid4()), user=peer).status_code == 403
        assert upload(str(uuid4()), user=outsider, selected_tenant=other_tenant).status_code == 404
        assert query(task_id, outsider, other_tenant).status_code == 404
        assert query(task_id, peer).status_code == 403
        record("upload_idempotency_and_persisted_tenant_permission_isolation")
        wait_for(
            lambda: (
                sql(
                    "SELECT dispatch_attempts FROM task WHERE tenant_id=%s AND id=%s",
                    (tenant, task_id),
                )[0]["dispatch_attempts"]
                >= 1
            ),
            "dispatch attempt while Python is down",
        )
        assert query(task_id).json()["data"]["status"] == "PENDING"
        stop("python")
        second = upload(str(uuid4())).json()["data"]
        event = {
            "event_id": str(uuid4()),
            "sequence": 1,
            "task_id": second["task_id"],
            "status": "PROCESSING",
            "progress": 10,
            "request_id": second["request_id"],
        }
        sql(
            f"ALTER TABLE task ADD CONSTRAINT {trigger} CHECK (NOT (request_id=%s AND last_event_sequence>0))",
            (second["request_id"],),
        )
        assert callback(event).status_code == 500
        sql(f"ALTER TABLE task DROP CHECK {trigger}")
        assert (
            sql(
                "SELECT COUNT(*) AS n FROM task_event WHERE tenant_id=%s AND task_id=%s",
                (tenant, second["task_id"]),
            )[0]["n"]
            == 0
        )
        assert query(second["task_id"]).json()["data"]["status"] == "PENDING"
        with ThreadPoolExecutor(max_workers=4) as executor:
            assert all(
                response.status_code == 204
                for response in executor.map(lambda _: callback(event), range(4))
            )
        assert (
            sql(
                "SELECT COUNT(*) AS n FROM task_event WHERE tenant_id=%s AND task_id=%s",
                (tenant, second["task_id"]),
            )[0]["n"]
            == 1
        )
        assert (
            callback(
                event | {"sequence": 3, "event_id": str(uuid4()), "status": "INDEXING"}
            ).status_code
            == 409
        )
        assert (
            callback(
                event
                | {"sequence": 2, "event_id": str(uuid4()), "status": "INDEXING", "progress": 50}
            ).status_code
            == 204
        )
        assert (
            callback(
                event
                | {"sequence": 3, "event_id": str(uuid4()), "status": "SUCCESS", "progress": 100}
            ).status_code
            == 204
        )
        record("mysql_transaction_rollback_and_concurrent_duplicate_callbacks")
        stop("java")
        start_python(False)
        start_java()
        wait_for(
            lambda: (
                sql(
                    "SELECT dispatch_state FROM task WHERE tenant_id=%s AND id=%s",
                    (tenant, task_id),
                )[0]["dispatch_state"]
                == "SENT"
            ),
            "durable dispatch after Java restart",
        )
        assert query(task_id).json()["data"]["status"] == "PENDING"
        record("java_process_restart_recovers_dispatch_and_202_is_not_success")
        stop("java")
        stop("python")
        start_python(True)
        execution_key = f"tenant:{tenant}:task:{task_id}:execution"
        job = wait_for(
            lambda: (
                item
                if (item := state.read_job(execution_key)) and item["status"] == "SUCCESS"
                else None
            ),
            "indexing with Java callback unavailable",
        )
        assert job["sent"] == 0 and len(job["events"]) == 3
        stop("python")
        start_java()
        start_python(True)
        wait_for(
            lambda: query(task_id).json()["data"]["status"] == "SUCCESS",
            "callback outbox recovery across Python restart",
            # Windows terminate is abrupt; let the old worker's 150s KB lease expire.
            timeout=220,
        )
        events = state.read_job(execution_key)["events"]
        assert (
            sql(
                "SELECT COUNT(*) AS n FROM task_event WHERE tenant_id=%s AND task_id=%s",
                (tenant, task_id),
            )[0]["n"]
            == 3
        )
        assert sql(
            "SELECT status,current_version_no FROM document WHERE tenant_id=%s AND id=%s",
            (tenant, task["document_id"]),
        )[0] == {"status": "ACTIVE", "current_version_no": 1}
        assert sql(
            "SELECT index_status,parser_status FROM document_version WHERE tenant_id=%s AND document_id=%s",
            (tenant, task["document_id"]),
        )[0] == {"index_status": "READY", "parser_status": "READY"}
        record("python_process_restart_recovers_encrypted_inbox_and_callback_outbox")
        stop("java")
        start_java()
        for event in events:
            assert callback(event).status_code == 204
        assert callback(events[0] | {"progress": 20}).status_code == 409
        assert callback(events[0], outsider, other_tenant).status_code == 401
        assert callback(events[0] | {"request_id": str(uuid4())}).status_code == 401
        assert query(task_id).json()["data"]["sequence"] == 3
        record("java_process_restart_preserves_event_idempotency_and_terminal_state")
        # Real Qdrant contains Java-signed USER visibility; verify tenant and user filters via Python HTTP.
        for tid, uid, expected in (
            (tenant, owner, True),
            (other_tenant, outsider, False),
            (tenant, peer, False),
        ):
            now, rid = int(time()), str(uuid4())
            identity = jwt.encode(
                {
                    "iss": "java-api",
                    "aud": "python-rag",
                    "sub": rid,
                    "request_id": rid,
                    "token_type": "service",
                    "tenant_id": tid,
                    "user_id": uid,
                    "kb_ids": [kb],
                    "scope": ["rag:retrieve"],
                    "jti": str(uuid4()),
                    "iat": now,
                    "nbf": now,
                    "exp": now + 60,
                },
                SERVICE,
                algorithm="HS256",
                headers={"kid": "j2p-v1"},
            )
            result = http.post(
                python_url + "/rag/retrieve",
                json={"question": "LIVE-JAVA-2026 manager approval"},
                headers={"Authorization": "Bearer " + identity, "X-Request-Id": rid},
            )
            assert result.status_code == 200 and bool(result.json()["candidates"]) is expected
        record("real_vector_tenant_and_private_user_isolation")
        # Persisted permission changes take effect despite previously valid bearer credentials.
        old_user_identity = user_token()
        sql(
            "UPDATE tenant_user SET member_status='SUSPENDED' WHERE tenant_id=%s AND user_id=%s",
            (tenant, owner),
        )
        assert (
            http.get(
                java_url + f"/api/v1/tasks/{task_id}",
                headers={"Authorization": "Bearer " + old_user_identity},
            ).status_code
            == 403
        )
        assert (
            http.post(
                java_url + "/api/v1/documents",
                headers={
                    "Authorization": "Bearer " + old_user_identity,
                    "Idempotency-Key": str(uuid4()),
                },
                data={"knowledge_base_id": str(kb)},
                files={"file": ("policy.txt", b"Revoked user upload", "text/plain")},
            ).status_code
            == 403
        )
        record("persisted_membership_revocation_blocks_old_tokens")
    finally:
        stop("java")
        stop("python")
        for stream in streams:
            stream.close()
        if sql(
            "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA='acceptance' AND TABLE_NAME='task' AND CONSTRAINT_NAME=%s",
            (trigger,),
        ):
            sql(f"ALTER TABLE task DROP CHECK {trigger}")
        # Cleanup only this run's synthetic resources; this is not business deletion orchestration.
        for item in objects.list_objects(bucket, recursive=True):
            objects.remove_object(bucket, item.object_name)
        objects.remove_bucket(bucket)
        if qdrant.collection_exists(collection):
            qdrant.delete_collection(collection)
        for redis_key in state.redis.scan_iter(f"tenant:{tenant}:*"):
            state.redis.delete(redis_key)
        for table in (
            "task_event",
            "task",
            "document_version",
            "document",
            "knowledge_base_acl",
            "knowledge_base",
            "role_permission",
            "user_role",
            "tenant_user",
            "role",
            "tenant",
        ):
            sql(
                f"DELETE FROM `{table}` WHERE {'id' if table == 'tenant' else 'tenant_id'} IN (%s,%s)",
                (tenant, other_tenant),
            )
        sql("DELETE FROM app_user WHERE id IN (%s,%s,%s)", (owner, outsider, peer))
        database.close()
        qdrant.close()
        http.close()
    report = {
        "provider": "mock",
        "passed": len(checks),
        "checks": checks,
        "scope": "real processes, HTTP, MySQL, MinIO, Redis and Qdrant; seeded identity fixtures bypass login",
        "production_acceptance": False,
        "synthetic_resource_cleanup": True,
        "response_contract": {
            "version": specification["info"]["version"],
            "valid": bool(response_checks),
            "checked_responses": len(response_checks),
            "operations": sorted({item["operation"] for item in response_checks}),
            "statuses": sorted({item["status"] for item in response_checks}),
        },
    }
    output = args.output or reports / "java-business-acceptance.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
