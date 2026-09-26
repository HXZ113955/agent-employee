package com.agentemployee.javaapi.auth.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Configuration for the local SMS adapter. Replace the adapter with a provider in production. */
@ConfigurationProperties(prefix = "auth.sms")
public class AuthProperties {

    private boolean enabled = true;
    private String fixedCode = "";

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public String getFixedCode() {
        return fixedCode;
    }

    public void setFixedCode(String fixedCode) {
        this.fixedCode = fixedCode;
    }
}
