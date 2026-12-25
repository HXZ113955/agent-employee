package com.agentemployee.javaapi.auth.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

/** Request DTOs for the authentication endpoints. */
public final class AuthRequests {

    private AuthRequests() {
    }

    public record PasswordLoginRequest(
            @NotBlank @Size(max = 320) String identifier,
            @NotBlank @Size(min = 8, max = 128) String password,
            @Positive @JsonProperty("tenant_id") Long tenantId) {
    }

    public record SmsSendRequest(
            @NotBlank @Pattern(regexp = "(?:1\\d{10}|\\+?[1-9]\\d{7,14})", message = "phone must be a valid phone number") String phone) {
    }

    public record SmsLoginRequest(
            @NotBlank @Pattern(regexp = "(?:1\\d{10}|\\+?[1-9]\\d{7,14})", message = "phone must be a valid phone number") String phone,
            @NotBlank @Pattern(regexp = "\\d{6}", message = "code must contain 6 digits") String code,
            @Positive @JsonProperty("tenant_id") Long tenantId) {
    }

    public record RefreshRequest(
            @JsonProperty("refresh_token") @NotBlank @Size(max = 4096) String refreshToken) {
    }

}
