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
        java.util.Set<String> secrets = new java.util.HashSet<>();
        for (var config : List.of(properties.getUser(), properties.getService(), properties.getCallback())) {
            if (config.getSecret().isBlank()) {
                if (!properties.isDevelopment()) {
                    throw new IllegalStateException("JWT keys must be configured outside development");
                }
                config.setSecret(UUID.randomUUID().toString() + UUID.randomUUID());
                LOGGER.warn("Generated ephemeral development JWT key: {}", config.getKeyId());
            }
            if (!secrets.add(config.getSecret())) {
                throw new IllegalStateException("JWT trust domains must use distinct secrets");
            }
            key(config.getSecret());
            if (config.getKeyId().isBlank()) throw new IllegalStateException("JWT kid is required");
            if (config.getPreviousSecret().isBlank() != config.getPreviousKeyId().isBlank()) {
                throw new IllegalStateException("Previous JWT key and kid must be configured together");
            }
            if (!config.getPreviousSecret().isBlank()) {
                key(config.getPreviousSecret());
                if (!secrets.add(config.getPreviousSecret())
                        || config.getKeyId().equals(config.getPreviousKeyId())) {
                    throw new IllegalStateException("Previous JWT key must be distinct");
                }
            }
        }
        signingKey = key(properties.getUser().getSecret());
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
        return generateAccessToken(user, null);
    }

    /** Creates a user token bound to the tenant selected by Java membership resolution. */
    public String generateAccessToken(AuthUser user, Long tenantId) {
        Instant now = Instant.now();
        Instant expiry = now.plusSeconds(properties.getAccessTokenTtlSeconds());
        var builder = Jwts.builder()
                .header().keyId(properties.getUser().getKeyId()).and()
                .issuer(properties.getIssuer())
                .subject(Long.toString(user.id()))
                .audience().add(properties.getUserAudience()).and()
                .issuedAt(Date.from(now))
                .notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(expiry))
                .id(UUID.randomUUID().toString())
                .claim("token_type", "user")
                .claim("user_id", user.id());
        if (tenantId != null) {
            builder.claim("tenant_id", tenantId);
        }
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
                || request.tenantId() == null || request.tenantId() <= 0
                || request.userId() == null || request.userId() <= 0
                || request.kbIds() == null || request.kbIds().isEmpty()
                || request.kbIds().stream().anyMatch(id -> id == null || id <= 0)
                || request.scope() == null || request.scope().isEmpty()
                || isBlank(request.jti())) {
            throw new IllegalArgumentException(
                    "service token requires audience, request id, tenant, user, knowledge bases, scope and jti");
        }
        Instant now = Instant.now();
        Instant expiry = now.plusSeconds(properties.getServiceTokenTtlSeconds());
        var builder = Jwts.builder()
                .header().keyId(properties.getService().getKeyId()).and()
                .issuer(properties.getIssuer())
                .subject(request.requestId())
                .audience().add(request.audience()).and()
                .issuedAt(Date.from(now))
                .notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(expiry))
                .id(request.jti())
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
        return builder.signWith(key(properties.getService().getSecret()), Jwts.SIG.HS256).compact();
    }

    public JwtPrincipal parseAccessToken(String token) {
        Claims claims = parse(token, properties.getUserAudience(), properties.getUser(), properties.getIssuer());
        if (!"user".equals(claims.get("token_type", String.class))) {
            throw new JwtException("not a user token");
        }
        Long userId = claims.get("user_id", Long.class);
        if (userId == null) {
            userId = Long.valueOf(claims.getSubject());
        }
        return new JwtPrincipal(userId, claims.get("phone", String.class),
                claims.get("email", String.class), readLongClaim(claims, "tenant_id"),
                readStringSet(claims.get("scope")));
    }

    public Claims parseServiceToken(String token, String audience, String requiredScope) {
        Claims claims = parse(token, audience, properties.getService(), properties.getIssuer());
        if (!"service".equals(claims.get("token_type", String.class))) {
            throw new JwtException("not a service token");
        }
        String requestId = claims.get("request_id", String.class);
        String subject = claims.getSubject();
        Long tenantId = readLongClaim(claims, "tenant_id");
        Long userId = readLongClaim(claims, "user_id");
        if (isBlank(claims.getId()) || isBlank(requestId) || !requestId.equals(subject)
                || tenantId == null || tenantId <= 0 || userId == null || userId <= 0
                || readLongList(claims.get("kb_ids")).isEmpty()) {
            throw new JwtException("required service token claims are missing");
        }
        if (requiredScope != null && !readStringSet(claims.get("scope")).contains(requiredScope)) {
            throw new JwtException("required scope is missing");
        }
        return claims;
    }

    /** Validates callback identity and binds it to Java's persisted task context. */
    public Claims parseCallbackToken(String token, String requestId, long tenantId, long userId) {
        Claims claims = parse(token, "java-api", properties.getCallback(), "python-rag");
        long lifetime = claims.getExpiration().getTime() - claims.getIssuedAt().getTime();
        if (!"service".equals(claims.get("token_type"))
                || lifetime <= 0 || lifetime > 60000
                || claims.getIssuedAt().after(new Date())
                || claims.getNotBefore().after(claims.getExpiration())
                || !readStringSet(claims.get("scope")).equals(Set.of("task:callback"))
                || !requestId.equals(claims.getSubject())
                || !requestId.equals(claims.get("request_id"))
                || !Long.valueOf(tenantId).equals(readLongClaim(claims, "tenant_id"))
                || !Long.valueOf(userId).equals(readLongClaim(claims, "user_id"))) {
            throw new JwtException("callback context mismatch");
        }
        return claims;
    }

    /** Signs a grant computed from persisted document metadata, never from public request claims. */
    public String generateObjectToken(long tenantId, long kbId, long docId, int version, String objectKey,
            String downloadUrl, String contentHash, String filename, long ownerUserId) {
        Instant now = Instant.now();
        return Jwts.builder().header().keyId(properties.getService().getKeyId()).and()
                .issuer(properties.getIssuer()).subject(objectKey).audience().add("object-storage").and()
                .issuedAt(Date.from(now)).notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(now.plusSeconds(300))).id(UUID.randomUUID().toString())
                .claim("token_type", "object_access").claim("tenant_id", tenantId).claim("kb_id", kbId)
                .claim("doc_id", docId).claim("document_version", version).claim("object_key", objectKey)
                .claim("download_url", downloadUrl).claim("content_sha256", contentHash).claim("filename", filename)
                .claim("visibility", "USER").claim("user_id", ownerUserId)
                .signWith(key(properties.getService().getSecret()), Jwts.SIG.HS256).compact();
    }

    private SecretKey key(String secret) {
        byte[] bytes = secret.getBytes(StandardCharsets.UTF_8);
        if (bytes.length < 32) throw new IllegalStateException("JWT key requires at least 32 bytes");
        return Keys.hmacShaKeyFor(bytes);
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

    private Claims parse(String token, String audience, JwtProperties.KeyConfig config, String issuer) {
        if (token == null || token.isBlank()) {
            throw new JwtException("token is empty");
        }
        Jws<Claims> parsed = Jwts.parser()
                .keyLocator(header -> {
                    Object kid = header.get("kid");
                    if (!"HS256".equals(header.get("alg"))) throw new JwtException("invalid algorithm");
                    if (config.getKeyId().equals(kid)) return key(config.getSecret());
                    if (!config.getPreviousKeyId().isBlank() && config.getPreviousKeyId().equals(kid)) {
                        return key(config.getPreviousSecret());
                    }
                    throw new JwtException("unknown signing key");
                })
                .requireIssuer(issuer)
                .build()
                .parseSignedClaims(token);
        if (!"HS256".equals(parsed.getHeader().getAlgorithm())
                || !(config.getKeyId().equals(parsed.getHeader().getKeyId())
                || config.getPreviousKeyId().equals(parsed.getHeader().getKeyId()))) {
            throw new JwtException("unsupported signing key or algorithm");
        }
        Claims claims = parsed.getPayload();
        if (!readStringSet(claims.get("aud")).contains(audience)) {
            throw new JwtException("invalid audience");
        }
        if (claims.getExpiration() == null || claims.getNotBefore() == null
                || claims.getIssuedAt() == null || isBlank(claims.getId())) {
            throw new JwtException("token id is missing");
        }
        return claims;
    }

    private boolean isBlank(String value) {
        return value == null || value.isBlank();
    }

    private Long readLongClaim(Claims claims, String name) {
        Object value = claims.get(name);
        if (value instanceof Byte || value instanceof Short || value instanceof Integer || value instanceof Long) {
            Number number = (Number) value;
            return number.longValue();
        }
        if (value instanceof String string) {
            try {
                return Long.valueOf(string);
            } catch (NumberFormatException ignored) {
                return null;
            }
        }
        return null;
    }

    private List<Long> readLongList(Object value) {
        if (!(value instanceof Collection<?> collection)) {
            return List.of();
        }
        List<Long> result = collection.stream()
                .map(item -> item instanceof Number || item instanceof String ? item : null)
                .map(item -> {
                    if (item == null) {
                        return null;
                    }
                    try {
                        return item instanceof Number number
                                ? number.longValue()
                                : Long.valueOf((String) item);
                    } catch (NumberFormatException ignored) {
                        return null;
                    }
                })
                .toList();
        if (result.size() != collection.size()
                || result.stream().anyMatch(item -> item == null || item <= 0)) {
            return List.of();
        }
        return result;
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
