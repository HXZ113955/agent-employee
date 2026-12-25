package com.agentemployee.javaapi.common.exception;

import org.springframework.http.HttpStatus;

/** English API error codes and their HTTP mappings. */
public enum ErrorCode {
    BAD_REQUEST(HttpStatus.BAD_REQUEST, "INVALID_ARGUMENT", "The request is invalid."),
    VALIDATION_FAILED(HttpStatus.BAD_REQUEST, "INVALID_ARGUMENT", "Request validation failed."),
    AUTHENTICATION_FAILED(HttpStatus.UNAUTHORIZED, "AUTHENTICATION_FAILED", "Authentication failed."),
    UNAUTHORIZED(HttpStatus.UNAUTHORIZED, "AUTHENTICATION_FAILED", "Authentication is required."),
    FORBIDDEN(HttpStatus.FORBIDDEN, "FORBIDDEN", "You do not have permission to perform this action."),
    NOT_FOUND(HttpStatus.NOT_FOUND, "NOT_FOUND", "The requested resource was not found."),
    METHOD_NOT_ALLOWED(HttpStatus.METHOD_NOT_ALLOWED, "METHOD_NOT_ALLOWED", "The request method is not allowed."),
    RATE_LIMITED(HttpStatus.TOO_MANY_REQUESTS, "RATE_LIMITED", "Too many requests."),
    UPSTREAM_TIMEOUT(HttpStatus.GATEWAY_TIMEOUT, "UPSTREAM_TIMEOUT", "An upstream service timed out."),
    TASK_FAILED(HttpStatus.INTERNAL_SERVER_ERROR, "TASK_FAILED", "The task failed."),
    IDEMPOTENCY_CONFLICT(HttpStatus.CONFLICT, "IDEMPOTENCY_CONFLICT", "The idempotency key has already been used."),
    STATE_CONFLICT(HttpStatus.CONFLICT, "STATE_CONFLICT", "The requested state transition is not valid."),
    INTERNAL_ERROR(HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", "An unexpected error occurred.");

    private final HttpStatus httpStatus;
    private final String code;
    private final String defaultMessage;

    ErrorCode(HttpStatus httpStatus, String code, String defaultMessage) {
        this.httpStatus = httpStatus;
        this.code = code;
        this.defaultMessage = defaultMessage;
    }

    public HttpStatus httpStatus() {
        return httpStatus;
    }

    public String code() {
        return code;
    }

    public String defaultMessage() {
        return defaultMessage;
    }
}
