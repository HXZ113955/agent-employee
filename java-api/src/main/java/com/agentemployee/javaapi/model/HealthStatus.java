package com.agentemployee.javaapi.model;

/** Public liveness payload for the Java API service. */
public record HealthStatus(String status, String service, String version) {
}
