package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.model.AuthUser;
import com.agentemployee.javaapi.auth.service.JwtUtil;
import com.agentemployee.javaapi.auth.service.UserAccountStore;
import com.agentemployee.javaapi.document.controller.DocumentController;
import com.agentemployee.javaapi.document.service.DocumentService;
import com.agentemployee.javaapi.document.service.DocumentUploadValidation;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import com.agentemployee.javaapi.tenant.service.TenantMembershipStore;
import jakarta.validation.constraints.Positive;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.json.JsonMapper;

import java.util.Set;
import java.util.UUID;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.nullValue;
import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** Real MVC/security boundary checks; the upload use case is mocked to keep this slice storage-independent. */
@ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
@Import(ApiContractIntegrationTests.UploadControllerConfiguration.class)
class ApiContractIntegrationTests {
    private static final String PHONE = "13900009001";
    private static final String PASSWORD = "contract-test-password";
    private static final Set<String> PERMISSIONS = Set.of("tenant:read", "kb:read", "kb:manage");
    private static final String KEY = "contract-upload-key-0001";

    @Autowired MockMvc mvc;
    @Autowired JwtUtil jwt;
    @Autowired UserAccountStore users;
    @Autowired TenantMembershipStore memberships;
    @Autowired JsonMapper json;
    @MockitoBean DocumentService documents;
    private AuthUser owner;
    private AuthUser peer;
    private String token;

    @BeforeEach
    void prepareIdentity() {
        owner = users.setPassword(PHONE, PASSWORD);
        peer = users.findOrCreateByPhone("13900009002");
        memberships.addMembership(1, owner.id(), 42L, TenantMembership.Status.ACTIVE, PERMISSIONS);
        memberships.addMembership(1, peer.id(), 42L, TenantMembership.Status.ACTIVE, Set.of("kb:read"));
        token = jwt.generateAccessToken(new AuthUser(owner.id(), owner.phone(), owner.email(),
                owner.passwordHash(), owner.status(), PERMISSIONS), 1L);
        clearInvocations(documents);
    }

