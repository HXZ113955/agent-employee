package com.agentemployee.javaapi.task.repository;

import com.agentemployee.javaapi.task.model.*;
import com.agentemployee.javaapi.common.exception.*;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.support.TransactionTemplate;
import java.util.*;
import java.util.function.Consumer;

@Repository @Profile("mysql")
public class JdbcTaskRepository implements TaskRepository {
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transactions;
    private final ObjectMapper json = new ObjectMapper();
    private final com.agentemployee.javaapi.document.service.DocumentTaskCompletionService documents;
    public JdbcTaskRepository(JdbcTemplate jdbc, org.springframework.transaction.PlatformTransactionManager manager,
            com.agentemployee.javaapi.document.service.DocumentTaskCompletionService documents) {
        this.jdbc = jdbc; this.transactions = new TransactionTemplate(manager);
        this.documents = documents;
    }
    public void register(long id, long tenantId, long userId, UUID requestId) {
        // Ingestion tasks require document/version foreign keys and are created by DocumentService.
        throw new IllegalStateException("Persistent tasks must be created by a business use case");
    }
    public void locked(long id, Consumer<TaskRecord> action) {
        transactions.executeWithoutResult(tx -> {
            var rows = jdbc.query("SELECT id,tenant_id,created_by,request_id,status,progress_percent,last_event_sequence FROM task WHERE id=? FOR UPDATE",
                    (rs, n) -> {
                        var task = new TaskRecord(rs.getLong("id"), rs.getLong("tenant_id"),
                                rs.getLong("created_by"), UUID.fromString(rs.getString("request_id")));
                        task.status = TaskEvent.Status.valueOf(rs.getString("status"));
                        task.progress = rs.getInt("progress_percent");
                        task.sequence = rs.getLong("last_event_sequence");
                        return task;
                    }, id);
            if (rows.isEmpty()) throw new ApiException(ErrorCode.AUTHENTICATION_FAILED);
            var task = rows.getFirst();
            jdbc.query("SELECT event_json FROM task_event WHERE tenant_id=? AND task_id=?", (rs, n) -> {
                try {
                    TaskEvent event = json.readValue(rs.getString(1), TaskEvent.class);
                    task.events.put(event.eventId(), event);
                    return event;
                } catch (Exception ex) { throw new IllegalStateException("Invalid persisted task event"); }
            }, task.tenantId, id);
            long before = task.sequence;
            action.accept(task);
            if (before == task.sequence) return;
            TaskEvent event = task.events.values().stream().filter(e -> e.sequence() == task.sequence).findFirst().orElseThrow();
            String eventJson;
            try { eventJson = json.writeValueAsString(event); }
            catch (Exception ex) { throw new IllegalStateException("Cannot serialize task event"); }
            jdbc.update("INSERT INTO task_event(tenant_id,task_id,event_id,sequence,event_json) VALUES(?,?,?,?,?)",
                    task.tenantId, id, event.eventId().toString(), task.sequence, eventJson);
            jdbc.update("""
                    UPDATE task SET status=?,progress_percent=?,last_event_sequence=?,state_version=state_version+1,
                        error_code=?,error_message=?,started_at=COALESCE(started_at,CURRENT_TIMESTAMP(6)),
                        completed_at=IF(? IN ('SUCCESS','FAILED','CANCELLED'),CURRENT_TIMESTAMP(6),NULL)
                    WHERE tenant_id=? AND id=?
                    """, task.status.name(), task.progress, task.sequence, event.errorCode(), event.errorMessage(),
                    task.status.name(), task.tenantId, id);
            if (Set.of(TaskEvent.Status.SUCCESS, TaskEvent.Status.FAILED, TaskEvent.Status.CANCELLED).contains(task.status)) {
                var resource = jdbc.queryForMap("SELECT document_id,document_version_id FROM task WHERE tenant_id=? AND id=?", task.tenantId,id);
                if (resource.get("document_id") instanceof Number doc && resource.get("document_version_id") instanceof Number version)
                    documents.complete(task.tenantId, doc.longValue(), version.longValue(),
                            task.status == TaskEvent.Status.SUCCESS, event.indexVersion());
            }
        });
    }
}
