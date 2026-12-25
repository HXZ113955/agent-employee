package com.agentemployee.javaapi.tenant.service;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.*;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

/** Persisted authorization boundary for the document/task slice; never trusts JWT scope alone. */
@Service @Profile("mysql")
public class PersistedMembershipService {
    private final JdbcTemplate jdbc;
    public PersistedMembershipService(JdbcTemplate jdbc) { this.jdbc = jdbc; }
    public void require(JwtPrincipal principal, String permission) {
        if (principal == null || principal.tenantId() == null) throw new ApiException(ErrorCode.FORBIDDEN);
        Integer count = jdbc.queryForObject("""
                SELECT COUNT(*) FROM tenant_user m JOIN tenant t ON t.id=m.tenant_id
                JOIN app_user u ON u.id=m.user_id
                WHERE m.tenant_id=? AND m.user_id=? AND m.member_status='ACTIVE'
                  AND t.status='ACTIVE' AND t.deleted_at IS NULL AND u.status='ACTIVE'
                  AND EXISTS (SELECT 1 FROM user_role ur JOIN role_permission rp
                    ON rp.tenant_id=ur.tenant_id AND rp.role_id=ur.role_id
                    JOIN permission p ON p.id=rp.permission_id
                    WHERE ur.tenant_id=m.tenant_id AND ur.user_id=m.user_id AND p.code=?)
                """, Integer.class, principal.tenantId(), principal.userId(), permission);
        if (count == null || count != 1) throw new ApiException(ErrorCode.FORBIDDEN);
    }
}
