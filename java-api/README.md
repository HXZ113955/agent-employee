# Java API

Spring Boot 4 / Java 21 authentication foundation for the Agent Employee platform.

## Local run

Set the variables from the repository `.env.example`. The local SMS adapter needs a fixed code until a real provider is configured.

PowerShell example:

```powershell
$env:JWT_SECRET = "replace-with-a-random-secret-at-least-32-bytes"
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

Access tokens use `Authorization: Bearer <token>`. User JWTs validate signature, issuer, audience, algorithm, key ID, expiry, not-before time, token ID, and token type. Java-to-Python service JWTs additionally bind request ID and scopes; tenant and knowledge-base claims remain optional until those modules are implemented.

The current user, SMS code, and refresh-session stores are in-memory development adapters. Passwords are BCrypt hashes and only SHA-256 refresh-token hashes are retained. Replace these adapters with the existing `app_user`/`auth_session` MySQL schema and Redis before multi-instance or production deployment.

## Verification

```powershell
./mvnw.cmd clean test
```
