package com.agentemployee.javaapi.task.model;

import java.util.*;

/** Mutable only while the repository holds the task lock/transaction. */
public final class TaskRecord {
    public final long id, tenantId, userId;
    public final UUID requestId;
    public TaskEvent.Status status = TaskEvent.Status.PENDING;
    public int progress;
    public long sequence;
    public final Map<UUID, TaskEvent> events = new HashMap<>();
    public TaskRecord(long id, long tenantId, long userId, UUID requestId) {
        this.id = id; this.tenantId = tenantId; this.userId = userId; this.requestId = requestId;
    }
}
