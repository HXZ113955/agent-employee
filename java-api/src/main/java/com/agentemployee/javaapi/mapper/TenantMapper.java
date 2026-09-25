package com.agentemployee.javaapi.mapper;

import com.agentemployee.javaapi.model.Tenant;

import java.util.Optional;

/** Persistence boundary for tenant metadata; implementations must enforce tenant scope. */
public interface TenantMapper {

    Optional<Tenant> findById(long tenantId);
}
