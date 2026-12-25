package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.service.JwtUtil;
import com.agentemployee.javaapi.task.service.TaskCallbackService;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest @AutoConfigureMockMvc @ActiveProfiles("test")
class TaskCallbackIntegrationTests {
    @Autowired MockMvc mvc;
    @Autowired TaskCallbackService service;
    @Autowired JwtProperties properties;
    @Autowired JwtUtil tokens;
    static final AtomicLong IDS = new AtomicLong(10000);
    long id;
    UUID requestId;
    @BeforeEach void register() {
        id = IDS.incrementAndGet(); requestId = UUID.randomUUID();
        service.register(id, 1, 2, requestId);
    }
    String token(long tenant, String scope) {
        Instant now = Instant.now();
        return Jwts.builder().header().keyId(properties.getCallback().getKeyId()).and()
                .issuer("python-rag").subject(requestId.toString()).audience().add("java-api").and()
                .issuedAt(Date.from(now)).notBefore(Date.from(now.minusSeconds(1)))
                .expiration(Date.from(now.plusSeconds(60))).id(UUID.randomUUID().toString())
                .claim("token_type", "service").claim("scope", List.of(scope))
                .claim("tenant_id", tenant).claim("user_id", 2)
                .claim("request_id", requestId.toString())
                .signWith(Keys.hmacShaKeyFor(properties.getCallback().getSecret().getBytes(StandardCharsets.UTF_8)),
                        Jwts.SIG.HS256).compact();
    }
    String body(UUID event, int sequence, String state, int progress) {
        return """
                {"event_id":"%s","sequence":%d,"task_id":%d,"status":"%s",
                 "progress":%d,"request_id":"%s"}
                """.formatted(event, sequence, id, state, progress, requestId);
    }
    void send(String body, String token, int expected) throws Exception {
        mvc.perform(post("/internal/rag/task-events").contentType("application/json")
                .header("X-Request-Id", requestId.toString()).header("Authorization", "Bearer " + token)
                .content(body)).andExpect(status().is(expected));
    }
    @Test void orderedEventsAndExactRetriesIncludingTerminalAreAccepted() throws Exception {
        String first = body(UUID.randomUUID(), 1, "PROCESSING", 10);
        send(first, token(1, "task:callback"), 204);
        send(first, token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 2, "INDEXING", 50), token(1, "task:callback"), 204);
        String last = body(UUID.randomUUID(), 3, "SUCCESS", 100);
        send(last, token(1, "task:callback"), 204);
        send(last, token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 4, "PROCESSING", 10), token(1, "task:callback"), 409);
    }
    @Test void gapsChangedDuplicatesAndInvalidTransitionsDoNotMutateTask() throws Exception {
        UUID event = UUID.randomUUID();
        send(body(event, 2, "PROCESSING", 10), token(1, "task:callback"), 409);
        send(body(event, 1, "SUCCESS", 100), token(1, "task:callback"), 409);
        send(body(event, 1, "PROCESSING", 10), token(1, "task:callback"), 204);
        send(body(event, 1, "PROCESSING", 20), token(1, "task:callback"), 409);
        send(body(UUID.randomUUID(), 1, "PROCESSING", 10), token(1, "task:callback"), 409);
        send(body(UUID.randomUUID(), 2, "INDEXING", 50), token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 3, "SUCCESS", 50), token(1, "task:callback"), 409);
        send(body(UUID.randomUUID(), 3, "FAILED", 0), token(1, "task:callback"), 204);
    }
    @Test void wrongIdentityHeadersAndMissingAuthenticationAreRejected() throws Exception {
        String event = body(UUID.randomUUID(), 1, "PROCESSING", 10);
        send(event, token(9, "task:callback"), 401);
        send(event, token(1, "rag:retrieve"), 401);
        send(event, tokens.generateToken(2L), 401);
        mvc.perform(post("/internal/rag/task-events").contentType("application/json").content(event))
                .andExpect(status().isUnauthorized());
        mvc.perform(post("/internal/rag/task-events").contentType("application/json")
                .header("Authorization", "Bearer " + token(1, "task:callback"))
                .header("X-Request-Id", requestId.toString()).header("X-Tenant-Id", "9").content(event))
                .andExpect(status().isUnauthorized());
        send(event.replace(requestId.toString(), UUID.randomUUID().toString()), token(1, "task:callback"), 401);
        send(event, token(1, "task:callback"), 204);
    }
    @Test void retryCycleAndValidation() throws Exception {
        send(body(UUID.randomUUID(), 1, "PROCESSING", 101), token(1, "task:callback"), 400);
        send(body(UUID.randomUUID(), 1, "PROCESSING", 10).replace("\"progress\":10", "\"progress\":null"), token(1, "task:callback"), 400);
        send(body(UUID.randomUUID(), 1, "PROCESSING", 10).replace("\"progress\":10,", ""), token(1, "task:callback"), 400);
        send(body(UUID.randomUUID(), 1, "PROCESSING", 10), token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 2, "RETRYING", 0), token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 3, "PROCESSING", 10), token(1, "task:callback"), 204);
        send(body(UUID.randomUUID(), 4, "CANCELLED", 0), token(1, "task:callback"), 204);
    }
}
