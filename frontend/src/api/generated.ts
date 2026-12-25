/* Generated from Java OpenAPI. Run npm run contracts; do not edit. */
export interface paths {
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Password login using the in-memory user/membership adapter. No public account/password registration endpoint or production persistence is implemented. */
        post: operations["login"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Rotates the in-memory refresh-token pair and rechecks in-memory membership. A reused refresh token revokes its token family. */
        post: operations["refreshToken"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/sms/send": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Local SMS adapter only. Disabled by default, enabled in dev/test; no real provider sends the code and no OTP is returned. */
        post: operations["sendSmsCode"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/sms/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Consumes the local SMS verification code once; users, sessions and membership are in-memory development adapters. */
        post: operations["smsLogin"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Requires a Java user JWT. Revokes all in-memory refresh sessions for that user. Existing access JWTs remain valid until expiry unless separately rejected by current tenant authorization; client must clear the local token pair. Returns no response body. */
        post: operations["logout"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tenants/current": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Requires tenant:read and active in-memory tenant membership. Tenant/user context comes from the verified Java JWT, not client X-Tenant-Id/X-User-Id. */
        get: operations["currentTenant"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/kb": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Requires kb:read. Uses the in-memory KB/ACL store; returns all accessible items. cursor is ignored and limit is validated only, without slicing the list. This API has not implemented pagination. */
        get: operations["listKnowledgeBases"];
        put?: never;
        /** @description Requires kb:manage. Creates metadata in the in-memory development store; this does not create the persisted MySQL KB required by document upload. */
        post: operations["createKnowledgeBase"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/kb/{knowledgeBaseId}/acl": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Requires kb:manage and current-tenant KB metadata in the in-memory development store. */
        get: operations["listKnowledgeBaseAcl"];
        put?: never;
        /** @description Requires kb:manage. Writes the in-memory ACL store and checks active in-memory tenant principals. Invalid/missing KB or principal input returns INVALID_ARGUMENT, and duplicate grants return STATE_CONFLICT. */
        post: operations["grantKnowledgeBaseAcl"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Implemented only under the mysql profile. Ingestion is disabled by default; enabling document.ingest-enabled=true also requires dev/test. Rechecks persisted membership, document:write and KB ACL. Same key/input returns the original task; changed input returns 409. Stored Java authentication/KB adapters are not yet unified. 202 is submission, not completion. */
        post: operations["uploadDocument"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{taskId}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Implemented only under mysql. Requires persisted active membership and task:read; restricts the task to its tenant/creator and rechecks persisted KB access. Use polling; Java SSE is not implemented. */
        get: operations["getTask"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{taskId}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        post: operations["retryTask"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{taskId}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        post: operations["cancelTask"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tasks/{taskId}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        get: operations["streamTaskEvents"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        post: operations["chat"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        get: operations["listChatHistory"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Planned contract only: no Java controller/client implementation or acceptance evidence exists yet. Vue must not treat this path or its response schema as an available API. */
        get: operations["listAuditLogs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/internal/rag/task-events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** @description Python reports progress; Java binds the callback JWT and X-Request-Id to its existing task context. Optional diagnostic tenant/user headers must agree. Sequences are contiguous from 1; exact event retries return 204, changed duplicates and terminal-state changes return 409. Unknown tasks are rejected without creating task records. MySQL profile atomically stores the event and state change; other profiles use an in-memory test adapter. Internal Python-to-Java use only; Vue must not call this endpoint or hold a callback/service JWT. */
        post: operations["receiveRagTaskEvent"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** @description Public application liveness endpoint; dependency readiness and RAG acceptance are outside this payload. */
        get: operations["health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        ApiResponse: {
            /** @description HTTP request correlation ID; a safe caller-supplied value or a generated UUID. */
            request_id: string;
            code: string;
            message: string;
            data: unknown;
        };
        /** @description Actual Java failure envelope. UPSTREAM_TIMEOUT and TASK_FAILED exist in ErrorCode, but the current chat gateway is not implemented. */
        ErrorResponse: {
            /** @description HTTP request correlation ID; a safe caller-supplied value or a generated UUID. */
            request_id: string;
            /** @enum {string} */
            code: "AUTHENTICATION_FAILED" | "FORBIDDEN" | "NOT_FOUND" | "METHOD_NOT_ALLOWED" | "INVALID_ARGUMENT" | "RATE_LIMITED" | "UPSTREAM_TIMEOUT" | "TASK_FAILED" | "IDEMPOTENCY_CONFLICT" | "STATE_CONFLICT" | "INTERNAL_ERROR";
            /** @description English diagnostic message. Vue should render localized text from code and retain request_id for troubleshooting. */
            message: string;
            data: null;
        };
        LoginRequest: {
            identifier: string;
            /** Format: password */
            password: string;
            /**
             * Format: int64
             * @description Optional active tenant selection at login. Required when the user has multiple active memberships. Selection is checked by the in-memory membership adapter. Explicit null is equivalent to omission; zero and negative values return 400 INVALID_ARGUMENT.
             */
            tenant_id?: number | null;
        };
        RefreshTokenRequest: {
            refresh_token: string;
        };
        SmsSendRequest: {
            phone: string;
        };
        SmsLoginRequest: {
            phone: string;
            code: string;
            /**
             * Format: int64
             * @description Optional active tenant selection at login. Required when the user has multiple active memberships. Selection is checked by the in-memory membership adapter. Explicit null is equivalent to omission; zero and negative values return 400 INVALID_ARGUMENT.
             */
            tenant_id?: number | null;
        };
        CreateKnowledgeBaseRequest: {
            name: string;
            description?: string | null;
            /**
             * @description Omitted or explicit null becomes PRIVATE. Current DEPARTMENT default visibility alone does not grant department access; use an explicit department ACL.
             * @default PRIVATE
             * @enum {string|null}
             */
            default_visibility: "PRIVATE" | "DEPARTMENT" | "TENANT" | null;
        };
        /** @description Exactly one scope shape: TENANT has no non-null principal; USER requires only a positive principal_user_id; DEPARTMENT requires only a positive principal_department_id. The unused principal may be omitted or explicit null. Java checks active current-tenant membership/department before granting. */
        GrantKnowledgeBaseAclRequest: {
            /** @enum {string} */
            scope_type: "TENANT" | "DEPARTMENT" | "USER";
            /** Format: int64 */
            principal_user_id?: number | null;
            /** Format: int64 */
            principal_department_id?: number | null;
        } & ({
            /** @constant */
            scope_type?: "TENANT";
            principal_user_id?: null;
            principal_department_id?: null;
        } | {
            /** @constant */
            scope_type?: "USER";
            principal_user_id: number;
            principal_department_id?: null;
        } | {
            /** @constant */
            scope_type?: "DEPARTMENT";
            principal_department_id: number;
            principal_user_id?: null;
        });
        /** @description Only PDF/DOCX/MD/TXT filenames, non-empty content, and up to 20 MiB are accepted. Content sniffing/scanning and production ingestion are not implemented. */
        DocumentUploadRequest: {
            /**
             * Format: int64
             * @description Requested resource only; Java rechecks membership and ACL.
             */
            knowledge_base_id: number;
            /** @description Optional title; defaults to the original filename. Blank titles are rejected. */
            title?: string;
            /**
             * Format: binary
             * @description Multipart file. Filename 1..255 characters, no slash/backslash or Unicode control characters (Cc), extension pdf/docx/md/txt (case insensitive); 1..20971520 bytes. Metadata is rejected before reading bytes or invoking persisted business state.
             */
            file: string;
        };
        ChatRequest: {
            question: string;
            /** @description Requested knowledge bases; Java computes the authorized scope. */
            knowledge_base_ids?: number[];
            /** @default false */
            stream: boolean;
        };
        TaskEvent: {
            /** Format: uuid */
            event_id: string;
            /** Format: int64 */
            sequence: number;
            /** Format: int64 */
            task_id: number;
            /** @enum {string} */
            status: "PENDING" | "PROCESSING" | "INDEXING" | "RETRYING" | "SUCCESS" | "FAILED" | "CANCELLED";
            progress: number;
            /** Format: uuid */
            request_id: string;
            error_code?: string;
            error_message?: string;
            index_version?: string;
        };
        AuthTokenData: {
            /** @description Java user access JWT; never a Python service token. */
            access_token: string;
            /** @description Opaque rotating refresh token. Persist the replacement token pair after refresh; reuse revokes its family. */
            refresh_token: string;
            /** @constant */
            token_type: "Bearer";
            /**
             * Format: int64
             * @description Configured access-token lifetime in seconds.
             */
            expires_in: number;
            user: components["schemas"]["AuthUserSummary"];
        };
        AuthUserSummary: {
            /** Format: int64 */
            id: number;
            phone: string;
            email: string | null;
            /** Format: int64 */
            tenant_id: number | null;
        };
        /** @description Local development/test SMS adapter result. accepted=true does not prove delivery by a real SMS provider; the OTP is not returned. */
        SmsSendData: {
            /** @constant */
            accepted: true;
            /**
             * Format: int64
             * @constant
             */
            cooldown_seconds: 60;
        };
        Tenant: {
            /** Format: int64 */
            id: number;
            name: string;
            status: string;
        };
        /** @description Actual Java record serialization uses camelCase for these fields. */
        KnowledgeBase: {
            /** Format: int64 */
            id: number;
            /** Format: int64 */
            tenantId: number;
            /** Format: int64 */
            ownerUserId: number;
            name: string;
            description: string | null;
            /** @constant */
            status: "ACTIVE";
            /** @enum {string} */
            defaultVisibility: "PRIVATE" | "DEPARTMENT" | "TENANT";
        };
        KnowledgeBaseListData: {
            items: components["schemas"]["KnowledgeBase"][];
            /** @description Always null in the current implementation; cursor and effective pagination remain unimplemented. */
            nextCursor: null;
        };
        /** @description Actual Java record serialization uses camelCase, although request field names use snake_case. */
        KnowledgeBaseAclEntry: {
            /** Format: int64 */
            id: number;
            /** Format: int64 */
            tenantId: number;
            /** Format: int64 */
            knowledgeBaseId: number;
            /** @enum {string} */
            scopeType: "TENANT" | "DEPARTMENT" | "USER";
            /** Format: int64 */
            principalUserId: number | null;
            /** Format: int64 */
            principalDepartmentId: number | null;
            /** Format: int64 */
            createdBy: number;
        };
        /** @description 202 acknowledges submission. Use task_id to poll; document processing has not necessarily succeeded. */
        DocumentUploadData: {
            /** Format: int64 */
            task_id: number;
            /** Format: int64 */
            document_id: number;
            /**
             * Format: uuid
             * @description Persisted task correlation ID used by Java/Python. This is separate from the top-level HTTP request_id and remains stable on an idempotent upload retry.
             */
            request_id: string;
        };
        /** @description Current document-task query fields. No error_code, error_message, timestamps or task list are returned by this endpoint. */
        TaskData: {
            /** Format: int64 */
            task_id: number;
            /** Format: int64 */
            knowledge_base_id: number;
            /** Format: int64 */
            document_id: number;
            /** @enum {string} */
            status: "PENDING" | "PROCESSING" | "INDEXING" | "RETRYING" | "SUCCESS" | "FAILED" | "CANCELLED";
            progress: number;
            /** Format: int64 */
            sequence: number;
            /**
             * Format: uuid
             * @description Stable task correlation ID, separate from the top-level HTTP request_id.
             */
            request_id: string;
            /**
             * @description SENT means the Python dispatch was acknowledged; it does not imply status=SUCCESS.
             * @enum {string}
             */
            dispatch_state: "NONE" | "PENDING" | "SENDING" | "SENT";
        };
        /** @description Application liveness payload; it does not report dependency readiness or RAG quality. */
        HealthData: {
            /** @constant */
            status: "UP";
            service: string;
            version: string;
        };
        AuthTokenResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["AuthTokenData"];
        };
        SmsSendResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["SmsSendData"];
        };
        TenantResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["Tenant"];
        };
        KnowledgeBaseResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["KnowledgeBase"];
        };
        KnowledgeBaseListResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["KnowledgeBaseListData"];
        };
        KnowledgeBaseAclResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["KnowledgeBaseAclEntry"];
        };
        KnowledgeBaseAclListResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["KnowledgeBaseAclEntry"][];
        };
        DocumentUploadResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["DocumentUploadData"];
        };
        TaskResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["TaskData"];
        };
        HealthResponse: components["schemas"]["ApiResponse"] & {
            /** @constant */
            code?: "OK";
            /** @constant */
            message?: "Success";
            data?: components["schemas"]["HealthData"];
        };
    };
    responses: {
        /** @description Missing, invalid or expired authentication */
        Unauthorized: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "AUTHENTICATION_FAILED",
                 *       "message": "Authentication is required.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description SMS cooldown or excessive invalid verification attempts */
        RateLimited: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "RATE_LIMITED",
                 *       "message": "Too many requests.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Invalid body, parameter or business argument */
        BadRequest: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "INVALID_ARGUMENT",
                 *       "message": "The request is invalid.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Missing tenant membership/permission or a disabled feature */
        Forbidden: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "FORBIDDEN",
                 *       "message": "You do not have permission to perform this action.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Resource not found in the authorized scope */
        NotFound: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "NOT_FOUND",
                 *       "message": "The requested resource was not found.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Idempotency key input changed or a state transition conflicts */
        Conflict: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Multipart upload exceeds the servlet limit */
        PayloadTooLarge: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "INVALID_ARGUMENT",
                 *       "message": "The uploaded file is too large.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Unexpected server error; do not display raw details to the user */
        InternalError: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "INTERNAL_ERROR",
                 *       "message": "An unexpected error occurred.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
        /** @description Authenticated requests using a method unsupported by a registered route; public routes do not require authentication. The Allow header lists supported methods. */
        MethodNotAllowed: {
            headers: {
                "X-Request-Id": components["headers"]["RequestId"];
                /** @description Supported HTTP methods for the matched route. */
                Allow?: string;
                [name: string]: unknown;
            };
            content: {
                /**
                 * @example {
                 *       "request_id": "vue-request-001",
                 *       "code": "METHOD_NOT_ALLOWED",
                 *       "message": "The request method is not allowed.",
                 *       "data": null
                 *     }
                 */
                "application/json": components["schemas"]["ErrorResponse"];
            };
        };
    };
    parameters: {
        /** @description For implemented document upload, reuse the same key for retries of identical user/KB/title/filename/content; changed input with the same tenant-scoped key returns 409. Other referencing operations are planned. */
        IdempotencyKey: string;
        /** @description Reserved pagination input. GET /api/v1/kb currently accepts but ignores cursor and does not validate its length. */
        PageCursor: string;
        /** @description GET /api/v1/kb currently validates 1..100 but does not limit the returned items; the endpoint is not paginated yet. */
        PageSize: number;
        TaskId: number;
        KnowledgeBaseId: number;
        /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
        RequestId: string;
    };
    requestBodies: never;
    headers: {
        /** @description Correlation ID selected by Java; matches the top-level request_id when a JSON envelope is present. */
        RequestId: string;
    };
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    login: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "access_token": "<access-token>",
                     *         "refresh_token": "<refresh-token>",
                     *         "token_type": "Bearer",
                     *         "expires_in": 900,
                     *         "user": {
                     *           "id": 1001,
                     *           "phone": "13900000001",
                     *           "email": null,
                     *           "tenant_id": 1
                     *         }
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["AuthTokenResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            500: components["responses"]["InternalError"];
        };
    };
    refreshToken: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshTokenRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "access_token": "<access-token>",
                     *         "refresh_token": "<refresh-token>",
                     *         "token_type": "Bearer",
                     *         "expires_in": 900,
                     *         "user": {
                     *           "id": 1001,
                     *           "phone": "13900000001",
                     *           "email": null,
                     *           "tenant_id": 1
                     *         }
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["AuthTokenResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            500: components["responses"]["InternalError"];
        };
    };
    sendSmsCode: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SmsSendRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "accepted": true,
                     *         "cooldown_seconds": 60
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["SmsSendResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            429: components["responses"]["RateLimited"];
            500: components["responses"]["InternalError"];
        };
    };
    smsLogin: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SmsLoginRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "access_token": "<access-token>",
                     *         "refresh_token": "<refresh-token>",
                     *         "token_type": "Bearer",
                     *         "expires_in": 900,
                     *         "user": {
                     *           "id": 1001,
                     *           "phone": "13900000001",
                     *           "email": null,
                     *           "tenant_id": 1
                     *         }
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["AuthTokenResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            500: components["responses"]["InternalError"];
        };
    };
    logout: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Logged out; empty body. */
            204: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content?: never;
            };
            401: components["responses"]["Unauthorized"];
            500: components["responses"]["InternalError"];
        };
    };
    currentTenant: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "id": 1,
                     *         "name": "Local development tenant",
                     *         "status": "ACTIVE"
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["TenantResponse"];
                };
            };
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            500: components["responses"]["InternalError"];
        };
    };
    listKnowledgeBases: {
        parameters: {
            query?: {
                /** @description Reserved pagination input. GET /api/v1/kb currently accepts but ignores cursor and does not validate its length. */
                cursor?: components["parameters"]["PageCursor"];
                /** @description GET /api/v1/kb currently validates 1..100 but does not limit the returned items; the endpoint is not paginated yet. */
                limit?: components["parameters"]["PageSize"];
            };
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "items": [
                     *           {
                     *             "id": 1001,
                     *             "tenantId": 1,
                     *             "ownerUserId": 1001,
                     *             "name": "Demo knowledge base",
                     *             "description": null,
                     *             "status": "ACTIVE",
                     *             "defaultVisibility": "PRIVATE"
                     *           }
                     *         ],
                     *         "nextCursor": null
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["KnowledgeBaseListResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            500: components["responses"]["InternalError"];
        };
    };
    createKnowledgeBase: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateKnowledgeBaseRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            201: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "id": 1001,
                     *         "tenantId": 1,
                     *         "ownerUserId": 1001,
                     *         "name": "Demo knowledge base",
                     *         "description": null,
                     *         "status": "ACTIVE",
                     *         "defaultVisibility": "PRIVATE"
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["KnowledgeBaseResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            409: components["responses"]["Conflict"];
            500: components["responses"]["InternalError"];
        };
    };
    listKnowledgeBaseAcl: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path: {
                knowledgeBaseId: components["parameters"]["KnowledgeBaseId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": [
                     *         {
                     *           "id": 5001,
                     *           "tenantId": 1,
                     *           "knowledgeBaseId": 1001,
                     *           "scopeType": "USER",
                     *           "principalUserId": 1002,
                     *           "principalDepartmentId": null,
                     *           "createdBy": 1001
                     *         }
                     *       ]
                     *     }
                     */
                    "application/json": components["schemas"]["KnowledgeBaseAclListResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            500: components["responses"]["InternalError"];
        };
    };
    grantKnowledgeBaseAcl: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path: {
                knowledgeBaseId: components["parameters"]["KnowledgeBaseId"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["GrantKnowledgeBaseAclRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            201: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "id": 5001,
                     *         "tenantId": 1,
                     *         "knowledgeBaseId": 1001,
                     *         "scopeType": "USER",
                     *         "principalUserId": 1002,
                     *         "principalDepartmentId": null,
                     *         "createdBy": 1001
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["KnowledgeBaseAclResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            409: components["responses"]["Conflict"];
            500: components["responses"]["InternalError"];
        };
    };
    uploadDocument: {
        parameters: {
            query?: never;
            header: {
                /** @description For implemented document upload, reuse the same key for retries of identical user/KB/title/filename/content; changed input with the same tenant-scoped key returns 409. Other referencing operations are planned. */
                "Idempotency-Key": components["parameters"]["IdempotencyKey"];
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["DocumentUploadRequest"];
            };
        };
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            202: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "task_id": 42,
                     *         "document_id": 73,
                     *         "request_id": "00000000-0000-4000-8000-000000000001"
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["DocumentUploadResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            413: components["responses"]["PayloadTooLarge"];
            500: components["responses"]["InternalError"];
        };
    };
    getTask: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path: {
                taskId: components["parameters"]["TaskId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Actual implemented success response; example uses synthetic values. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "task_id": 42,
                     *         "knowledge_base_id": 1001,
                     *         "document_id": 73,
                     *         "status": "PENDING",
                     *         "progress": 0,
                     *         "sequence": 0,
                     *         "request_id": "00000000-0000-4000-8000-000000000001",
                     *         "dispatch_state": "SENT"
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["TaskResponse"];
                };
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            403: components["responses"]["Forbidden"];
            404: components["responses"]["NotFound"];
            500: components["responses"]["InternalError"];
        };
    };
    retryTask: {
        parameters: {
            query?: never;
            header: {
                /** @description For implemented document upload, reuse the same key for retries of identical user/KB/title/filename/content; changed input with the same tenant-scoped key returns 409. Other referencing operations are planned. */
                "Idempotency-Key": components["parameters"]["IdempotencyKey"];
            };
            path: {
                taskId: components["parameters"]["TaskId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Planned, unimplemented response: Retry requested */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiResponse"];
                };
            };
        };
    };
    cancelTask: {
        parameters: {
            query?: never;
            header: {
                /** @description For implemented document upload, reuse the same key for retries of identical user/KB/title/filename/content; changed input with the same tenant-scoped key returns 409. Other referencing operations are planned. */
                "Idempotency-Key": components["parameters"]["IdempotencyKey"];
            };
            path: {
                taskId: components["parameters"]["TaskId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Planned, unimplemented response: Cancellation requested */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiResponse"];
                };
            };
        };
    };
    streamTaskEvents: {
        parameters: {
            query?: never;
            header?: {
                "Last-Event-ID"?: string;
            };
            path: {
                taskId: components["parameters"]["TaskId"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Planned, unimplemented response: Tenant-scoped task event stream */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
        };
    };
    chat: {
        parameters: {
            query?: never;
            header: {
                /** @description For implemented document upload, reuse the same key for retries of identical user/KB/title/filename/content; changed input with the same tenant-scoped key returns 409. Other referencing operations are planned. */
                "Idempotency-Key": components["parameters"]["IdempotencyKey"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatRequest"];
            };
        };
        responses: {
            /** @description Planned, unimplemented response: Synchronous response or a stream selected by Accept */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiResponse"];
                    "text/event-stream": string;
                };
            };
        };
    };
    listChatHistory: {
        parameters: {
            query?: {
                /** @description Reserved pagination input. GET /api/v1/kb currently accepts but ignores cursor and does not validate its length. */
                cursor?: components["parameters"]["PageCursor"];
                /** @description GET /api/v1/kb currently validates 1..100 but does not limit the returned items; the endpoint is not paginated yet. */
                limit?: components["parameters"]["PageSize"];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Planned, unimplemented response: Current user's authorized chat history */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiResponse"];
                };
            };
        };
    };
    listAuditLogs: {
        parameters: {
            query?: {
                /** @description Reserved pagination input. GET /api/v1/kb currently accepts but ignores cursor and does not validate its length. */
                cursor?: components["parameters"]["PageCursor"];
                /** @description GET /api/v1/kb currently validates 1..100 but does not limit the returned items; the endpoint is not paginated yet. */
                limit?: components["parameters"]["PageSize"];
                from?: string;
                to?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Planned, unimplemented response: Authorized audit records */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiResponse"];
                };
            };
        };
    };
    receiveRagTaskEvent: {
        parameters: {
            query?: never;
            header: {
                /** @description Must equal the existing task request_id and the JSON request_id. */
                "X-Request-Id": string;
                /** @description Optional diagnostic value; if supplied it must match the persisted task context. */
                "X-Tenant-Id"?: string;
                /** @description Optional diagnostic value; if supplied it must match the persisted task context. */
                "X-User-Id"?: string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TaskEvent"];
            };
        };
        responses: {
            /** @description Applied or exact event retry; empty body. */
            204: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content?: never;
            };
            400: components["responses"]["BadRequest"];
            401: components["responses"]["Unauthorized"];
            404: components["responses"]["NotFound"];
            409: components["responses"]["Conflict"];
            500: components["responses"]["InternalError"];
        };
    };
    health: {
        parameters: {
            query?: never;
            header?: {
                /** @description Optional correlation ID. Safe 1..128-character values are echoed in the envelope and response header; missing or invalid values are replaced with a generated UUID. It is not a tenant/user selector. */
                "X-Request-Id"?: components["parameters"]["RequestId"];
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Java application is serving requests. */
            200: {
                headers: {
                    "X-Request-Id": components["headers"]["RequestId"];
                    [name: string]: unknown;
                };
                content: {
                    /**
                     * @example {
                     *       "request_id": "vue-request-001",
                     *       "code": "OK",
                     *       "message": "Success",
                     *       "data": {
                     *         "status": "UP",
                     *         "service": "java-api",
                     *         "version": "0.0.1-SNAPSHOT"
                     *       }
                     *     }
                     */
                    "application/json": components["schemas"]["HealthResponse"];
                };
            };
            500: components["responses"]["InternalError"];
        };
    };
}
