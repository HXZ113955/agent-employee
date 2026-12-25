package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.model.AuthUser;
import com.agentemployee.javaapi.auth.service.JwtUtil;
import com.agentemployee.javaapi.auth.service.UserAccountStore;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import com.agentemployee.javaapi.tenant.service.TenantMembershipStore;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import tools.jackson.databind.json.JsonMapper;

import java.util.Set;

import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.is;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@org.springframework.test.context.ActiveProfiles("test")
@SpringBootTest(properties = "jwt.user.secret=tenant-test-secret-value-at-least-32-bytes")
@AutoConfigureMockMvc
class TenantKnowledgeBaseIntegrationTests {

    private static final Set<String> OWNER_PERMISSIONS = Set.of(
            "tenant:read", "kb:read", "kb:manage");
    private static final Set<String> READER_PERMISSIONS = Set.of("tenant:read", "kb:read");

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private JwtUtil jwtUtil;

    @Autowired
    private UserAccountStore userAccountStore;

    @Autowired
    private TenantMembershipStore membershipStore;

    @Autowired
    private JsonMapper jsonMapper;

    @Test
    void tenantAndKnowledgeBaseAclAreIsolatedAcrossTenants() throws Exception {
        membershipStore.registerTenant(2001L, "Tenant A");
        membershipStore.registerTenant(2002L, "Tenant B");

        AuthUser owner = userAccountStore.findOrCreateByPhone("13900002001");
        AuthUser reader = userAccountStore.findOrCreateByPhone("13900002002");
        AuthUser otherTenantUser = userAccountStore.findOrCreateByPhone("13900002003");
        membershipStore.addMembership(2001L, owner.id(), 11L, TenantMembership.Status.ACTIVE, OWNER_PERMISSIONS);
        membershipStore.addMembership(2001L, reader.id(), 11L, TenantMembership.Status.ACTIVE, READER_PERMISSIONS);
        membershipStore.addMembership(2002L, otherTenantUser.id(), 21L,
                TenantMembership.Status.ACTIVE, READER_PERMISSIONS);

        String ownerToken = accessToken(owner, 2001L, OWNER_PERMISSIONS);
        String readerToken = accessToken(reader, 2001L, READER_PERMISSIONS);
        String otherTenantToken = accessToken(otherTenantUser, 2002L, READER_PERMISSIONS);

        String createResponse = mockMvc.perform(post("/api/v1/kb")
                        .header("Authorization", "Bearer " + ownerToken)
                        .header("X-Request-Id", "tenant-kb-create")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"name\":\"Private policies\",\"default_visibility\":\"PRIVATE\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.data.tenantId", is(2001)))
                .andReturn().getResponse().getContentAsString();
        long knowledgeBaseId = jsonMapper.readTree(createResponse).get("data").get("id").asLong();

        mockMvc.perform(post("/api/v1/kb/" + knowledgeBaseId + "/acl")
                        .header("Authorization", "Bearer " + ownerToken)
                        .header("X-Request-Id", "tenant-kb-grant-foreign-user")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"scope_type\":\"USER\",\"principal_user_id\":" + otherTenantUser.id() + "}"))
                .andExpect(status().isBadRequest());

        mockMvc.perform(post("/api/v1/kb/" + knowledgeBaseId + "/acl")
                        .header("Authorization", "Bearer " + ownerToken)
                        .header("X-Request-Id", "tenant-kb-grant-foreign-department")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"scope_type\":\"DEPARTMENT\",\"principal_department_id\":21}"))
                .andExpect(status().isBadRequest());

        mockMvc.perform(get("/api/v1/kb")
                        .header("Authorization", "Bearer " + readerToken)
                        .header("X-Request-Id", "tenant-kb-reader-before"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items", hasSize(0)));

        mockMvc.perform(post("/api/v1/kb/" + knowledgeBaseId + "/acl")
                        .header("Authorization", "Bearer " + ownerToken)
                        .header("X-Request-Id", "tenant-kb-grant")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"scope_type\":\"USER\",\"principal_user_id\":" + reader.id() + "}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.data.tenantId", is(2001)))
                .andExpect(jsonPath("$.data.principalUserId", is((int) reader.id())));

        mockMvc.perform(get("/api/v1/kb")
                        .header("Authorization", "Bearer " + readerToken)
                        .header("X-Request-Id", "tenant-kb-reader-after"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items", hasSize(1)))
                .andExpect(jsonPath("$.data.items[0].id", is((int) knowledgeBaseId)));

        mockMvc.perform(get("/api/v1/kb")
                        .header("Authorization", "Bearer " + otherTenantToken)
                        .header("X-Request-Id", "tenant-kb-other-tenant")
                        .header("X-Tenant-Id", "2001"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.items", hasSize(0)));

        mockMvc.perform(get("/api/v1/tenants/current")
                        .header("Authorization", "Bearer " + otherTenantToken)
                        .header("X-Request-Id", "tenant-current"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.id", is(2002)))
                .andExpect(jsonPath("$.data.name", is("Tenant B")));

        assertEquals(2001L, jwtUtil.parseAccessToken(ownerToken).tenantId());
        assertEquals(2002L, jwtUtil.parseAccessToken(otherTenantToken).tenantId());
    }

    private String accessToken(AuthUser user, long tenantId, Set<String> permissions) {
        AuthUser tokenUser = new AuthUser(
                user.id(), user.phone(), user.email(), user.passwordHash(), user.status(), permissions);
        return jwtUtil.generateAccessToken(tokenUser, tenantId);
    }
}
