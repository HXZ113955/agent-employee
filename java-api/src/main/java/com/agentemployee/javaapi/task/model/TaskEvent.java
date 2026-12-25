package com.agentemployee.javaapi.task.model;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.*;

public record TaskEvent(
        @JsonProperty("event_id") @NotNull java.util.UUID eventId,
        @JsonProperty(required = true) @NotNull @Min(1) Long sequence,
        @JsonProperty(value = "task_id", required = true) @NotNull @Min(1) Long taskId,
        @NotNull Status status,
        @JsonProperty(required = true) @NotNull @Min(0) @Max(100) Integer progress,
        @JsonProperty("request_id") @NotNull java.util.UUID requestId,
        @JsonProperty("error_code") @Size(max = 64) String errorCode,
        @JsonProperty("error_message") @Size(max = 1000) String errorMessage,
        @JsonProperty("index_version") @Size(max = 128) String indexVersion) {
    public enum Status { PENDING, PROCESSING, INDEXING, RETRYING, SUCCESS, FAILED, CANCELLED }
}
