-- Java-owned metadata schema for MySQL 8.0+.
-- Execute this migration after selecting the application database.
-- This file does not create a database and does not store files, vectors,
-- passwords in clear text, JWT keys, or provider credentials.

SET NAMES utf8mb4;

-- Global identity and tenant registry.
CREATE TABLE tenant (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_code VARCHAR(64) NOT NULL,
    name VARCHAR(255) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    max_storage_bytes BIGINT UNSIGNED NOT NULL DEFAULT 10737418240,
    max_document_count INT UNSIGNED NOT NULL DEFAULT 10000,
    max_monthly_token_count BIGINT UNSIGNED NOT NULL DEFAULT 10000000,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    deleted_at TIMESTAMP(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_tenant_code (tenant_code),
    KEY idx_tenant_status (status),
    CONSTRAINT chk_tenant_status CHECK (status IN ('ACTIVE', 'SUSPENDED', 'DELETING', 'DELETED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- app_user is the logical user table; USER is a MySQL system object.
CREATE TABLE app_user (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    email VARCHAR(320) NULL,
    phone VARCHAR(32) NULL,
    password_hash VARCHAR(255) NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    failed_login_count SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until TIMESTAMP(6) NULL,
    last_login_at TIMESTAMP(6) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_app_user_email (email),
    UNIQUE KEY uq_app_user_phone (phone),
    CONSTRAINT chk_app_user_identifier CHECK (email IS NOT NULL OR phone IS NOT NULL),
    CONSTRAINT chk_app_user_status CHECK (status IN ('ACTIVE', 'LOCKED', 'DISABLED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Stores only refresh-token hashes and rotation state; never store raw tokens.
CREATE TABLE auth_session (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    token_family_id BINARY(16) NOT NULL,
    refresh_token_hash BINARY(32) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    expires_at TIMESTAMP(6) NOT NULL,
    last_used_at TIMESTAMP(6) NULL,
    rotated_at TIMESTAMP(6) NULL,
    revoked_at TIMESTAMP(6) NULL,
    revoke_reason VARCHAR(255) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_auth_session_token_hash (refresh_token_hash),
    KEY idx_auth_session_user_status (user_id, status),
    KEY idx_auth_session_expiry (status, expires_at),
    CONSTRAINT fk_auth_session_user FOREIGN KEY (user_id) REFERENCES app_user (id),
    CONSTRAINT chk_auth_session_status CHECK (status IN ('ACTIVE', 'ROTATED', 'REVOKED', 'EXPIRED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE permission (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code VARCHAR(128) NOT NULL,
    description VARCHAR(255) NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_permission_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Tenant membership and RBAC.
CREATE TABLE department (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    parent_department_id BIGINT UNSIGNED NULL,
    name VARCHAR(255) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_department_tenant_id (tenant_id, id),
    UNIQUE KEY uq_department_name (tenant_id, name),
    KEY idx_department_parent (tenant_id, parent_department_id),
    CONSTRAINT fk_department_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_department_parent FOREIGN KEY (tenant_id, parent_department_id)
        REFERENCES department (tenant_id, id),
    CONSTRAINT chk_department_status CHECK (status IN ('ACTIVE', 'DISABLED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `role` (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    code VARCHAR(64) NOT NULL,
    name VARCHAR(255) NOT NULL,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_role_tenant_id (tenant_id, id),
    UNIQUE KEY uq_role_tenant_code (tenant_id, code),
    CONSTRAINT fk_role_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE tenant_user (
    tenant_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NULL,
    default_role_id BIGINT UNSIGNED NULL,
    member_status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    joined_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    removed_at TIMESTAMP(6) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, user_id),
    KEY idx_tenant_user_status (tenant_id, member_status),
    KEY idx_tenant_user_department (tenant_id, department_id),
    CONSTRAINT fk_tenant_user_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_tenant_user_user FOREIGN KEY (user_id) REFERENCES app_user (id),
    CONSTRAINT fk_tenant_user_department FOREIGN KEY (tenant_id, department_id)
        REFERENCES department (tenant_id, id),
    CONSTRAINT fk_tenant_user_default_role FOREIGN KEY (tenant_id, default_role_id)
        REFERENCES `role` (tenant_id, id),
    CONSTRAINT chk_tenant_user_status CHECK (member_status IN ('INVITED', 'ACTIVE', 'SUSPENDED', 'REMOVED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE user_role (
    tenant_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    role_id BIGINT UNSIGNED NOT NULL,
    assigned_by BIGINT UNSIGNED NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, user_id, role_id),
    KEY idx_user_role_role (tenant_id, role_id),
    CONSTRAINT fk_user_role_member FOREIGN KEY (tenant_id, user_id)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT fk_user_role_role FOREIGN KEY (tenant_id, role_id)
        REFERENCES `role` (tenant_id, id),
    CONSTRAINT fk_user_role_assigned_by FOREIGN KEY (tenant_id, assigned_by)
        REFERENCES tenant_user (tenant_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE role_permission (
    tenant_id BIGINT UNSIGNED NOT NULL,
    role_id BIGINT UNSIGNED NOT NULL,
    permission_id BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, role_id, permission_id),
    CONSTRAINT fk_role_permission_role FOREIGN KEY (tenant_id, role_id)
        REFERENCES `role` (tenant_id, id),
    CONSTRAINT fk_role_permission_permission FOREIGN KEY (permission_id)
        REFERENCES permission (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Knowledge-base authorization and document metadata.
CREATE TABLE knowledge_base (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    owner_user_id BIGINT UNSIGNED NULL,
    name VARCHAR(255) NOT NULL,
    description VARCHAR(2000) NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    default_visibility VARCHAR(16) NOT NULL DEFAULT 'PRIVATE',
    embedding_model_version VARCHAR(128) NULL,
    reranker_model_version VARCHAR(128) NULL,
    index_version VARCHAR(128) NULL,
    created_by BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    deleted_at TIMESTAMP(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_kb_tenant_id (tenant_id, id),
    UNIQUE KEY uq_kb_tenant_name (tenant_id, name),
    KEY idx_kb_tenant_status (tenant_id, status),
    CONSTRAINT fk_kb_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_kb_owner FOREIGN KEY (tenant_id, owner_user_id)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT fk_kb_created_by FOREIGN KEY (tenant_id, created_by)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT chk_kb_status CHECK (status IN ('ACTIVE', 'INDEXING', 'DELETING', 'DELETED', 'DISABLED')),
    CONSTRAINT chk_kb_visibility CHECK (default_visibility IN ('PRIVATE', 'DEPARTMENT', 'TENANT'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE knowledge_base_acl (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    knowledge_base_id BIGINT UNSIGNED NOT NULL,
    scope_type VARCHAR(16) NOT NULL,
    principal_user_id BIGINT UNSIGNED NULL,
    principal_department_id BIGINT UNSIGNED NULL,
    created_by BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_kb_acl_scope (
        tenant_id, knowledge_base_id, scope_type, principal_user_id, principal_department_id
    ),
    KEY idx_kb_acl_lookup (tenant_id, knowledge_base_id, scope_type),
    CONSTRAINT fk_kb_acl_kb FOREIGN KEY (tenant_id, knowledge_base_id)
        REFERENCES knowledge_base (tenant_id, id),
    CONSTRAINT fk_kb_acl_user FOREIGN KEY (tenant_id, principal_user_id)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT fk_kb_acl_department FOREIGN KEY (tenant_id, principal_department_id)
        REFERENCES department (tenant_id, id),
    CONSTRAINT fk_kb_acl_created_by FOREIGN KEY (tenant_id, created_by)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT chk_kb_acl_scope CHECK (
        (scope_type = 'TENANT' AND principal_user_id IS NULL AND principal_department_id IS NULL)
        OR (scope_type = 'USER' AND principal_user_id IS NOT NULL AND principal_department_id IS NULL)
        OR (scope_type = 'DEPARTMENT' AND principal_user_id IS NULL AND principal_department_id IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE document (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    knowledge_base_id BIGINT UNSIGNED NOT NULL,
    owner_user_id BIGINT UNSIGNED NULL,
    title VARCHAR(512) NOT NULL,
    sensitivity_level VARCHAR(16) NOT NULL DEFAULT 'INTERNAL',
    status VARCHAR(16) NOT NULL DEFAULT 'PROCESSING',
    current_version_no INT UNSIGNED NOT NULL DEFAULT 0,
    created_by BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    deleted_at TIMESTAMP(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_document_tenant_id (tenant_id, id),
    UNIQUE KEY uq_document_tenant_kb_id (tenant_id, knowledge_base_id, id),
    KEY idx_document_kb_status (tenant_id, knowledge_base_id, status),
    CONSTRAINT fk_document_kb FOREIGN KEY (tenant_id, knowledge_base_id)
        REFERENCES knowledge_base (tenant_id, id),
    CONSTRAINT fk_document_owner FOREIGN KEY (tenant_id, owner_user_id)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT fk_document_created_by FOREIGN KEY (tenant_id, created_by)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT chk_document_sensitivity CHECK (sensitivity_level IN ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED')),
    CONSTRAINT chk_document_status CHECK (status IN ('PROCESSING', 'ACTIVE', 'FAILED', 'DELETING', 'DELETED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE document_version (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    knowledge_base_id BIGINT UNSIGNED NOT NULL,
    document_id BIGINT UNSIGNED NOT NULL,
    version_no INT UNSIGNED NOT NULL,
    object_key VARCHAR(1024) NOT NULL,
    object_key_sha256 BINARY(32) NOT NULL,
    original_filename VARCHAR(512) NOT NULL,
    mime_type VARCHAR(128) NOT NULL,
    file_size_bytes BIGINT UNSIGNED NOT NULL,
    content_sha256 BINARY(32) NOT NULL,
    parser_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    index_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    embedding_model_version VARCHAR(128) NULL,
    index_version VARCHAR(128) NULL,
    created_by BIGINT UNSIGNED NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    deleted_at TIMESTAMP(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_document_version_tenant_id (tenant_id, id),
    UNIQUE KEY uq_document_version_no (tenant_id, document_id, version_no),
    UNIQUE KEY uq_document_version_object_key (tenant_id, object_key_sha256),
    UNIQUE KEY uq_document_version_scope_id (tenant_id, knowledge_base_id, document_id, id),
    KEY idx_document_version_status (tenant_id, document_id, index_status),
    CONSTRAINT fk_document_version_document FOREIGN KEY (tenant_id, knowledge_base_id, document_id)
        REFERENCES document (tenant_id, knowledge_base_id, id),
    CONSTRAINT fk_document_version_created_by FOREIGN KEY (tenant_id, created_by)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT chk_document_version_size CHECK (file_size_bytes > 0),
    CONSTRAINT chk_document_version_parser_status CHECK (parser_status IN ('PENDING', 'PROCESSING', 'READY', 'FAILED')),
    CONSTRAINT chk_document_version_index_status CHECK (index_status IN ('PENDING', 'PROCESSING', 'READY', 'FAILED', 'DELETING', 'DELETED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Persistent worker state. Java is the only writer of task status.
CREATE TABLE task (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    task_type VARCHAR(32) NOT NULL,
    knowledge_base_id BIGINT UNSIGNED NULL,
    document_id BIGINT UNSIGNED NULL,
    document_version_id BIGINT UNSIGNED NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    request_id VARCHAR(128) NOT NULL,
    created_by BIGINT UNSIGNED NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    progress_percent TINYINT UNSIGNED NOT NULL DEFAULT 0,
    retry_count INT UNSIGNED NOT NULL DEFAULT 0,
    max_retries INT UNSIGNED NOT NULL DEFAULT 3,
    next_retry_at TIMESTAMP(6) NULL,
    lease_owner VARCHAR(128) NULL,
    lease_until TIMESTAMP(6) NULL,
    last_heartbeat_at TIMESTAMP(6) NULL,
    error_code VARCHAR(64) NULL,
    error_message VARCHAR(1000) NULL,
    state_version BIGINT UNSIGNED NOT NULL DEFAULT 0,
    started_at TIMESTAMP(6) NULL,
    completed_at TIMESTAMP(6) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uq_task_tenant_id (tenant_id, id),
    UNIQUE KEY uq_task_idempotency (tenant_id, task_type, idempotency_key),
    KEY idx_task_poll (tenant_id, status, next_retry_at, lease_until),
    KEY idx_task_request (tenant_id, request_id),
    CONSTRAINT fk_task_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_task_created_by FOREIGN KEY (tenant_id, created_by)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT fk_task_knowledge_base FOREIGN KEY (tenant_id, knowledge_base_id)
        REFERENCES knowledge_base (tenant_id, id),
    CONSTRAINT fk_task_document FOREIGN KEY (tenant_id, knowledge_base_id, document_id)
        REFERENCES document (tenant_id, knowledge_base_id, id),
    CONSTRAINT fk_task_document_version FOREIGN KEY (tenant_id, knowledge_base_id, document_id, document_version_id)
        REFERENCES document_version (tenant_id, knowledge_base_id, document_id, id),
    CONSTRAINT chk_task_type CHECK (task_type IN ('DOCUMENT_INGEST', 'DOCUMENT_REINDEX', 'DOCUMENT_DELETE', 'CHAT')),
    CONSTRAINT chk_task_status CHECK (status IN ('PENDING', 'PROCESSING', 'INDEXING', 'RETRYING', 'SUCCESS', 'FAILED', 'CANCELLED')),
    CONSTRAINT chk_task_progress CHECK (progress_percent <= 100),
    CONSTRAINT chk_task_resource_scope CHECK (
        (task_type IN ('DOCUMENT_INGEST', 'DOCUMENT_REINDEX')
            AND knowledge_base_id IS NOT NULL AND document_id IS NOT NULL AND document_version_id IS NOT NULL)
        OR (task_type = 'DOCUMENT_DELETE'
            AND knowledge_base_id IS NOT NULL AND document_id IS NOT NULL)
        OR (task_type = 'CHAT'
            AND knowledge_base_id IS NULL AND document_id IS NULL AND document_version_id IS NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE chat_log (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    user_id BIGINT UNSIGNED NOT NULL,
    request_id VARCHAR(128) NOT NULL,
    question_ciphertext LONGTEXT NOT NULL,
    answer_ciphertext LONGTEXT NULL,
    citations_json JSON NULL,
    knowledge_base_ids_json JSON NULL,
    model_name VARCHAR(128) NULL,
    model_version VARCHAR(128) NULL,
    embedding_model_version VARCHAR(128) NULL,
    reranker_model_version VARCHAR(128) NULL,
    refusal_reason VARCHAR(255) NULL,
    retention_until TIMESTAMP(6) NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    deleted_at TIMESTAMP(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_chat_log_tenant_id (tenant_id, id),
    UNIQUE KEY uq_chat_log_request (tenant_id, request_id),
    KEY idx_chat_log_user_time (tenant_id, user_id, created_at),
    CONSTRAINT fk_chat_log_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_chat_log_user FOREIGN KEY (tenant_id, user_id)
        REFERENCES tenant_user (tenant_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Append-only by application policy; ordinary users must not update or delete it.
CREATE TABLE audit_log (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id BIGINT UNSIGNED NOT NULL,
    actor_type VARCHAR(16) NOT NULL,
    actor_user_id BIGINT UNSIGNED NULL,
    action VARCHAR(64) NOT NULL,
    resource_type VARCHAR(64) NULL,
    resource_id BIGINT UNSIGNED NULL,
    result VARCHAR(16) NOT NULL,
    request_id VARCHAR(128) NOT NULL,
    source_ip VARBINARY(16) NULL,
    metadata_json JSON NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    KEY idx_audit_tenant_time (tenant_id, created_at),
    KEY idx_audit_tenant_action (tenant_id, action, created_at),
    KEY idx_audit_request (tenant_id, request_id),
    CONSTRAINT fk_audit_tenant FOREIGN KEY (tenant_id) REFERENCES tenant (id),
    CONSTRAINT fk_audit_actor FOREIGN KEY (tenant_id, actor_user_id)
        REFERENCES tenant_user (tenant_id, user_id),
    CONSTRAINT chk_audit_actor CHECK (
        (actor_type IN ('USER', 'ADMIN') AND actor_user_id IS NOT NULL)
        OR (actor_type IN ('SYSTEM', 'WORKER') AND actor_user_id IS NULL)
    ),
    CONSTRAINT chk_audit_result CHECK (result IN ('SUCCESS', 'FAILURE', 'DENIED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO permission (code, description) VALUES
    ('tenant:read', 'Read current tenant metadata'),
    ('tenant:manage', 'Manage tenant settings and members'),
    ('kb:read', 'Read authorized knowledge bases'),
    ('kb:manage', 'Create, update, and delete knowledge bases'),
    ('document:read', 'Read authorized document metadata'),
    ('document:write', 'Upload, reindex, and delete documents'),
    ('task:read', 'Read authorized task status'),
    ('chat:use', 'Use authorized knowledge bases for chat'),
    ('audit:read', 'Read tenant audit records');
