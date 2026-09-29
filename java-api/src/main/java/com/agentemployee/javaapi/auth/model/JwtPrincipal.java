package com.agentemployee.javaapi.auth.model;

import java.util.Set;

/** Principal populated by the verified access-token filter. */
public record JwtPrincipal(long userId, String phone, String email, Long tenantId, Set<String> authorities) {
}
