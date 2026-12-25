package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.service.JwtUtil;
import io.jsonwebtoken.JwtException;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.Test;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.Set;
import static org.junit.jupiter.api.Assertions.*;

class JwtBoundaryTests {
    private JwtProperties properties() {
        var p = new JwtProperties();
        p.getUser().setSecret("user-test-key-012345678901234567890123456789");
        p.getService().setSecret("j2p-test-key-0123456789012345678901234567890");
        p.getCallback().setSecret("p2j-test-key-0123456789012345678901234567890");
        return p;
    }
    private JwtUtil util(JwtProperties p) throws Exception {
        var util = new JwtUtil(p);
        var method = JwtUtil.class.getDeclaredMethod("initialize");
        method.setAccessible(true);
        method.invoke(util);
        return util;
    }
    private String token(String secret, String kid, String issuer, String type) {
        var now = Instant.now();
        return Jwts.builder().header().keyId(kid).and().issuer(issuer)
                .audience().add("java-api").and().subject("request-1")
                .issuedAt(Date.from(now)).notBefore(Date.from(now))
                .expiration(Date.from(now.plusSeconds(60))).id("jti-1")
                .claim("token_type", type).claim("request_id", "request-1")
                .claim("tenant_id", 1L).claim("user_id", 2L)
                .claim("scope", Set.of("task:callback"))
                .signWith(Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8)), Jwts.SIG.HS256)
                .compact();
    }
    @Test void serviceSecretsCannotForgeUserIdentity() throws Exception {
        var p = properties(); var util = util(p);
        for (var config : java.util.List.of(p.getService(), p.getCallback())) {
            // Even with a user kid and valid issuer, signatures from service domains fail.
            var forged = token(config.getSecret(), p.getUser().getKeyId(), "java-api", "user");
            assertThrows(JwtException.class, () -> util.parseAccessToken(forged));
        }
    }
    @Test void callbackIssuerAndTaskContextAreBound() throws Exception {
        var p = properties(); var util = util(p);
        var callback = token(p.getCallback().getSecret(), "p2j-v1", "python-rag", "service");
        assertEquals("python-rag", util.parseCallbackToken(callback, "request-1", 1, 2).getIssuer());
        assertThrows(JwtException.class, () -> util.parseCallbackToken(callback, "request-1", 9, 2));
        assertThrows(JwtException.class, () -> util.parseCallbackToken(callback, "other", 1, 2));
    }
    @Test void rotationAcceptsPreviousKeyAndRetirementRejectsIt() throws Exception {
        var p = properties();
        p.getCallback().setPreviousKeyId("p2j-v0");
        p.getCallback().setPreviousSecret("old-p2j-key-0123456789012345678901234567890");
        var old = token(p.getCallback().getPreviousSecret(), "p2j-v0", "python-rag", "service");
        var util = util(p);
        assertNotNull(util.parseCallbackToken(old, "request-1", 1, 2));
        p.getCallback().setPreviousKeyId(""); p.getCallback().setPreviousSecret("");
        assertThrows(JwtException.class, () -> util.parseCallbackToken(old, "request-1", 1, 2));
    }
    @Test void deploymentRejectsMissingOrSharedSecrets() {
        assertThrows(Exception.class, () -> util(new JwtProperties()));
        var p = properties(); p.getService().setSecret(p.getUser().getSecret());
        assertThrows(Exception.class, () -> util(p));
    }
}
