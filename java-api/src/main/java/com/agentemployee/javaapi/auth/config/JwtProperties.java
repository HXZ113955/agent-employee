package com.agentemployee.javaapi.auth.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** Runtime configuration for user, service, callback, and object-access JWTs. */
@ConfigurationProperties(prefix = "jwt")
public class JwtProperties {

    private KeyConfig user = new KeyConfig("user-v1");
    private KeyConfig service = new KeyConfig("j2p-v1");
    private KeyConfig callback = new KeyConfig("p2j-v1");
    private boolean development = false;

    public KeyConfig getUser() { return user; }
    public KeyConfig getService() { return service; }
    public KeyConfig getCallback() { return callback; }
    public boolean isDevelopment() { return development; }
    public void setDevelopment(boolean development) { this.development = development; }

    public static class KeyConfig {
        private String secret = "";
        private String keyId;
        private String previousSecret = "";
        private String previousKeyId = "";
        public KeyConfig(String keyId) { this.keyId = keyId; }
        public String getSecret() { return secret; }
        public void setSecret(String value) { secret = value; }
        public String getKeyId() { return keyId; }
        public void setKeyId(String value) { keyId = value; }
        public String getPreviousSecret() { return previousSecret; }
        public void setPreviousSecret(String value) { previousSecret = value; }
        public String getPreviousKeyId() { return previousKeyId; }
        public void setPreviousKeyId(String value) { previousKeyId = value; }
    }
    private String issuer = "java-api";
    private String userAudience = "java-api";
    private long accessTokenTtlSeconds = 900;
    private long refreshTokenTtlSeconds = 2592000;
    private long serviceTokenTtlSeconds = 60;

    public String getIssuer() {
        return issuer;
    }

    public void setIssuer(String issuer) {
        this.issuer = issuer;
    }

    public String getUserAudience() {
        return userAudience;
    }

    public void setUserAudience(String userAudience) {
        this.userAudience = userAudience;
    }

    public long getAccessTokenTtlSeconds() {
        return accessTokenTtlSeconds;
    }

    public void setAccessTokenTtlSeconds(long accessTokenTtlSeconds) {
        this.accessTokenTtlSeconds = accessTokenTtlSeconds;
    }

    public long getRefreshTokenTtlSeconds() {
        return refreshTokenTtlSeconds;
    }

    public void setRefreshTokenTtlSeconds(long refreshTokenTtlSeconds) {
        this.refreshTokenTtlSeconds = refreshTokenTtlSeconds;
    }

    public long getServiceTokenTtlSeconds() {
        return serviceTokenTtlSeconds;
    }

    public void setServiceTokenTtlSeconds(long serviceTokenTtlSeconds) {
        this.serviceTokenTtlSeconds = serviceTokenTtlSeconds;
    }
}
