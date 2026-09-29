package com.agentemployee.javaapi.knowledgebase.service;

import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBase;
import com.agentemployee.javaapi.knowledgebase.model.KnowledgeBaseAclEntry;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Development adapter for knowledge-base metadata and ACLs.
 * Every lookup is scoped by tenant before ACL evaluation.
 */
@Service
public class KnowledgeBaseStore {

    private final AtomicLong knowledgeBaseSequence = new AtomicLong(1000);
    private final AtomicLong aclSequence = new AtomicLong(5000);
    private final Map<String, KnowledgeBase> knowledgeBases = new ConcurrentHashMap<>();
    private final Map<Long, KnowledgeBaseAclEntry> aclEntries = new ConcurrentHashMap<>();

    public KnowledgeBase create(
            long tenantId,
            long ownerUserId,
            String name,
            String description,
            KnowledgeBase.Visibility defaultVisibility) {
        if (tenantId <= 0 || ownerUserId <= 0 || name == null || name.isBlank() || defaultVisibility == null) {
            throw new IllegalArgumentException("tenant, owner, name and visibility are required");
        }
        String normalizedName = name.trim();
        String key = key(tenantId, normalizedName);
        if (knowledgeBases.containsKey(key)) {
            throw new IllegalStateException("knowledge base name already exists in tenant");
        }
        KnowledgeBase knowledgeBase = new KnowledgeBase(
                knowledgeBaseSequence.incrementAndGet(), tenantId, ownerUserId,
                normalizedName, description == null ? null : description.trim(),
                "ACTIVE", defaultVisibility);
        knowledgeBases.put(key, knowledgeBase);
        return knowledgeBase;
    }

    public List<KnowledgeBase> findAccessible(
            long tenantId,
            long userId,
            Long departmentId) {
        return knowledgeBases.values().stream()
                .filter(knowledgeBase -> knowledgeBase.tenantId() == tenantId)
                .filter(knowledgeBase -> "ACTIVE".equals(knowledgeBase.status()))
                .filter(knowledgeBase -> isAccessible(knowledgeBase, tenantId, userId, departmentId))
                .sorted(java.util.Comparator.comparingLong(KnowledgeBase::id))
                .toList();
    }

    public KnowledgeBaseAclEntry grant(
            long tenantId,
            long knowledgeBaseId,
            KnowledgeBaseAclEntry.ScopeType scopeType,
            Long principalUserId,
            Long principalDepartmentId,
            long createdBy) {
        validateGrant(scopeType, principalUserId, principalDepartmentId);
        KnowledgeBase knowledgeBase = findByTenantAndId(tenantId, knowledgeBaseId);
        String uniqueKey = aclKey(tenantId, knowledgeBaseId, scopeType, principalUserId, principalDepartmentId);
        if (aclEntries.values().stream().anyMatch(entry -> uniqueKey.equals(aclKey(
                entry.tenantId(), entry.knowledgeBaseId(), entry.scopeType(),
                entry.principalUserId(), entry.principalDepartmentId())))) {
            throw new IllegalStateException("knowledge base ACL grant already exists");
        }
        KnowledgeBaseAclEntry entry = new KnowledgeBaseAclEntry(
                aclSequence.incrementAndGet(), tenantId, knowledgeBase.id(), scopeType,
                principalUserId, principalDepartmentId, createdBy);
        aclEntries.put(entry.id(), entry);
        return entry;
    }

    public List<KnowledgeBaseAclEntry> listAcl(long tenantId, long knowledgeBaseId) {
        findByTenantAndId(tenantId, knowledgeBaseId);
        return aclEntries.values().stream()
                .filter(entry -> entry.tenantId() == tenantId && entry.knowledgeBaseId() == knowledgeBaseId)
                .sorted(java.util.Comparator.comparingLong(KnowledgeBaseAclEntry::id))
                .toList();
    }

    private boolean isAccessible(KnowledgeBase knowledgeBase, long tenantId, long userId, Long departmentId) {
        if (knowledgeBase.ownerUserId() == userId) {
            return true;
        }
        if (switchVisibility(knowledgeBase.defaultVisibility(), tenantId, userId, departmentId)) {
            return true;
        }
        return aclEntries.values().stream()
                .filter(entry -> entry.tenantId() == tenantId && entry.knowledgeBaseId() == knowledgeBase.id())
                .anyMatch(entry -> switch (entry.scopeType()) {
                    case TENANT -> true;
                    case USER -> entry.principalUserId() != null && entry.principalUserId() == userId;
                    case DEPARTMENT -> departmentId != null
                            && entry.principalDepartmentId() != null
                            && entry.principalDepartmentId().equals(departmentId);
                });
    }

    private boolean switchVisibility(
            KnowledgeBase.Visibility visibility,
            long tenantId,
            long userId,
            Long departmentId) {
        return switch (visibility) {
            case TENANT -> true;
            case DEPARTMENT -> false;
            case PRIVATE -> false;
        };
    }

    private KnowledgeBase findByTenantAndId(long tenantId, long knowledgeBaseId) {
        return knowledgeBases.values().stream()
                .filter(knowledgeBase -> knowledgeBase.tenantId() == tenantId && knowledgeBase.id() == knowledgeBaseId)
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException("knowledge base does not exist"));
    }

    private void validateGrant(
            KnowledgeBaseAclEntry.ScopeType scopeType,
            Long principalUserId,
            Long principalDepartmentId) {
        if (scopeType == null) {
            throw new IllegalArgumentException("ACL scope type is required");
        }
        boolean user = principalUserId != null;
        boolean department = principalDepartmentId != null;
        if ((principalUserId != null && principalUserId <= 0)
                || (principalDepartmentId != null && principalDepartmentId <= 0)) {
            throw new IllegalArgumentException("ACL principal identifiers must be positive");
        }
        if (scopeType == KnowledgeBaseAclEntry.ScopeType.TENANT && (user || department)
                || scopeType == KnowledgeBaseAclEntry.ScopeType.USER && (!user || department)
                || scopeType == KnowledgeBaseAclEntry.ScopeType.DEPARTMENT && (user || !department)) {
            throw new IllegalArgumentException("ACL principal does not match scope type");
        }
    }

    private String key(long tenantId, String name) {
        return tenantId + ":" + name.toLowerCase(java.util.Locale.ROOT);
    }

    private String aclKey(
            long tenantId,
            long knowledgeBaseId,
            KnowledgeBaseAclEntry.ScopeType scopeType,
            Long principalUserId,
            Long principalDepartmentId) {
        return tenantId + ":" + knowledgeBaseId + ":" + scopeType + ":"
                + principalUserId + ":" + principalDepartmentId;
    }
}
