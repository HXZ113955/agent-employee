package com.agentemployee.javaapi.task.repository;

import com.agentemployee.javaapi.task.model.TaskRecord;
import com.agentemployee.javaapi.common.exception.*;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Repository;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Consumer;

@Repository @Profile("!mysql")
public class InMemoryTaskRepository implements TaskRepository {
    private final Map<Long, TaskRecord> tasks = new ConcurrentHashMap<>();
    public void register(long id, long tenantId, long userId, UUID requestId) {
        if (tasks.putIfAbsent(id, new TaskRecord(id, tenantId, userId, requestId)) != null)
            throw new ApiException(ErrorCode.STATE_CONFLICT);
    }
    public void locked(long id, Consumer<TaskRecord> action) {
        TaskRecord task = tasks.get(id);
        if (task == null) throw new ApiException(ErrorCode.AUTHENTICATION_FAILED);
        synchronized (task) { action.accept(task); }
    }
}
