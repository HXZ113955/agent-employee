package com.agentemployee.javaapi.tenant.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.tenant.model.Tenant;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import org.springframework.stereotype.Service;

/** Resolves and rechecks tenant membership at every tenant-owned API boundary. */
@Service
public class TenantAuthorizationService {

    private final TenantMembershipStore membershipStore;

    public TenantAuthorizationService(TenantMembershipStore membershipStore) {
        this.membershipStore = membershipStore;
    }

    public TenantMembership requireMembership(JwtPrincipal principal) {
        if (principal == null || principal.tenantId() == null) {
            throw new ApiException(ErrorCode.FORBIDDEN, "A tenant-bound access token is required.");
        }
        return membershipStore.findActive(principal.tenantId(), principal.userId())
                .orElseThrow(() -> new ApiException(
                        ErrorCode.FORBIDDEN, "The user is not an active member of this tenant."));
    }

    public TenantMembership requirePermission(JwtPrincipal principal, String permission) {
        TenantMembership membership = requireMembership(principal);
        if (!membership.permissions().contains(permission)) {
            throw new ApiException(ErrorCode.FORBIDDEN, "The user lacks permission: " + permission);
        }
        return membership;
    }

    public Tenant requireTenant(JwtPrincipal principal) {
        TenantMembership membership = requireMembership(principal);
        return membershipStore.findTenant(membership.tenantId())
                .orElseThrow(() -> new ApiException(ErrorCode.NOT_FOUND, "The tenant was not found."));
    }

    public TenantMembershipStore store() {
        return membershipStore;
    }
}
