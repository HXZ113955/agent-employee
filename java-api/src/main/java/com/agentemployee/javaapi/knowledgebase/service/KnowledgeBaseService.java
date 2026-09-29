package com.agentemployee.javaapi.knowledgebase.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBase;
import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBaseAclEntry;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import com.agentemployee.javaapi.tenant.service.TenantAuthorizationService;
import org.springframework.stereotype.Service;

import java.util.List;

/** Knowledge-base use cases. ACL and tenant checks happen before touching the store. */
@Service
public class KnowledgeBaseService {

    private final KnowledgeBaseStore knowledgeBaseStore;
    private final TenantAuthorizationService authorizationService;

    public KnowledgeBaseService(
            KnowledgeBaseStore knowledgeBaseStore,
            TenantAuthorizationService authorizationService) {
        this.knowledgeBaseStore = knowledgeBaseStore;
        this.authorizationService = authorizationService;
    }

    public List<KnowledgeBase> list(JwtPrincipal principal) {
        TenantMembership membership = authorizationService.requirePermission(principal, "kb:read");
        return knowledgeBaseStore.findAccessible(
                membership.tenantId(), membership.userId(), membership.departmentId());
    }

    public KnowledgeBase create(
            JwtPrincipal principal,
            String name,
            String description,
            KnowledgeBase.Visibility defaultVisibility) {
        TenantMembership membership = authorizationService.requirePermission(principal, "kb:manage");
        try {
            return knowledgeBaseStore.create(
                    membership.tenantId(), membership.userId(), name, description,
                    defaultVisibility == null ? KnowledgeBase.Visibility.PRIVATE : defaultVisibility);
        } catch (IllegalStateException exception) {
            throw new ApiException(ErrorCode.STATE_CONFLICT, exception.getMessage());
        } catch (IllegalArgumentException exception) {
            throw new ApiException(ErrorCode.BAD_REQUEST, exception.getMessage());
        }
    }

    public KnowledgeBaseAclEntry grant(
            JwtPrincipal principal,
            long knowledgeBaseId,
            KnowledgeBaseAclEntry.ScopeType scopeType,
            Long principalUserId,
            Long principalDepartmentId) {
        TenantMembership membership = authorizationService.requirePermission(principal, "kb:manage");
        if (principalUserId != null
                && authorizationService.store().findActive(membership.tenantId(), principalUserId).isEmpty()) {
            throw new ApiException(ErrorCode.BAD_REQUEST, "The ACL user is not an active tenant member.");
        }
        if (principalDepartmentId != null
                && !authorizationService.store().hasActiveDepartment(membership.tenantId(), principalDepartmentId)) {
            throw new ApiException(ErrorCode.BAD_REQUEST, "The ACL department is not an active tenant department.");
        }
        try {
            return knowledgeBaseStore.grant(
                    membership.tenantId(), knowledgeBaseId, scopeType,
                    principalUserId, principalDepartmentId, membership.userId());
        } catch (IllegalStateException exception) {
            throw new ApiException(ErrorCode.STATE_CONFLICT, exception.getMessage());
        } catch (IllegalArgumentException exception) {
            throw new ApiException(ErrorCode.BAD_REQUEST, exception.getMessage());
        }
    }

    public List<KnowledgeBaseAclEntry> listAcl(JwtPrincipal principal, long knowledgeBaseId) {
        TenantMembership membership = authorizationService.requirePermission(principal, "kb:manage");
        try {
            return knowledgeBaseStore.listAcl(membership.tenantId(), knowledgeBaseId);
        } catch (IllegalArgumentException exception) {
            throw new ApiException(ErrorCode.NOT_FOUND, exception.getMessage());
        }
    }
}
