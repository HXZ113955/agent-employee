package com.agentemployee.javaapi.task.controller;

import com.agentemployee.javaapi.task.model.TaskEvent;
import com.agentemployee.javaapi.task.service.TaskCallbackService;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
public class TaskCallbackController {
    private final TaskCallbackService service;
    public TaskCallbackController(TaskCallbackService service) { this.service = service; }
    @PostMapping("/internal/rag/task-events")
    public ResponseEntity<Void> receive(
            @RequestHeader(value = "Authorization", required = false) String authorization,
            @RequestHeader(value = "X-Request-Id", required = false) String requestId,
            @RequestHeader(value = "X-Tenant-Id", required = false) String tenantId,
            @RequestHeader(value = "X-User-Id", required = false) String userId,
            @Valid @RequestBody TaskEvent event) {
        service.receive(authorization, requestId, tenantId, userId, event);
        return ResponseEntity.noContent().build();
    }
}
