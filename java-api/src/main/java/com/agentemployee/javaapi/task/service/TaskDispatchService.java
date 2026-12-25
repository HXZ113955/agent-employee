package com.agentemployee.javaapi.task.service;

import com.agentemployee.javaapi.auth.service.JwtUtil;
import com.agentemployee.javaapi.document.service.DocumentObjects;
import com.agentemployee.javaapi.rag.client.RagDocumentClient;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import java.util.*;

/** Durable dispatch intent with row locks, per-attempt leases and fresh short-lived credentials. */
@Service @Profile("mysql")
public class TaskDispatchService {
    private static final org.slf4j.Logger LOGGER = org.slf4j.LoggerFactory.getLogger(TaskDispatchService.class);
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactions;
    private final JwtUtil tokens;
    private final DocumentObjects objects;
    private final RagDocumentClient client;
    private final boolean enabled;
    public TaskDispatchService(JdbcTemplate jdbc, org.springframework.transaction.PlatformTransactionManager manager,
            JwtUtil tokens, DocumentObjects objects, RagDocumentClient client,
            @Value("${document.ingest-enabled:false}") boolean enabled) {
        this.jdbc=jdbc; transactions=new TransactionTemplate(manager); this.tokens=tokens;
        this.objects=objects; this.client=client; this.enabled=enabled;
    }
    @Scheduled(fixedDelayString="${rag.dispatch-poll-ms:1000}")
    public void tick() {
        if(!enabled) return;
        String owner=UUID.randomUUID().toString();
        Long taskId=transactions.execute(tx -> {
            var ids=jdbc.queryForList("""
                    SELECT id FROM task WHERE task_type='DOCUMENT_INGEST' AND dispatch_state IN ('PENDING','SENDING')
                      AND status IN ('PENDING','PROCESSING','INDEXING','RETRYING')
                      AND (dispatch_next_at IS NULL OR dispatch_next_at<=CURRENT_TIMESTAMP(6))
                      AND (dispatch_lease_until IS NULL OR dispatch_lease_until<CURRENT_TIMESTAMP(6))
                    ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED
                    """,Long.class);
            if(ids.isEmpty()) return null;
            long id=ids.getFirst();
            jdbc.update("UPDATE task SET dispatch_state='SENDING',dispatch_owner=?,dispatch_lease_until=DATE_ADD(CURRENT_TIMESTAMP(6),INTERVAL 60 SECOND),dispatch_attempts=dispatch_attempts+1 WHERE id=?",owner,id);
            return id;
        });
        if(taskId==null) return;
        boolean accepted=false;
        try {
            var row=jdbc.queryForMap("""
                    SELECT t.*,v.version_no,v.object_key,v.original_filename,HEX(v.content_sha256) AS content_hash
                    FROM task t JOIN document_version v ON v.tenant_id=t.tenant_id AND v.id=t.document_version_id
                    WHERE t.id=? AND t.dispatch_owner=?
                    """,taskId,owner);
            long tenant=((Number)row.get("tenant_id")).longValue();
            long user=((Number)row.get("created_by")).longValue();
            long kb=((Number)row.get("knowledge_base_id")).longValue();
            long doc=((Number)row.get("document_id")).longValue();
            int version=((Number)row.get("version_no")).intValue();
            String rid=(String)row.get("request_id"), objectKey=(String)row.get("object_key");
            String grant=tokens.generateObjectToken(tenant,kb,doc,version,objectKey,objects.download(objectKey),
                    ((String)row.get("content_hash")).toLowerCase(Locale.ROOT),(String)row.get("original_filename"),user);
            String identity=tokens.generateServiceToken(new JwtUtil.ServiceTokenRequest("python-rag",rid,tenant,user,
                    List.of(kb),List.of(),Set.of("rag:documents"),UUID.randomUUID().toString()));
            accepted=client.dispatch(identity,dispatchKey(tenant,taskId),rid,Map.of("task_id",taskId,
                    "knowledge_base_id",kb,"document_id",doc,"document_version",version,"object_access_token",grant));
        } catch(Exception failure) {
            // Signed URLs, JWTs and upstream response bodies never enter logs.
            LOGGER.warn("Task dispatch will retry: task={}, failure={}", taskId, failure.getClass().getSimpleName());
        }
        jdbc.update("""
                UPDATE task SET dispatch_state=?,dispatch_owner=NULL,dispatch_lease_until=NULL,
                  dispatch_next_at=DATE_ADD(CURRENT_TIMESTAMP(6),INTERVAL 5 SECOND)
                WHERE id=? AND dispatch_owner=?
                """,accepted?"SENT":"PENDING",taskId,owner);
    }

    public static String dispatchKey(long tenantId, long taskId) {
        return "java-task-tenant-" + tenantId + "-task-" + taskId;
    }
}
