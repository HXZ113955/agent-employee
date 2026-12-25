package com.agentemployee.javaapi.knowledgebase.controller;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.ApiResponse;
import com.agentemployee.javaapi.common.config.RequestIdFilter;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBase;
import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBaseAclEntry;
import com.agentemployee.javaapi.knowledgebase.service.KnowledgeBaseService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

/** Public knowledge-base metadata and ACL API. */
@RestController
@RequestMapping("/api/v1/kb")
public class KnowledgeBaseController {

    private final KnowledgeBaseService knowledgeBaseService;

    public KnowledgeBaseController(KnowledgeBaseService knowledgeBaseService) {
        this.knowledgeBaseService = knowledgeBaseService;
    }

    @GetMapping
    public ApiResponse<PageResponse<KnowledgeBase>> list(
            @AuthenticationPrincipal JwtPrincipal principal,
            @RequestParam(required = false) String cursor,
            @RequestParam(defaultValue = "20") int limit,
        HttpServletRequest request) {
        if (limit < 1 || limit > 100) {
            throw new ApiException(ErrorCode.BAD_REQUEST, "limit must be between 1 and 100");
        }
        List<KnowledgeBase> items = knowledgeBaseService.list(principal);
        return ApiResponse.success(requestId(request), new PageResponse<>(items, null));
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<KnowledgeBase> create(
            @AuthenticationPrincipal JwtPrincipal principal,
            @Valid @RequestBody CreateKnowledgeBaseRequest body,
            HttpServletRequest request) {
        KnowledgeBase knowledgeBase = knowledgeBaseService.create(
                principal, body.name(), body.description(), body.defaultVisibility());
        return ApiResponse.success(requestId(request), knowledgeBase);
    }

    @GetMapping("/{knowledgeBaseId}/acl")
    public ApiResponse<List<KnowledgeBaseAclEntry>> listAcl(
            @AuthenticationPrincipal JwtPrincipal principal,
            @Positive @PathVariable long knowledgeBaseId,
            HttpServletRequest request) {
        return ApiResponse.success(requestId(request), knowledgeBaseService.listAcl(principal, knowledgeBaseId));
    }

    @PostMapping("/{knowledgeBaseId}/acl")
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<KnowledgeBaseAclEntry> grantAcl(
            @AuthenticationPrincipal JwtPrincipal principal,
            @Positive @PathVariable long knowledgeBaseId,
            @Valid @RequestBody GrantAclRequest body,
            HttpServletRequest request) {
        KnowledgeBaseAclEntry entry = knowledgeBaseService.grant(
                principal, knowledgeBaseId, body.scopeType(), body.principalUserId(), body.principalDepartmentId());
        return ApiResponse.success(requestId(request), entry);
    }

    private String requestId(HttpServletRequest request) {
        Object requestId = request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE);
        return requestId == null ? "unknown" : requestId.toString();
    }

    public record PageResponse<T>(List<T> items, String nextCursor) {
    }

    public record CreateKnowledgeBaseRequest(
            @NotBlank @Size(max = 255) String name,
            @Size(max = 2000) String description,
            @JsonProperty("default_visibility") KnowledgeBase.Visibility defaultVisibility) {
    }

    public record GrantAclRequest(
            @NotNull @JsonProperty("scope_type") KnowledgeBaseAclEntry.ScopeType scopeType,
            @Positive @JsonProperty("principal_user_id") Long principalUserId,
            @Positive @JsonProperty("principal_department_id") Long principalDepartmentId) {
    }
}
