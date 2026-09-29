package com.agentemployee.javaapi.knowledgebase.model;

/** One positive ACL grant. Tenant, department and user grants are evaluated by the service. */
public record KnowledgeBaseAclEntry(
        long id,
        long tenantId,
        long knowledgeBaseId,
        ScopeType scopeType,
        Long principalUserId,
        Long principalDepartmentId,
        long createdBy) {

    public enum ScopeType {
        TENANT,
        DEPARTMENT,
        USER
    }
}
