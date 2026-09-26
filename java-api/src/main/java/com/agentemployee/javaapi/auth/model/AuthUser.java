package com.agentemployee.javaapi.auth.model;

import java.util.Set;

/** Authenticated user state used by the current in-memory foundation. */
public record AuthUser(
        long id,
        String phone,
        String email,
        String passwordHash,
        Status status,
        Set<String> authorities) {

    public enum Status {
        ACTIVE,
        LOCKED,
        DISABLED
    }

    public boolean canAuthenticate() {
        return status == Status.ACTIVE;
    }
}
