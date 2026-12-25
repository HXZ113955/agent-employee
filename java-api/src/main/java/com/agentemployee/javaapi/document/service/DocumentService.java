package com.agentemployee.javaapi.document.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.*;
import com.agentemployee.javaapi.tenant.service.PersistedMembershipService;
import com.agentemployee.javaapi.knowledgebase.service.PersistedKnowledgeBaseAccess;
import com.fasterxml.jackson.annotation.JsonProperty;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Local Mock ingestion use case. Durable intent precedes object upload; no file bytes in MySQL. */
@Service @Profile("mysql")
public class DocumentService {
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactions;
    private final PersistedMembershipService membership;
    private final PersistedKnowledgeBaseAccess access;
    private final DocumentObjects objects;
    private final boolean enabled;
    public DocumentService(JdbcTemplate jdbc, org.springframework.transaction.PlatformTransactionManager manager,
            PersistedMembershipService membership, PersistedKnowledgeBaseAccess access, DocumentObjects objects,
            Environment environment, @Value("${document.ingest-enabled:false}") boolean enabled) {
        this.jdbc=jdbc; this.transactions=new TransactionTemplate(manager); this.membership=membership;
        this.access=access; this.objects=objects;
        if (enabled && !environment.matchesProfiles("dev", "test"))
            throw new IllegalStateException("Mock ingestion requires dev/test; production scanner is not implemented");
        this.enabled=enabled;
    }
    public UploadResult upload(JwtPrincipal principal, long kbId, String title, String filename, byte[] content, String key) {
        if (!enabled) throw new ApiException(ErrorCode.FORBIDDEN, "Document ingestion is disabled.");
        DocumentUploadValidation.validate(kbId, title, filename, content.length, key);
        membership.require(principal, "document:write"); access.require(principal, kbId);
        String normalizedTitle = title == null ? filename : title;
        String mime = filename.toLowerCase(Locale.ROOT).endsWith(".pdf") ? "application/pdf"
                : filename.toLowerCase(Locale.ROOT).endsWith(".docx") ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                : "text/plain";
        byte[] hash = sha(content);
        byte[] identity = sha((principal.userId()+"\n"+kbId+"\n"+normalizedTitle+"\n"+filename+"\n"+HexFormat.of().formatHex(hash)).getBytes(StandardCharsets.UTF_8));
        // Lock persisted membership to serialize simultaneous creates for this actor, including idempotency.
        UploadResult result = transactions.execute(tx -> {
            jdbc.queryForObject("SELECT user_id FROM tenant_user WHERE tenant_id=? AND user_id=? FOR UPDATE", Long.class,
                    principal.tenantId(), principal.userId());
            membership.require(principal, "document:write"); access.require(principal, kbId);
            var existing = jdbc.query("SELECT id,document_id,request_id,request_sha256 FROM task WHERE tenant_id=? AND task_type='DOCUMENT_INGEST' AND idempotency_key=?",
                    (rs,n) -> {
                        if (!MessageDigest.isEqual(identity,rs.getBytes("request_sha256"))) throw new ApiException(ErrorCode.IDEMPOTENCY_CONFLICT);
                        return new UploadResult(rs.getLong("id"),rs.getLong("document_id"),rs.getString("request_id"));
                    }, principal.tenantId(), key);
            if (!existing.isEmpty()) return existing.getFirst();
            long doc = insert("INSERT INTO document(tenant_id,knowledge_base_id,owner_user_id,title,created_by) VALUES(?,?,?,?,?)",
                    principal.tenantId(),kbId,principal.userId(),normalizedTitle,principal.userId());
            String objectKey = principal.tenantId()+"/"+kbId+"/"+doc+"/1";
            long version = insert("""
                    INSERT INTO document_version(tenant_id,knowledge_base_id,document_id,version_no,object_key,object_key_sha256,
                        original_filename,mime_type,file_size_bytes,content_sha256,created_by) VALUES(?,?,?,1,?,?,?,?,?,?,?)
                    """,principal.tenantId(),kbId,doc,objectKey,sha(objectKey.getBytes(StandardCharsets.UTF_8)),filename,mime,content.length,hash,principal.userId());
            String requestId = UUID.randomUUID().toString();
            long task = insert("""
                    INSERT INTO task(tenant_id,task_type,knowledge_base_id,document_id,document_version_id,idempotency_key,
                        request_id,created_by,request_sha256,dispatch_state) VALUES(?,'DOCUMENT_INGEST',?,?,?,?,?,?,?,'NONE')
                    """,principal.tenantId(),kbId,doc,version,key,requestId,principal.userId(),identity);
            return new UploadResult(task,doc,requestId);
        });
        // A retry can safely complete an interrupted put for the same immutable content.
        // Do not rewrite an object after its task has started or finished.
        String dispatch = jdbc.queryForObject("SELECT dispatch_state FROM task WHERE tenant_id=? AND id=?", String.class,principal.tenantId(),result.taskId());
        if ("NONE".equals(dispatch)) {
            objects.put(principal.tenantId()+"/"+kbId+"/"+result.documentId()+"/1", content, mime);
            jdbc.update("UPDATE task SET dispatch_state='PENDING',dispatch_next_at=CURRENT_TIMESTAMP(6) WHERE tenant_id=? AND id=? AND dispatch_state='NONE'",
                    principal.tenantId(),result.taskId());
        }
        return result;
    }
    private long insert(String sql, Object... args) {
        var holder=new GeneratedKeyHolder();
        jdbc.update(connection -> {
            var statement=connection.prepareStatement(sql,java.sql.Statement.RETURN_GENERATED_KEYS);
            for(int i=0;i<args.length;i++) statement.setObject(i+1,args[i]);
            return statement;
        }, holder);
        return Objects.requireNonNull(holder.getKey()).longValue();
    }
    public static byte[] sha(byte[] data) {
        try { return MessageDigest.getInstance("SHA-256").digest(data); }
        catch (Exception ex) { throw new IllegalStateException(ex); }
    }
    public record UploadResult(@JsonProperty("task_id") long taskId, @JsonProperty("document_id") long documentId,
                               @JsonProperty("request_id") String requestId) { }
}
