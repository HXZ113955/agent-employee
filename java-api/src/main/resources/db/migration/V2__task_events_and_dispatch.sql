-- Immutable callback event ledger and durable dispatch intent; no JWT or signed URL stored.
ALTER TABLE task
    ADD COLUMN request_sha256 BINARY(32) NULL,
    ADD COLUMN last_event_sequence BIGINT UNSIGNED NOT NULL DEFAULT 0,
    ADD COLUMN dispatch_state VARCHAR(16) NOT NULL DEFAULT 'NONE',
    ADD COLUMN dispatch_owner VARCHAR(36) NULL,
    ADD COLUMN dispatch_lease_until TIMESTAMP(6) NULL,
    ADD COLUMN dispatch_next_at TIMESTAMP(6) NULL,
    ADD COLUMN dispatch_attempts INT UNSIGNED NOT NULL DEFAULT 0,
    ADD CONSTRAINT chk_task_dispatch_state CHECK (dispatch_state IN ('NONE','PENDING','SENDING','SENT')),
    ADD KEY idx_task_dispatch (dispatch_state, dispatch_next_at, dispatch_lease_until);

CREATE TABLE task_event (
    tenant_id BIGINT UNSIGNED NOT NULL,
    task_id BIGINT UNSIGNED NOT NULL,
    event_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    sequence BIGINT UNSIGNED NOT NULL,
    event_json JSON NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, task_id, event_id),
    UNIQUE KEY uq_task_event_sequence (tenant_id, task_id, sequence),
    CONSTRAINT fk_task_event_task FOREIGN KEY (tenant_id, task_id) REFERENCES task (tenant_id, id),
    CONSTRAINT chk_task_event_sequence CHECK (sequence > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
