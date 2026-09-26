package com.agentemployee.javaapi.common;

/** Public liveness payload for the Java API service. */
public record HealthStatus(String status, String service, String version) {
}
