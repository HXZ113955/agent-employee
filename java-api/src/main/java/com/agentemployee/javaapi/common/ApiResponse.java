package com.agentemployee.javaapi.common;

import com.fasterxml.jackson.annotation.JsonProperty;

/** Stable response envelope shared by successful and failed API calls. */
public record ApiResponse<T>(
        @JsonProperty("request_id") String requestId,
        String code,
        String message,
        T data) {

    public static <T> ApiResponse<T> success(String requestId, T data) {
        return new ApiResponse<>(requestId, "OK", "Success", data);
    }

    public static ApiResponse<Void> failure(String requestId, String code, String message) {
        return new ApiResponse<>(requestId, code, message, null);
    }
}
