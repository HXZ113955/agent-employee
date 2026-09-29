package com.agentemployee.javaapi.knowledgebase.model;

/** Knowledge-base metadata owned by Java. */
public record KnowledgeBase(
        long id,
        long tenantId,
        long ownerUserId,
        String name,
        String description,
        String status,
        Visibility defaultVisibility) {

    public enum Visibility {
        PRIVATE,
        DEPARTMENT,
        TENANT
    }
}
