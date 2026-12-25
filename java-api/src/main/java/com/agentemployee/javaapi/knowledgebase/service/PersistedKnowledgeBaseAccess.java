package com.agentemployee.javaapi.knowledgebase.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service @Profile("mysql")
public class PersistedKnowledgeBaseAccess {
    private final JdbcTemplate jdbc;
    public PersistedKnowledgeBaseAccess(JdbcTemplate jdbc) { this.jdbc = jdbc; }
    public void require(JwtPrincipal principal, long kbId) {
        Integer count = jdbc.queryForObject("""
                SELECT COUNT(*) FROM knowledge_base k JOIN tenant_user m ON m.tenant_id=k.tenant_id AND m.user_id=?
                WHERE k.tenant_id=? AND k.id=? AND k.status='ACTIVE' AND k.deleted_at IS NULL
                AND m.member_status='ACTIVE' AND (k.owner_user_id=m.user_id OR k.default_visibility='TENANT'
                    OR EXISTS (SELECT 1 FROM knowledge_base_acl a WHERE a.tenant_id=k.tenant_id AND a.knowledge_base_id=k.id
                      AND (a.scope_type='TENANT' OR (a.scope_type='USER' AND a.principal_user_id=m.user_id)
                        OR (a.scope_type='DEPARTMENT' AND a.principal_department_id=m.department_id))))
                """, Integer.class, principal.userId(), principal.tenantId(), kbId);
        if (count == null || count != 1) throw new ApiException(ErrorCode.NOT_FOUND);
    }
}
