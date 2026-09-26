package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.config.AuthProperties;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.security.SecureRandom;

/** SMS verification-code use case. The provider boundary can be replaced without changing auth APIs. */
@Service
public class SmsCodeService {

    private static final Logger LOGGER = LoggerFactory.getLogger(SmsCodeService.class);
    private static final SecureRandom RANDOM = new SecureRandom();
    private final AuthProperties properties;
    private final UserAccountStore userAccountStore;

    public SmsCodeService(AuthProperties properties, UserAccountStore userAccountStore) {
        this.properties = properties;
        this.userAccountStore = userAccountStore;
    }

    public SendResult send(String rawPhone) {
        if (!properties.isEnabled()) {
            throw new ApiException(ErrorCode.BAD_REQUEST, "SMS authentication is disabled.");
        }
        String phone = normalize(rawPhone);
        if (SmsCodeCache.isLocked(phone)) {
            throw new ApiException(ErrorCode.RATE_LIMITED,
                    "Too many invalid verification attempts. Try again in "
                            + SmsCodeCache.getLockSeconds(phone) + " seconds.");
        }
        long cooldown = SmsCodeCache.getCooldown(phone);
        if (cooldown > 0) {
            throw new ApiException(ErrorCode.RATE_LIMITED,
                    "Please wait " + cooldown + " seconds before requesting another code.");
        }
        String code = properties.getFixedCode() == null || properties.getFixedCode().isBlank()
                ? String.format("%06d", RANDOM.nextInt(1_000_000))
                : properties.getFixedCode();
        SmsCodeCache.put(phone, code);
        // Do not log the OTP. A real deployment should call the configured SMS provider here.
        LOGGER.info("SMS verification code accepted for delivery to {}", mask(phone));
        return new SendResult(60);
    }

    public boolean verify(String rawPhone, String code) {
        return SmsCodeCache.verify(normalize(rawPhone), code);
    }

    public String normalize(String phone) {
        return userAccountStore.normalizePhone(phone);
    }

    private String mask(String phone) {
        if (phone.length() <= 4) {
            return "****";
        }
        return phone.substring(0, 3) + "****" + phone.substring(phone.length() - 2);
    }

    public record SendResult(long cooldownSeconds) {
    }
}
