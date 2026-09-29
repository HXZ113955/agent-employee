package com.agentemployee.javaapi.tenant.service;

import com.agentemployee.javaapi.tenant.model.Tenant;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Development adapter for tenant membership and permission resolution.
 * The MySQL tenant_user/user_role/role_permission adapter must replace this store
 * before multi-instance deployment.
 */
@Service
public class TenantMembershipStore {

    public static final long DEFAULT_TENANT_ID = 1L;
    private static final Set<String> DEFAULT_PERMISSIONS = Set.of(
            "tenant:read", "tenant:manage", "kb:read", "kb:manage");

    private final Map<Long, Tenant> tenants = new ConcurrentHashMap<>();
    private final Map<String, TenantMembership> memberships = new ConcurrentHashMap<>();

    public TenantMembershipStore() {
        tenants.put(DEFAULT_TENANT_ID, new Tenant(DEFAULT_TENANT_ID, "Local development tenant", "ACTIVE"));
    }

    public Tenant registerTenant(long tenantId, String name) {
        if (tenantId <= 0 || name == null || name.isBlank()) {
            throw new IllegalArgumentException("tenant id and name are required");
        }
        Tenant tenant = new Tenant(tenantId, name.trim(), "ACTIVE");
        Tenant existing = tenants.putIfAbsent(tenantId, tenant);
        return existing == null ? tenant : existing;
    }

    public TenantMembership addMembership(
            long tenantId,
            long userId,
            Long departmentId,
            TenantMembership.Status status,
            Set<String> permissions) {
        requireTenant(tenantId);
        if (userId <= 0 || departmentId != null && departmentId <= 0 || status == null) {
            throw new IllegalArgumentException("membership identifiers and status are required");
        }
        TenantMembership membership = new TenantMembership(
                tenantId, userId, departmentId, status,
                permissions == null ? Set.of() : Set.copyOf(permissions));
        memberships.put(key(tenantId, userId), membership);
        return membership;
    }

    public TenantMembership ensureDefaultMembership(long userId) {
        TenantMembership existing = memberships.get(key(DEFAULT_TENANT_ID, userId));
        if (existing != null) {
            return existing;
        }
        return addMembership(DEFAULT_TENANT_ID, userId, null, TenantMembership.Status.ACTIVE, DEFAULT_PERMISSIONS);
    }

    public Optional<Tenant> findTenant(long tenantId) {
        return Optional.ofNullable(tenants.get(tenantId));
    }

    public Optional<TenantMembership> findActive(long tenantId, long userId) {
        TenantMembership membership = memberships.get(key(tenantId, userId));
        return membership != null && membership.isActive() ? Optional.of(membership) : Optional.empty();
    }

    public List<TenantMembership> listActiveForUser(long userId) {
        return memberships.values().stream()
                .filter(membership -> membership.userId() == userId && membership.isActive())
                .toList();
    }

    public TenantMembership resolveForUser(long userId, Long requestedTenantId) {
        List<TenantMembership> active = new ArrayList<>(listActiveForUser(userId));
        if (active.isEmpty()) {
            active.add(ensureDefaultMembership(userId));
        }
        if (requestedTenantId != null) {
            return active.stream()
                    .filter(membership -> membership.tenantId() == requestedTenantId)
                    .findFirst()
                    .orElseThrow(() -> new IllegalArgumentException("user is not an active member of the tenant"));
        }
        if (active.size() != 1) {
            throw new IllegalArgumentException("tenant_id is required when the user belongs to multiple tenants");
        }
        return active.getFirst();
    }

    public Set<String> permissions(long tenantId, long userId) {
        return findActive(tenantId, userId).map(TenantMembership::permissions).orElse(Set.of());
    }

    public boolean hasActiveDepartment(long tenantId, long departmentId) {
        return departmentId > 0 && memberships.values().stream()
                .anyMatch(membership -> membership.tenantId() == tenantId
                        && membership.departmentId() != null
                        && membership.departmentId() == departmentId
                        && membership.isActive());
    }

    private Tenant requireTenant(long tenantId) {
        return findTenant(tenantId).orElseThrow(() -> new IllegalArgumentException("tenant does not exist"));
    }

    private String key(long tenantId, long userId) {
        return tenantId + ":" + userId;
    }
}
