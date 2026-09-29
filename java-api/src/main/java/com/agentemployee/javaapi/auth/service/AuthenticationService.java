package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.model.AuthTokenResponse;
import com.agentemployee.javaapi.auth.model.AuthUser;
import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.tenant.model.TenantMembership;
import com.agentemployee.javaapi.tenant.service.TenantMembershipStore;
import org.springframework.stereotype.Service;

/** Login, SMS login, refresh rotation and logout orchestration. */
@Service
public class AuthenticationService {

    private final UserAccountStore userAccountStore;
    private final SmsCodeService smsCodeService;
    private final JwtUtil jwtUtil;
    private final RefreshTokenStore refreshTokenStore;
    private final JwtProperties jwtProperties;
    private final TenantMembershipStore tenantMembershipStore;

    public AuthenticationService(
            UserAccountStore userAccountStore,
            SmsCodeService smsCodeService,
            JwtUtil jwtUtil,
            RefreshTokenStore refreshTokenStore,
            JwtProperties jwtProperties,
            TenantMembershipStore tenantMembershipStore) {
        this.userAccountStore = userAccountStore;
        this.smsCodeService = smsCodeService;
        this.jwtUtil = jwtUtil;
        this.refreshTokenStore = refreshTokenStore;
        this.jwtProperties = jwtProperties;
        this.tenantMembershipStore = tenantMembershipStore;
    }

    public AuthTokenResponse loginWithPassword(String identifier, String password) {
        return loginWithPassword(identifier, password, null);
    }

    public AuthTokenResponse loginWithPassword(String identifier, String password, Long requestedTenantId) {
        AuthUser user = userAccountStore.findByIdentifier(identifier)
                .orElseThrow(this::authenticationFailed);
        if (!user.canAuthenticate() || !userAccountStore.matchesPassword(user, password)) {
            throw authenticationFailed();
        }
        return issueTokens(user, resolveTenant(user, requestedTenantId));
    }

    public AuthTokenResponse loginWithSms(String phone, String code) {
        return loginWithSms(phone, code, null);
    }

    public AuthTokenResponse loginWithSms(String phone, String code, Long requestedTenantId) {
        if (!smsCodeService.verify(phone, code)) {
            throw authenticationFailed();
        }
        AuthUser user = userAccountStore.findOrCreateByPhone(phone);
        if (!user.canAuthenticate()) {
            throw authenticationFailed();
        }
        return issueTokens(user, resolveTenant(user, requestedTenantId));
    }

    public AuthTokenResponse refresh(String rawRefreshToken) {
        try {
            RefreshTokenStore.IssuedToken rotated = refreshTokenStore.rotate(rawRefreshToken);
            AuthUser user = userAccountStore.findById(rotated.userId())
                    .orElseThrow(this::authenticationFailed);
            TenantMembership membership = resolveTenant(user, rotated.tenantId());
            return tokenResponse(user, rotated, membership.tenantId());
        } catch (RefreshTokenStore.InvalidRefreshTokenException exception) {
            throw authenticationFailed();
        }
    }

    /** Revokes all sessions for the authenticated user, making logout effective immediately. */
    public void logout(JwtPrincipal principal) {
        refreshTokenStore.revokeUser(principal.userId());
    }

    public void logoutRefreshToken(String rawRefreshToken) {
        refreshTokenStore.revoke(rawRefreshToken);
    }

    private AuthTokenResponse issueTokens(AuthUser user, TenantMembership membership) {
        return tokenResponse(user, refreshTokenStore.issue(user.id(), membership.tenantId()), membership.tenantId());
    }

    private AuthTokenResponse tokenResponse(
            AuthUser user, RefreshTokenStore.IssuedToken refreshToken, Long tenantId) {
        AuthUser tokenUser = new AuthUser(
                user.id(), user.phone(), user.email(), user.passwordHash(), user.status(),
                tenantMembershipStore.permissions(tenantId, user.id()));
        return new AuthTokenResponse(
                jwtUtil.generateAccessToken(tokenUser, tenantId),
                refreshToken.value(),
                "Bearer",
                jwtProperties.getAccessTokenTtlSeconds(),
                new AuthTokenResponse.UserSummary(user.id(), user.phone(), user.email(), tenantId));
    }

    private TenantMembership resolveTenant(AuthUser user, Long requestedTenantId) {
        try {
            return tenantMembershipStore.resolveForUser(user.id(), requestedTenantId);
        } catch (IllegalArgumentException exception) {
            throw new ApiException(ErrorCode.FORBIDDEN, exception.getMessage());
        }
    }

    private ApiException authenticationFailed() {
        return new ApiException(ErrorCode.AUTHENTICATION_FAILED,
                "The credentials are invalid or have expired.");
    }
}
