package com.agentemployee.javaapi.task.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.*;
import com.agentemployee.javaapi.tenant.service.PersistedMembershipService;
import com.agentemployee.javaapi.knowledgebase.service.PersistedKnowledgeBaseAccess;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import java.util.Map;

@Service @Profile("mysql")
public class TaskQueryService {
    private final JdbcTemplate jdbc;
    private final PersistedMembershipService membership;
    private final PersistedKnowledgeBaseAccess access;
    public TaskQueryService(JdbcTemplate jdbc,PersistedMembershipService membership,PersistedKnowledgeBaseAccess access) {
        this.jdbc=jdbc;this.membership=membership;this.access=access;
    }
    public Map<String,Object> get(JwtPrincipal principal,long id) {
        membership.require(principal,"task:read");
        var rows=jdbc.queryForList("""
                SELECT id AS task_id,knowledge_base_id,document_id,status,progress_percent AS progress,
                  last_event_sequence AS sequence,request_id,dispatch_state FROM task
                WHERE tenant_id=? AND id=? AND created_by=?
                """,principal.tenantId(),id,principal.userId());
        if(rows.isEmpty()) throw new ApiException(ErrorCode.NOT_FOUND);
        var result=rows.getFirst();
        access.require(principal,((Number)result.get("knowledge_base_id")).longValue());
        return result;
    }
}
