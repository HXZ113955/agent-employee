package com.agentemployee.javaapi.task.service;

import com.agentemployee.javaapi.auth.service.JwtUtil;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.task.model.TaskEvent;
import com.agentemployee.javaapi.task.model.TaskEvent.Status;
import com.agentemployee.javaapi.task.repository.TaskRepository;
import io.jsonwebtoken.JwtException;
import org.springframework.stereotype.Service;
import java.util.*;

/** Validates identity and applies events under the repository's atomic task lock. */
@Service
public class TaskCallbackService {
    private final JwtUtil tokens;
    private final TaskRepository tasks;
    public TaskCallbackService(JwtUtil tokens, TaskRepository tasks) { this.tokens = tokens; this.tasks = tasks; }

    public void register(long id, long tenantId, long userId, UUID requestId) {
        if (id <= 0 || tenantId <= 0 || userId <= 0 || requestId == null)
            throw new IllegalArgumentException("Invalid task context");
        tasks.register(id, tenantId, userId, requestId);
    }

    public void receive(String authorization, String requestId, String tenantHeader,
                        String userHeader, TaskEvent event) {
        tasks.locked(event.taskId(), task -> {
            try {
                if (authorization == null || !authorization.startsWith("Bearer "))
                    throw new JwtException("Missing callback identity");
                tokens.parseCallbackToken(authorization.substring(7), task.requestId.toString(),
                        task.tenantId, task.userId);
                if (!task.requestId.toString().equals(requestId) || !task.requestId.equals(event.requestId())
                        || (tenantHeader != null && !tenantHeader.equals(Long.toString(task.tenantId)))
                        || (userHeader != null && !userHeader.equals(Long.toString(task.userId))))
                    throw new JwtException("Callback context mismatch");
            } catch (JwtException | IllegalArgumentException ex) {
                throw new ApiException(ErrorCode.AUTHENTICATION_FAILED);
            }
            TaskEvent existing = task.events.get(event.eventId());
            if (existing != null) {
                if (!existing.equals(event)) throw new ApiException(ErrorCode.STATE_CONFLICT);
                return;
            }
            if (event.sequence() != task.sequence + 1L
                    || !allowed(task.status, event.status())
                    || (event.status() == Status.SUCCESS && event.progress() != 100))
                throw new ApiException(ErrorCode.STATE_CONFLICT);
            task.events.put(event.eventId(), event);
            task.status = event.status();
            task.sequence = event.sequence();
            task.progress = event.progress();
        });
    }

    private boolean allowed(Status from, Status to) {
        return switch (from) {
            case PENDING -> Set.of(Status.PROCESSING, Status.FAILED, Status.CANCELLED).contains(to);
            case PROCESSING -> Set.of(Status.INDEXING, Status.RETRYING, Status.FAILED, Status.CANCELLED).contains(to);
            case INDEXING -> Set.of(Status.SUCCESS, Status.RETRYING, Status.FAILED, Status.CANCELLED).contains(to);
            case RETRYING -> Set.of(Status.PROCESSING, Status.FAILED, Status.CANCELLED).contains(to);
            case SUCCESS, FAILED, CANCELLED -> false;
        };
    }

}
