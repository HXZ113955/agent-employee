package com.agentemployee.javaapi.auth.service;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 短信验证码缓存（开发环境用 ConcurrentHashMap + TTL，生产环境切 Redis）
 */
public class SmsCodeCache {

    /** 验证码有效期（毫秒），默认 5 分钟 */
    private static final long TTL_MS = 5 * 60 * 1000;

    /** 发送间隔（毫秒），默认 60 秒 */
    private static final long COOLDOWN_MS = 60 * 1000;

    /** 最大错误次数 */
    private static final int MAX_ERRORS = 5;

    /** 锁定时间（毫秒），默认 10 分钟 */
    private static final long LOCK_MS = 10 * 60 * 1000;

    private static final Map<String, Entry> CACHE = new ConcurrentHashMap<>();
    private static final Map<String, Long> LAST_SEND = new ConcurrentHashMap<>();
    private static final Map<String, ErrorState> ERRORS = new ConcurrentHashMap<>();

    private static class Entry {
        final String code;
        final long expireAt;

        Entry(String code, long expireAt) {
            this.code = code;
            this.expireAt = expireAt;
        }

        boolean isExpired() {
            return System.currentTimeMillis() > expireAt;
        }
    }

    private static class ErrorState {
        int count;
        long lockedUntil;

        ErrorState() {
            this.count = 0;
            this.lockedUntil = 0;
        }
    }

    /**
     * 保存验证码，同时记录发送时间并重置错误计数
     */
    public static void put(String phone, String code) {
        LAST_SEND.put(phone, System.currentTimeMillis());
        CACHE.put(phone, new Entry(code, System.currentTimeMillis() + TTL_MS));
        ERRORS.remove(phone);
    }

    /**
     * 返回剩余冷却秒数，0 表示可以发送
     */
    public static long getCooldown(String phone) {
        Long last = LAST_SEND.get(phone);
        if (last == null) return 0;
        long remaining = COOLDOWN_MS - (System.currentTimeMillis() - last);
        return remaining > 0 ? (remaining + 999) / 1000 : 0;
    }

    /**
     * 是否被锁定（错误次数过多）
     */
    public static boolean isLocked(String phone) {
        ErrorState state = ERRORS.get(phone);
        if (state == null) return false;
        if (state.lockedUntil > 0 && System.currentTimeMillis() < state.lockedUntil) return true;
        // lockedUntil=0 说明只是计错未锁定，不删除；>0 且已过期才删
        if (state.lockedUntil > 0) {
            ERRORS.remove(phone);
        }
        return false;
    }

    /**
     * 返回锁定剩余秒数，0 表示未锁定
     */
    public static long getLockSeconds(String phone) {
        ErrorState state = ERRORS.get(phone);
        if (state == null || state.lockedUntil == 0) return 0;
        long remaining = state.lockedUntil - System.currentTimeMillis();
        return remaining > 0 ? (remaining + 999) / 1000 : 0;
    }

    /**
     * 校验验证码，错误时自动累加计数并锁定
     */
    public static boolean verify(String phone, String code) {
        if (isLocked(phone) || code == null || code.isBlank()) {
            return false;
        }
        Entry entry = CACHE.get(phone);
        if (entry == null) {
            recordError(phone);
            return false;
        }
        if (entry.isExpired()) {
            CACHE.remove(phone);
            LAST_SEND.remove(phone);
            return false;
        }
        if (!entry.code.equals(code)) {
            recordError(phone);
            return false;
        }
        // 验证成功，清除错误计数
        CACHE.remove(phone);
        ERRORS.remove(phone);
        return true;
    }

    private static void recordError(String phone) {
        ErrorState state = ERRORS.computeIfAbsent(phone, k -> new ErrorState());
        state.count++;
        if (state.count >= MAX_ERRORS) {
            state.lockedUntil = System.currentTimeMillis() + LOCK_MS;
        }
    }

    public static void remove(String phone) {
        CACHE.remove(phone);
        LAST_SEND.remove(phone);
        ERRORS.remove(phone);
    }
}
