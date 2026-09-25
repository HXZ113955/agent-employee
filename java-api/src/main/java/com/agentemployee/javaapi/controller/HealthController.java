package com.agentemployee.javaapi.controller;

import com.agentemployee.javaapi.config.RequestIdFilter;
import com.agentemployee.javaapi.model.ApiResponse;
import com.agentemployee.javaapi.model.HealthStatus;
import com.agentemployee.javaapi.server.HealthServer;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** HTTP adapter for service health checks. */
@RestController
@RequestMapping("/api/v1/health")
public class HealthController {

    private final HealthServer healthServer;

    public HealthController(HealthServer healthServer) {
        this.healthServer = healthServer;
    }

    @GetMapping
    public ApiResponse<HealthStatus> health(HttpServletRequest request) {
        return ApiResponse.success(requestId(request), healthServer.getStatus());
    }

    private String requestId(HttpServletRequest request) {
        Object requestId = request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE);
        return requestId == null ? "unknown" : requestId.toString();
    }
}
