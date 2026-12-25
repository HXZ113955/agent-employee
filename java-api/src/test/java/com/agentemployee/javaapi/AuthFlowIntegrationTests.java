package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.service.JwtUtil;
import io.jsonwebtoken.JwtException;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@org.springframework.test.context.ActiveProfiles("test")
@SpringBootTest(properties = {
        "auth.sms.fixed-code=123456",
        "jwt.user.secret=integration-test-secret-value-at-least-32-bytes"
})
@AutoConfigureMockMvc
class AuthFlowIntegrationTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JsonMapper jsonMapper;

    @Autowired
    private JwtUtil jwtUtil;

    @Test
    void smsCodeIsSingleUseAndLogoutRevokesRefreshSession() throws Exception {
        String phone = "13900000001";

        mockMvc.perform(post("/api/v1/auth/sms/send")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"phone\":\"" + phone + "\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.accepted").value(true));

        String loginJson = mockMvc.perform(post("/api/v1/auth/sms/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"phone\":\"" + phone + "\",\"code\":\"123456\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.token_type").value("Bearer"))
                .andReturn().getResponse().getContentAsString();

        var tokenData = jsonMapper.readTree(loginJson).get("data");
        String accessToken = tokenData.get("access_token").asText();
        String refreshToken = tokenData.get("refresh_token").asText();

        mockMvc.perform(post("/api/v1/auth/sms/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"phone\":\"" + phone + "\",\"code\":\"123456\"}"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_FAILED"));

        mockMvc.perform(post("/api/v1/auth/logout")
                        .header("Authorization", "Bearer " + accessToken))
                .andExpect(status().isNoContent());

        mockMvc.perform(post("/api/v1/auth/refresh")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"refresh_token\":\"" + refreshToken + "\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void protectedEndpointRejectsMissingAndMalformedBearerToken() throws Exception {
        mockMvc.perform(post("/api/v1/auth/logout"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_FAILED"));

        mockMvc.perform(post("/api/v1/auth/logout")
                        .header("Authorization", "Bearer malformed"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void refreshTokenRotatesAndReuseRevokesTheTokenFamily() throws Exception {
        String phone = "13900000002";
        mockMvc.perform(post("/api/v1/auth/sms/send")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"phone\":\"" + phone + "\"}"))
                .andExpect(status().isOk());

        String loginJson = mockMvc.perform(post("/api/v1/auth/sms/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"phone\":\"" + phone + "\",\"code\":\"123456\"}"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        String original = jsonMapper.readTree(loginJson).get("data").get("refresh_token").asText();

        String refreshJson = mockMvc.perform(post("/api/v1/auth/refresh")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"refresh_token\":\"" + original + "\"}"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        String rotated = jsonMapper.readTree(refreshJson).get("data").get("refresh_token").asText();

        mockMvc.perform(post("/api/v1/auth/refresh")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"refresh_token\":\"" + original + "\"}"))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(post("/api/v1/auth/refresh")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"refresh_token\":\"" + rotated + "\"}"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void serviceTokenIsAudienceAndScopeBound() {
        String token = jwtUtil.generateServiceToken(new JwtUtil.ServiceTokenRequest(
                "python-rag",
                "request-123",
                9001L,
                1001L,
                List.of(10L, 11L),
                List.of(),
                Set.of("rag:retrieve"),
                "jti-123"));

        var claims = jwtUtil.parseServiceToken(token, "python-rag", "rag:retrieve");
        assertEquals("request-123", claims.get("request_id"));
        assertEquals(1001L, claims.get("user_id", Long.class));
        assertTrue(assertThrows(JwtException.class,
                () -> jwtUtil.parseServiceToken(token, "java-api", "rag:retrieve"))
                .getMessage().contains("audience"));
        assertThrows(JwtException.class,
                () -> jwtUtil.parseServiceToken(token, "python-rag", "rag:chat"));
    }

    @Test
    void serviceTokenCannotBeIssuedWithoutBoundTenantUserOrKnowledgeBases() {
        assertThrows(IllegalArgumentException.class, () -> jwtUtil.generateServiceToken(
                new JwtUtil.ServiceTokenRequest(
                        "python-rag", "request-123", null, 1001L, List.of(10L),
                        List.of(), Set.of("rag:retrieve"), "jti-123")));
        assertThrows(IllegalArgumentException.class, () -> jwtUtil.generateServiceToken(
                new JwtUtil.ServiceTokenRequest(
                        "python-rag", "request-123", 9001L, null, List.of(10L),
                        List.of(), Set.of("rag:retrieve"), "jti-124")));
        assertThrows(IllegalArgumentException.class, () -> jwtUtil.generateServiceToken(
                new JwtUtil.ServiceTokenRequest(
                        "python-rag", "request-123", 9001L, 1001L, List.of(),
                        List.of(), Set.of("rag:retrieve"), "jti-125")));
    }
}
