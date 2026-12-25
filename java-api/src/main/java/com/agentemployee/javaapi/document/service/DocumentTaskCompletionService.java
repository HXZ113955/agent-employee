package com.agentemployee.javaapi.document.service;

import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Document-owned state changes participate in the caller's task/event transaction. */
@Service @Profile("mysql")
public class DocumentTaskCompletionService {
    private final JdbcTemplate jdbc;
    public DocumentTaskCompletionService(JdbcTemplate jdbc) { this.jdbc = jdbc; }
    public void complete(long tenantId, long documentId, long versionId, boolean success, String indexVersion) {
        if (documentId <= 0 || versionId <= 0) return;
        jdbc.update("""
                UPDATE document_version SET parser_status=?,index_status=?,index_version=?
                WHERE tenant_id=? AND document_id=? AND id=?
                """, success ? "READY" : "FAILED", success ? "READY" : "FAILED", indexVersion,
                tenantId, documentId, versionId);
        jdbc.update("""
                UPDATE document d JOIN document_version v ON v.tenant_id=d.tenant_id AND v.document_id=d.id
                SET d.status=?,d.current_version_no=IF(?,v.version_no,d.current_version_no)
                WHERE d.tenant_id=? AND d.id=? AND v.id=? AND d.deleted_at IS NULL
                    AND v.version_no>=d.current_version_no
                """, success ? "ACTIVE" : "FAILED", success, tenantId, documentId, versionId);
    }
}
