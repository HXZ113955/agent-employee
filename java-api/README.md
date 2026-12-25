# Java API

Spring Boot 4 / Java 21 authentication foundation for the Agent Employee platform.

## Local run

Set the variables from the repository `.env.example`. The local SMS adapter needs a fixed code until a real provider is configured.

PowerShell example:

```powershell
$env:SPRING_PROFILES_ACTIVE = "dev"
$env:JWT_USER_SECRET = "replace-with-a-random-user-secret-at-least-32-bytes"
$env:JWT_SERVICE_SECRET = "replace-with-a-different-service-secret-at-least-32-bytes"
$env:JWT_CALLBACK_SECRET = "replace-with-a-different-callback-secret-at-least-32-bytes"
$env:AUTH_SMS_FIXED_CODE = "123456"
./mvnw.cmd spring-boot:run
```

The default address is `http://localhost:8080`. Use `--server.port=8081` when the default port is occupied.

## MySQL

Create the application database once; Flyway creates and updates its tables when the service starts:

```sql
CREATE DATABASE agent_employee CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
```

Set `SPRING_PROFILES_ACTIVE=mysql` and the `DB_*` variables documented in the repository `.env.example`, then start the service normally. The MySQL profile uses the migrations under `src/main/resources/db/migration`. Without this profile, the current in-memory authentication adapters remain available for local development and tests.

## Authentication API

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/sms/send` | Public | Issue a single-use, five-minute SMS code with a 60-second send cooldown |
| `POST` | `/api/v1/auth/sms/login` | Public | Exchange phone and code for an access/refresh token pair |
| `POST` | `/api/v1/auth/login` | Public | Password login for a provisioned account |
| `POST` | `/api/v1/auth/refresh` | Public | Rotate the refresh token and issue a new token pair |
| `POST` | `/api/v1/auth/logout` | Bearer JWT | Revoke the authenticated user's refresh sessions |

Access tokens use `Authorization: Bearer <token>`. User JWTs validate signature, issuer, audience, algorithm, key ID, expiry, not-before time, token ID, token type, and the active `tenant_id`. Login accepts an optional `tenant_id`; Java verifies membership before binding it to the token. Java-to-Python service JWTs additionally bind request ID, tenant, user, knowledge-base scope, and scopes.

The current user, SMS code, refresh-session, tenant membership, and knowledge-base stores are in-memory development adapters. Passwords are BCrypt hashes and only SHA-256 refresh-token hashes are retained. Replace these adapters with the existing `app_user`/`auth_session`/`tenant_user`/`knowledge_base`/`knowledge_base_acl` MySQL schema and Redis before multi-instance or production deployment.

Tenant and knowledge-base endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/tenants/current` | Return the tenant bound to the verified access token |
| `GET` | `/api/v1/kb` | List knowledge bases visible to the current member and ACL |
| `POST` | `/api/v1/kb` | Create a knowledge base with `kb:manage` permission |
| `GET` | `/api/v1/kb/{knowledgeBaseId}/acl` | List ACL grants in the current tenant |
| `POST` | `/api/v1/kb/{knowledgeBaseId}/acl` | Grant tenant, department, or user visibility |

## Verification

The MySQL document/task slice provides `POST /api/v1/documents`,
`GET /api/v1/tasks/{taskId}`, and `POST /internal/rag/task-events`.
It uses persisted membership/RBAC/KB checks, a transactional event ledger and
durable dispatch intent. Uploads are private to their creator and default disabled;
enable `DOCUMENT_INGEST_ENABLED=true` only with `mysql` plus `dev`/`test` until
production scanning is implemented. Java requires `JAVA_MINIO_*`, `MINIO_BUCKET`
and `RAG_BASE_URL`; Python receives no MinIO or user signing credentials.
This does not replace the existing in-memory authentication/KB management adapters.

Current interface/browser and four-store acceptance evidence:
[latest acceptance](../docs/最新验收记录.md),
[Java response contract](../docs/后端接口与返回数据.md),
[Vue client](../frontend/README.md).
The original process-restart procedure is retained in the
[historical acceptance guide](../docs/archive/Java持久化与业务联调验收.md).

```powershell
./mvnw.cmd clean test
```
