package com.agentemployee.javaapi.common.health;

import com.agentemployee.javaapi.common.HealthStatus;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/** Business layer for service health information. */
@Service
public class HealthServer {

    private final String serviceName;
    private final String version;

    public HealthServer(
            @Value("${spring.application.name:java-api}") String serviceName,
            @Value("${info.app.version:0.0.1-SNAPSHOT}") String version) {
        this.serviceName = serviceName;
        this.version = version;
    }

    public HealthStatus getStatus() {
        return new HealthStatus("UP", serviceName, version);
    }
}
