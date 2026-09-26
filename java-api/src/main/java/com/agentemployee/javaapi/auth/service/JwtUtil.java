package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.model.AuthUser;
import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jws;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import jakarta.annotation.PostConstruct;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Collection;
import java.util.Date;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** Signs and verifies user and Java-to-Python service JWTs. */
@Component
public class JwtUtil {

    private static final Logger LOGGER = LoggerFactory.getLogger(JwtUtil.class);
    private final JwtProperties properties;
    private SecretKey signingKey;

    public JwtUtil(JwtProperties properties) {
        this.properties = properties;
    }

    @PostConstruct
    void initialize() {
        String configuredSecret = properties.getSecret();
        if (configuredSecret == null || configuredSecret.isBlank()) {
            signingKey = Jwts.SIG.HS256.key().build();
            LOGGER.warn("JWT secret is not configured; generated an ephemeral development key");
        } else {
            byte[] bytes = configuredSecret.getBytes(StandardCharsets.UTF_8);
            if (bytes.length < 32) {
                throw new IllegalStateException("jwt.secret must contain at least 32 UTF-8 bytes");
            }
            signingKey = Keys.hmacShaKeyFor(bytes);
        }
        if (properties.getAccessTokenTtlSeconds() < 60 || properties.getServiceTokenTtlSeconds() < 1) {
            throw new IllegalStateException("JWT TTL configuration is invalid");
        }
    }

    /** Compatibility helper for callers that only have a user id. */
    public String generateToken(Long userId) {
        return generateAccessToken(new AuthUser(userId, null, null, null,
                AuthUser.Status.ACTIVE, Set.of()));
    }

    public String generateAccessToken(AuthUser user) {
        Instant now = Instant.now();
        Instant expiry = now.plusSeconds(properties.getAccessTokenTtlSeconds());
        var builder = Jwts.builder()
                .header().keyId(properties.getKeyId()).and()
                .issuer(properties.getIssuer())
                .subject(Long.toString(user.id()))
                .audience().add(properties.getUserAudience()).and()
                .issuedAt(Date.from(now))
                .notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(expiry))
                .id(UUID.randomUUID().toString())
                .claim("token_type", "user")
                .claim("user_id", user.id());
        if (user.phone() != null) {
            builder.claim("phone", user.phone());
        }
        if (user.email() != null) {
            builder.claim("email", user.email());
        }
        if (user.authorities() != null && !user.authorities().isEmpty()) {
            builder.claim("scope", user.authorities());
        }
        return builder.signWith(signingKey, Jwts.SIG.HS256).compact();
    }

    /** Creates a short-lived, audience-bound service token. */
    public String generateServiceToken(ServiceTokenRequest request) {
        if (request == null || isBlank(request.audience()) || isBlank(request.requestId())
                || request.scope() == null || request.scope().isEmpty()) {
            throw new IllegalArgumentException("service token requires audience, request id, and scope");
        }
        Instant now = Instant.now();
        Instant expiry = now.plusSeconds(properties.getServiceTokenTtlSeconds());
        var builder = Jwts.builder()
                .header().keyId(properties.getKeyId()).and()
                .issuer(properties.getIssuer())
                .subject(request.requestId())
                .audience().add(request.audience()).and()
                .issuedAt(Date.from(now))
                .notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(expiry))
                .id(request.jti() == null ? UUID.randomUUID().toString() : request.jti())
                .claim("token_type", "service")
                .claim("request_id", request.requestId())
                .claim("scope", request.scope());
        if (request.userId() != null) {
            builder.claim("user_id", request.userId());
        }
        if (request.tenantId() != null) {
            builder.claim("tenant_id", request.tenantId());
        }
        if (request.kbIds() != null && !request.kbIds().isEmpty()) {
            builder.claim("kb_ids", request.kbIds());
        }
        if (request.departmentIds() != null && !request.departmentIds().isEmpty()) {
            builder.claim("department_ids", request.departmentIds());
        }
        return builder.signWith(signingKey, Jwts.SIG.HS256).compact();
    }

    public JwtPrincipal parseAccessToken(String token) {
        Claims claims = parse(token, properties.getUserAudience());
        if (!"user".equals(claims.get("token_type", String.class))) {
            throw new JwtException("not a user token");
        }
        Long userId = claims.get("user_id", Long.class);
        if (userId == null) {
            userId = Long.valueOf(claims.getSubject());
        }
        return new JwtPrincipal(userId, claims.get("phone", String.class),
                claims.get("email", String.class), readStringSet(claims.get("scope")));
    }

    public Claims parseServiceToken(String token, String audience, String requiredScope) {
        Claims claims = parse(token, audience);
        if (!"service".equals(claims.get("token_type", String.class))) {
            throw new JwtException("not a service token");
        }
        if (isBlank(claims.getId()) || isBlank(claims.get("request_id", String.class))) {
            throw new JwtException("required service token claims are missing");
        }
        if (requiredScope != null && !readStringSet(claims.get("scope")).contains(requiredScope)) {
            throw new JwtException("required scope is missing");
        }
        return claims;
    }

    public Long getUserId(String token) {
        return parseAccessToken(token).userId();
    }

    public boolean isValid(String token) {
        try {
            parseAccessToken(token);
            return true;
        } catch (JwtException | IllegalArgumentException exception) {
            return false;
        }
    }

    private Claims parse(String token, String audience) {
        if (token == null || token.isBlank()) {
            throw new JwtException("token is empty");
        }
        Jws<Claims> parsed = Jwts.parser()
                .verifyWith(signingKey)
                .requireIssuer(properties.getIssuer())
                .build()
                .parseSignedClaims(token);
        if (!"HS256".equals(parsed.getHeader().getAlgorithm())
                || !properties.getKeyId().equals(parsed.getHeader().getKeyId())) {
            throw new JwtException("unsupported signing key or algorithm");
        }
        Claims claims = parsed.getPayload();
        if (!readStringSet(claims.get("aud")).contains(audience)) {
            throw new JwtException("invalid audience");
        }
        if (isBlank(claims.getId())) {
            throw new JwtException("token id is missing");
        }
        return claims;
    }

    private boolean isBlank(String value) {
        return value == null || value.isBlank();
    }

    private Set<String> readStringSet(Object value) {
        if (value instanceof Collection<?> collection) {
            return collection.stream().filter(String.class::isInstance).map(String.class::cast)
                    .collect(java.util.stream.Collectors.toUnmodifiableSet());
        }
        if (value instanceof String string) {
            return Set.of(string);
        }
        return Set.of();
    }

    public record ServiceTokenRequest(
            String audience,
            String requestId,
            Long tenantId,
            Long userId,
            List<Long> kbIds,
            List<Long> departmentIds,
            Set<String> scope,
            String jti) {
    }
}
