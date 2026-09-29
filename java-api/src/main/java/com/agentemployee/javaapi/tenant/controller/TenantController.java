package com.agentemployee.javaapi.tenant.controller;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.ApiResponse;
import com.agentemployee.javaapi.common.config.RequestIdFilter;
import com.agentemployee.javaapi.tenant.model.Tenant;
import com.agentemployee.javaapi.tenant.service.TenantAuthorizationService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Tenant context endpoint. The active tenant comes from the verified access token. */
@RestController
@RequestMapping("/api/v1/tenants")
public class TenantController {

    private final TenantAuthorizationService authorizationService;

    public TenantController(TenantAuthorizationService authorizationService) {
        this.authorizationService = authorizationService;
    }

    @GetMapping("/current")
    public ApiResponse<Tenant> current(
            @AuthenticationPrincipal JwtPrincipal principal,
            HttpServletRequest request) {
        authorizationService.requirePermission(principal, "tenant:read");
        return ApiResponse.success(requestId(request), authorizationService.requireTenant(principal));
    }

    private String requestId(HttpServletRequest request) {
        Object requestId = request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE);
        return requestId == null ? "unknown" : requestId.toString();
    }
}
