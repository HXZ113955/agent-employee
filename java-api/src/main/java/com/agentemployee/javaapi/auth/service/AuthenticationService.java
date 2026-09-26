package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.model.AuthTokenResponse;
import com.agentemployee.javaapi.auth.model.AuthUser;
import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import org.springframework.stereotype.Service;

/** Login, SMS login, refresh rotation and logout orchestration. */
@Service
public class AuthenticationService {

    private final UserAccountStore userAccountStore;
    private final SmsCodeService smsCodeService;
    private final JwtUtil jwtUtil;
    private final RefreshTokenStore refreshTokenStore;
    private final JwtProperties jwtProperties;

    public AuthenticationService(
            UserAccountStore userAccountStore,
            SmsCodeService smsCodeService,
            JwtUtil jwtUtil,
            RefreshTokenStore refreshTokenStore,
            JwtProperties jwtProperties) {
        this.userAccountStore = userAccountStore;
        this.smsCodeService = smsCodeService;
        this.jwtUtil = jwtUtil;
        this.refreshTokenStore = refreshTokenStore;
        this.jwtProperties = jwtProperties;
    }

    public AuthTokenResponse loginWithPassword(String identifier, String password) {
        AuthUser user = userAccountStore.findByIdentifier(identifier)
                .orElseThrow(this::authenticationFailed);
        if (!user.canAuthenticate() || !userAccountStore.matchesPassword(user, password)) {
            throw authenticationFailed();
        }
        return issueTokens(user);
    }

    public AuthTokenResponse loginWithSms(String phone, String code) {
        if (!smsCodeService.verify(phone, code)) {
            throw authenticationFailed();
        }
        AuthUser user = userAccountStore.findOrCreateByPhone(phone);
        if (!user.canAuthenticate()) {
            throw authenticationFailed();
        }
        return issueTokens(user);
    }

    public AuthTokenResponse refresh(String rawRefreshToken) {
        try {
            RefreshTokenStore.IssuedToken rotated = refreshTokenStore.rotate(rawRefreshToken);
            AuthUser user = userAccountStore.findById(rotated.userId())
                    .orElseThrow(this::authenticationFailed);
            return tokenResponse(user, rotated);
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

    private AuthTokenResponse issueTokens(AuthUser user) {
        return tokenResponse(user, refreshTokenStore.issue(user.id()));
    }

    private AuthTokenResponse tokenResponse(AuthUser user, RefreshTokenStore.IssuedToken refreshToken) {
        return new AuthTokenResponse(
                jwtUtil.generateAccessToken(user),
                refreshToken.value(),
                "Bearer",
                jwtProperties.getAccessTokenTtlSeconds(),
                new AuthTokenResponse.UserSummary(user.id(), user.phone(), user.email()));
    }

    private ApiException authenticationFailed() {
        return new ApiException(ErrorCode.AUTHENTICATION_FAILED,
                "The credentials are invalid or have expired.");
    }
}
