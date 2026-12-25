package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.util.Base64;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Refresh-token rotation boundary. Only SHA-256 hashes are retained, matching auth_session.
 * The implementation is intentionally in-memory until the MySQL mapper is wired in.
 */
@Service
public class RefreshTokenStore {

    private final long ttlSeconds;
    private final Map<String, Session> sessions = new ConcurrentHashMap<>();

    public RefreshTokenStore(JwtProperties properties) {
        long ttlSeconds = properties.getRefreshTokenTtlSeconds();
        if (ttlSeconds < 60) {
            throw new IllegalArgumentException("jwt.refresh-token-ttl-seconds must be at least 60");
        }
        this.ttlSeconds = ttlSeconds;
    }

    public synchronized IssuedToken issue(long userId) {
        return issue(userId, null, UUID.randomUUID().toString());
    }

    public synchronized IssuedToken issue(long userId, Long tenantId) {
        return issue(userId, tenantId, UUID.randomUUID().toString());
    }

    public synchronized IssuedToken rotate(String rawToken) {
        String hash = hash(rawToken);
        Session current = sessions.get(hash);
        if (current == null || current.expiresAt().isBefore(Instant.now())) {
            if (current != null) {
                sessions.put(hash, current.withStatus(Status.EXPIRED));
            }
            throw new InvalidRefreshTokenException();
        }
        if (current.status() != Status.ACTIVE) {
            // Reuse of a rotated token revokes the entire family.
            revokeFamily(current.familyId());
            throw new InvalidRefreshTokenException();
        }
        sessions.put(hash, current.withStatus(Status.ROTATED));
        return issue(current.userId(), current.tenantId(), current.familyId());
    }

    public synchronized void revoke(String rawToken) {
        String hash = hash(rawToken);
        Session session = sessions.get(hash);
        if (session != null) {
            sessions.put(hash, session.withStatus(Status.REVOKED));
        }
    }

    public synchronized void revokeUser(long userId) {
        sessions.replaceAll((hash, session) ->
                session.userId() == userId ? session.withStatus(Status.REVOKED) : session);
    }

    public long ttlSeconds() {
        return ttlSeconds;
    }

    private IssuedToken issue(long userId, Long tenantId, String familyId) {
        byte[] random = new byte[48];
        SecureRandomHolder.INSTANCE.nextBytes(random);
        String rawToken = Base64.getUrlEncoder().withoutPadding().encodeToString(random);
        Instant expiresAt = Instant.now().plusSeconds(ttlSeconds);
        sessions.put(hash(rawToken), new Session(userId, tenantId, familyId, expiresAt, Status.ACTIVE));
        return new IssuedToken(rawToken, familyId, userId, tenantId, expiresAt);
    }

    private void revokeFamily(String familyId) {
        sessions.replaceAll((hash, session) ->
                session.familyId().equals(familyId) ? session.withStatus(Status.REVOKED) : session);
    }

    private String hash(String rawToken) {
        if (rawToken == null || rawToken.isBlank()) {
            throw new InvalidRefreshTokenException();
        }
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(rawToken.getBytes(StandardCharsets.UTF_8));
            return Base64.getUrlEncoder().withoutPadding().encodeToString(digest);
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }

    private enum Status { ACTIVE, ROTATED, REVOKED, EXPIRED }

    private record Session(long userId, Long tenantId, String familyId, Instant expiresAt, Status status) {
        Session withStatus(Status nextStatus) {
            return new Session(userId, tenantId, familyId, expiresAt, nextStatus);
        }
    }

    public record IssuedToken(String value, String familyId, long userId, Long tenantId, Instant expiresAt) {
    }

    public static class InvalidRefreshTokenException extends RuntimeException {
    }

    private static final class SecureRandomHolder {
        private static final java.security.SecureRandom INSTANCE = new java.security.SecureRandom();
    }
}
