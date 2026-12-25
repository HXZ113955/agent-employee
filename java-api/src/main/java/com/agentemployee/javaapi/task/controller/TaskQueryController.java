package com.agentemployee.javaapi.task.controller;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.ApiResponse;
import com.agentemployee.javaapi.common.config.RequestIdFilter;
import com.agentemployee.javaapi.task.service.TaskQueryService;
import jakarta.validation.constraints.Positive;
import org.springframework.context.annotation.Profile;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import jakarta.servlet.http.HttpServletRequest;
import java.util.Map;

@RestController @Profile("mysql")
public class TaskQueryController {
    private final TaskQueryService service;
    public TaskQueryController(TaskQueryService service) { this.service=service; }
    @GetMapping("/api/v1/tasks/{taskId}")
    public ApiResponse<Map<String,Object>> get(@AuthenticationPrincipal JwtPrincipal principal,
            @Positive @PathVariable long taskId,HttpServletRequest request) {
        return ApiResponse.success(String.valueOf(request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE)),service.get(principal,taskId));
    }
}
