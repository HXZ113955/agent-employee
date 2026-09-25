package com.agentemployee.javaapi.model;

/** Tenant metadata owned by the Java service. */
public record Tenant(long id, String name, String status) {
}
