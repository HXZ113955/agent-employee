package com.agentemployee.javaapi.auth.config;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

/** Enables authentication configuration properties. */
@Configuration
@EnableConfigurationProperties({JwtProperties.class, AuthProperties.class})
public class AuthConfiguration {
}