    @Test
    void authenticatedUnknownRouteReturns404AndAnonymousProtectedRouteRemains401() throws Exception {
        mvc.perform(get("/api/v1/no-such-route").header("Authorization", "Bearer " + token)
                        .header("X-Request-Id", "route-missing"))
                .andExpect(status().isNotFound())
                .andExpect(header().string("X-Request-Id", "route-missing"))
                .andExpect(jsonPath("$.request_id").value("route-missing"))
                .andExpect(jsonPath("$.code").value("NOT_FOUND"))
                .andExpect(jsonPath("$.data").value(nullValue()));
        mvc.perform(get("/api/v1/no-such-route"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_FAILED"));
    }

    @Test
    void unsupportedMethodsReturn405WithAllowAndStableEnvelope() throws Exception {
        mvc.perform(put("/api/v1/kb").header("Authorization", "Bearer " + token))
                .andExpect(status().isMethodNotAllowed())
                .andExpect(header().string("Allow", containsString("GET")))
                .andExpect(header().string("Allow", containsString("POST")))
                .andExpect(jsonPath("$.code").value("METHOD_NOT_ALLOWED"))
                .andExpect(jsonPath("$.data").value(nullValue()));
        mvc.perform(post("/api/v1/health"))
                .andExpect(status().isMethodNotAllowed())
                .andExpect(header().string("Allow", containsString("GET")))
                .andExpect(jsonPath("$.code").value("METHOD_NOT_ALLOWED"));
        mvc.perform(put("/api/v1/kb"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void nonPositiveTenantSelectionsAre400BeforeAuthentication() throws Exception {
        for (long tenant : new long[]{0, -1}) {
            mvc.perform(post("/api/v1/auth/login").contentType("application/json")
                            .content("{\"identifier\":\"" + PHONE + "\",\"password\":\"" + PASSWORD
                                    + "\",\"tenant_id\":" + tenant + "}"))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
            mvc.perform(post("/api/v1/auth/sms/login").contentType("application/json")
                            .content("{\"phone\":\"" + PHONE + "\",\"code\":\"123456\",\"tenant_id\":" + tenant + "}"))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        }
    }

    @Test
    void explicitNullTenantSelectionAndKnowledgeBaseOptionsRemainAccepted() throws Exception {
        mvc.perform(post("/api/v1/auth/login").contentType("application/json")
                        .content("{\"identifier\":\"" + PHONE + "\",\"password\":\"" + PASSWORD
                                + "\",\"tenant_id\":null}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.user.tenant_id").value(1))
                .andExpect(jsonPath("$.data.user.email").value(nullValue()));
        mvc.perform(post("/api/v1/kb").header("Authorization", "Bearer " + token)
                        .contentType("application/json").content("{\"name\":\"null-options-" + UUID.randomUUID()
                                + "\",\"description\":null,\"default_visibility\":null}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.data.description").value(nullValue()))
                .andExpect(jsonPath("$.data.defaultVisibility").value("PRIVATE"));
    }

    @Test
    void blankInputsAre400ForLoginRefreshAndKnowledgeBaseCreation() throws Exception {
        for (String body : new String[]{"{\"identifier\":\"   \",\"password\":\"valid-length\"}",
                "{\"identifier\":\"" + PHONE + "\",\"password\":\"        \"}"}) {
            mvc.perform(post("/api/v1/auth/login").contentType("application/json").content(body))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        }
        mvc.perform(post("/api/v1/auth/refresh").contentType("application/json")
                        .content("{\"refresh_token\":\"   \"}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/v1/kb").header("Authorization", "Bearer " + token)
                        .contentType("application/json").content("{\"name\":\"   \"}"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void nonPositiveKnowledgeBasePathsAre400ForReadsAndWrites() throws Exception {
        for (long id : new long[]{0, -1}) {
            mvc.perform(get("/api/v1/kb/" + id + "/acl").header("Authorization", "Bearer " + token))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
            mvc.perform(post("/api/v1/kb/" + id + "/acl").header("Authorization", "Bearer " + token)
                            .contentType("application/json").content("{\"scope_type\":\"TENANT\"}"))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        }
    }

    @Test
    void aclAllowsExactlyTheSelectedScopeAndNullableUnusedPrincipal() throws Exception {
        long kb = createKnowledgeBase();
        for (String body : new String[]{"{\"scope_type\":\"TENANT\",\"principal_user_id\":null,\"principal_department_id\":null}",
                "{\"scope_type\":\"USER\",\"principal_user_id\":" + peer.id() + ",\"principal_department_id\":null}",
                "{\"scope_type\":\"DEPARTMENT\",\"principal_department_id\":42,\"principal_user_id\":null}"}) {
            mvc.perform(post("/api/v1/kb/" + kb + "/acl").header("Authorization", "Bearer " + token)
                            .contentType("application/json").content(body))
                    .andExpect(status().isCreated());
        }
        for (String body : new String[]{"{\"scope_type\":\"USER\"}",
                "{\"scope_type\":\"DEPARTMENT\",\"principal_department_id\":null}",
                "{\"scope_type\":\"TENANT\",\"principal_user_id\":" + peer.id() + "}",
                "{\"scope_type\":\"USER\",\"principal_user_id\":" + peer.id() + ",\"principal_department_id\":42}",
                "{\"scope_type\":\"USER\",\"principal_user_id\":-1}"}) {
            mvc.perform(post("/api/v1/kb/" + kb + "/acl").header("Authorization", "Bearer " + token)
                            .contentType("application/json").content(body))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        }
    }

    @Test
    void uploadRejects256CharacterFilenameBeforeInvokingTheUseCase() throws Exception {
        String filename = "a".repeat(252) + ".txt";
        mvc.perform(multipart("/api/v1/documents").file(new MockMultipartFile("file", filename, "text/plain", new byte[]{1}))
                        .param("knowledge_base_id", "1").header("Idempotency-Key", KEY)
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        verifyNoInteractions(documents);
    }

    @Test
    void uploadAccepts255CharacterFilenameAndNullTitle() throws Exception {
        String filename = "a".repeat(251) + ".txt";
        byte[] content = new byte[]{1};
        when(documents.upload(any(), eq(1L), eq(null), eq(filename), any(byte[].class), eq(KEY)))
                .thenReturn(new DocumentService.UploadResult(42, 73, UUID.randomUUID().toString()));
        mvc.perform(multipart("/api/v1/documents").file(new MockMultipartFile("file", filename, "text/plain", content))
                        .param("knowledge_base_id", "1").header("Idempotency-Key", KEY)
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.data.task_id").value(42));
        verify(documents).upload(any(), eq(1L), eq(null), eq(filename), any(byte[].class), eq(KEY));
    }

    @Test
    void uploadRejectsBlankTitleAndNonPositiveKnowledgeBaseBeforeTheUseCase() throws Exception {
        for (String kb : new String[]{"0", "-1", "1"}) {
            mvc.perform(multipart("/api/v1/documents").file(new MockMultipartFile("file", "file.txt", "text/plain", new byte[]{1}))
                            .param("knowledge_base_id", kb).param("title", "   ")
                            .header("Idempotency-Key", KEY).header("Authorization", "Bearer " + token))
                    .andExpect(status().isBadRequest());
        }
        verifyNoInteractions(documents);
    }

    @Test
    void supplementaryUnicodeFilenameUsesTheSame255CodePointBoundaryAsPython() throws Exception {
        String acceptedFilename = "\ud83d\ude00".repeat(251) + ".txt";
        String rejectedFilename = "\ud83d\ude00".repeat(252) + ".txt";
        when(documents.upload(any(), eq(1L), eq(null), eq(acceptedFilename), any(byte[].class), eq(KEY)))
                .thenReturn(new DocumentService.UploadResult(42, 73, UUID.randomUUID().toString()));
        mvc.perform(multipart("/api/v1/documents")
                        .file(new MockMultipartFile("file", acceptedFilename, "text/plain", new byte[]{1}))
                        .param("knowledge_base_id", "1").header("Idempotency-Key", KEY)
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isAccepted());
        verify(documents).upload(any(), eq(1L), eq(null), eq(acceptedFilename), any(byte[].class), eq(KEY));
        clearInvocations(documents);
        mvc.perform(multipart("/api/v1/documents")
                        .file(new MockMultipartFile("file", rejectedFilename, "text/plain", new byte[]{1}))
                        .param("knowledge_base_id", "1").header("Idempotency-Key", KEY)
                        .header("Authorization", "Bearer " + token))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_ARGUMENT"));
        verifyNoInteractions(documents);
    }

    @Test
    void uploadMetadataAcceptsExactFileSizeLimitAndRejectsEmptyOversizedOrUnsafeNames() {
        assertDoesNotThrow(() -> DocumentUploadValidation.validate(1, null, "valid.txt",
                DocumentUploadValidation.MAX_FILE_BYTES, KEY));
        for (long size : new long[]{0, DocumentUploadValidation.MAX_FILE_BYTES + 1}) {
            assertThrows(com.agentemployee.javaapi.common.exception.ApiException.class,
                    () -> DocumentUploadValidation.validate(1, null, "valid.txt", size, KEY));
        }
        assertDoesNotThrow(() -> DocumentUploadValidation.validate(1, null, "中文文档.txt", 1, KEY));
        for (String filename : new String[]{"../file.txt", "dir\\file.txt", "file.exe", "bad\n.txt", "bad\u0085.txt"}) {
            assertThrows(com.agentemployee.javaapi.common.exception.ApiException.class,
                    () -> DocumentUploadValidation.validate(1, null, filename, 1, KEY));
        }
    }

    @Test
    void invalidControllerReturnValueRemainsAServerFailure() throws Exception {
        mvc.perform(get("/api/v1/contract-test/invalid-return").header("Authorization", "Bearer " + token))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.code").value("INTERNAL_ERROR"));
    }

    private long createKnowledgeBase() throws Exception {
        String response = mvc.perform(post("/api/v1/kb").header("Authorization", "Bearer " + token)
                        .contentType("application/json").content("{\"name\":\"acl-" + UUID.randomUUID() + "\"}"))
                .andExpect(status().isCreated()).andReturn().getResponse().getContentAsString();
        return json.readTree(response).get("data").get("id").asLong();
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class UploadControllerConfiguration {
        @Bean
        DocumentController documentController(DocumentService service) {
            return new DocumentController(service);
        }

        @Bean
        ReturnValidationController returnValidationController() {
            return new ReturnValidationController();
        }
    }

    @RestController
    static class ReturnValidationController {
        @Positive
        @GetMapping("/api/v1/contract-test/invalid-return")
        public long invalidReturn() {
            return -1;
        }
    }
}
