package com.agentemployee.javaapi.task.repository;

import com.agentemployee.javaapi.task.model.TaskRecord;
import java.util.UUID;
import java.util.function.Consumer;

public interface TaskRepository {
    void register(long id, long tenantId, long userId, UUID requestId);
    void locked(long id, Consumer<TaskRecord> action);
}
