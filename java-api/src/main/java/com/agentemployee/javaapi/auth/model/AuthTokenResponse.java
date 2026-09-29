package com.agentemployee.javaapi.auth.model;

import com.fasterxml.jackson.annotation.JsonProperty;

/** Token pair returned after login or refresh. */
public record AuthTokenResponse(
        @JsonProperty("access_token") String accessToken,
        @JsonProperty("refresh_token") String refreshToken,
        @JsonProperty("token_type") String tokenType,
        @JsonProperty("expires_in") long expiresIn,
        UserSummary user) {

    public record UserSummary(
            long id,
            String phone,
            String email,
            @JsonProperty("tenant_id") Long tenantId) {
    }
}
