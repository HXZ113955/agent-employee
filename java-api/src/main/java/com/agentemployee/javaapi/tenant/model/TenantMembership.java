package com.agentemployee.javaapi.tenant.model;

import java.util.Set;

/** Tenant membership resolved by Java before a request reaches a tenant-owned service. */
public record TenantMembership(
        long tenantId,
        long userId,
        Long departmentId,
        Status status,
        Set<String> permissions) {

    public enum Status {
        INVITED,
        ACTIVE,
        SUSPENDED,
        REMOVED
    }

    public boolean isActive() {
        return status == Status.ACTIVE;
    }
}
