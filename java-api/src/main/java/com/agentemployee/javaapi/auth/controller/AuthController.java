package com.agentemployee.javaapi.auth.controller;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.agentemployee.javaapi.auth.model.AuthRequests;
import com.agentemployee.javaapi.auth.model.AuthTokenResponse;
import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.auth.service.AuthenticationService;
import com.agentemployee.javaapi.auth.service.SmsCodeService;
import com.agentemployee.javaapi.common.ApiResponse;
import com.agentemployee.javaapi.common.config.RequestIdFilter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Public authentication API. Tenant selection is deliberately outside this foundation scope. */
@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final AuthenticationService authenticationService;
    private final SmsCodeService smsCodeService;

    public AuthController(AuthenticationService authenticationService, SmsCodeService smsCodeService) {
        this.authenticationService = authenticationService;
        this.smsCodeService = smsCodeService;
    }

    @PostMapping("/login")
    public ApiResponse<AuthTokenResponse> login(
            @Valid @RequestBody AuthRequests.PasswordLoginRequest request,
            HttpServletRequest httpRequest) {
        return ApiResponse.success(requestId(httpRequest),
                authenticationService.loginWithPassword(
                        request.identifier(), request.password(), request.tenantId()));
    }

    @PostMapping("/sms/send")
    public ApiResponse<SmsSendResponse> sendSmsCode(
            @Valid @RequestBody AuthRequests.SmsSendRequest request,
            HttpServletRequest httpRequest) {
        SmsCodeService.SendResult result = smsCodeService.send(request.phone());
        return ApiResponse.success(requestId(httpRequest), new SmsSendResponse(true, result.cooldownSeconds()));
    }

    @PostMapping("/sms/login")
    public ApiResponse<AuthTokenResponse> loginWithSms(
            @Valid @RequestBody AuthRequests.SmsLoginRequest request,
            HttpServletRequest httpRequest) {
        return ApiResponse.success(requestId(httpRequest),
                authenticationService.loginWithSms(request.phone(), request.code(), request.tenantId()));
    }

    @PostMapping("/refresh")
    public ApiResponse<AuthTokenResponse> refresh(
            @Valid @RequestBody AuthRequests.RefreshRequest request,
            HttpServletRequest httpRequest) {
        return ApiResponse.success(requestId(httpRequest), authenticationService.refresh(request.refreshToken()));
    }

    @PostMapping("/logout")
    public ResponseEntity<Void> logout(@AuthenticationPrincipal JwtPrincipal principal) {
        authenticationService.logout(principal);
        return ResponseEntity.noContent().build();
    }

    private String requestId(HttpServletRequest request) {
        Object requestId = request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE);
        return requestId == null ? "unknown" : requestId.toString();
    }

    public record SmsSendResponse(
            boolean accepted,
            @JsonProperty("cooldown_seconds")
            long cooldownSeconds) {
    }
}
