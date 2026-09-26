package com.agentemployee.javaapi.auth.service;

import com.agentemployee.javaapi.auth.model.AuthUser;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Small persistence boundary used by the foundation before the MySQL repository is introduced.
 * The public service only exposes immutable user records and never stores a raw password.
 */
@Service
public class UserAccountStore {

    private final AtomicLong sequence = new AtomicLong(1000);
    private final PasswordEncoder passwordEncoder;
    private final ConcurrentHashMap<Long, AuthUser> users = new ConcurrentHashMap<>();
    private final ConcurrentHashMap<String, Long> identifierIndex = new ConcurrentHashMap<>();

    public UserAccountStore(PasswordEncoder passwordEncoder) {
        this.passwordEncoder = passwordEncoder;
    }

    public Optional<AuthUser> findByIdentifier(String identifier) {
        Long id = identifierIndex.get(normalize(identifier));
        return id == null ? Optional.empty() : Optional.ofNullable(users.get(id));
    }

    public Optional<AuthUser> findById(long id) {
        return Optional.ofNullable(users.get(id));
    }

    public AuthUser findOrCreateByPhone(String phone) {
        String normalized = normalizePhone(phone);
        Long existingId = identifierIndex.get(normalized);
        if (existingId != null) {
            return users.get(existingId);
        }
        synchronized (this) {
            existingId = identifierIndex.get(normalized);
            if (existingId != null) {
                return users.get(existingId);
            }
            long id = sequence.incrementAndGet();
            AuthUser user = new AuthUser(id, normalized, null, null, AuthUser.Status.ACTIVE, Set.of());
            users.put(id, user);
            identifierIndex.put(normalized, id);
            return user;
        }
    }

    /** Registers a password for a phone account created through SMS login. */
    public AuthUser setPassword(String phone, String rawPassword) {
        AuthUser user = findOrCreateByPhone(phone);
        AuthUser updated = new AuthUser(user.id(), user.phone(), user.email(),
                passwordEncoder.encode(rawPassword), user.status(), user.authorities());
        users.put(user.id(), updated);
        return updated;
    }

    public boolean matchesPassword(AuthUser user, String rawPassword) {
        return user.passwordHash() != null && passwordEncoder.matches(rawPassword, user.passwordHash());
    }

    public AuthUser normalizeAndGet(AuthUser user) {
        return users.getOrDefault(user.id(), user);
    }

    private String normalize(String identifier) {
        return identifier.trim().toLowerCase(Locale.ROOT);
    }

    public String normalizePhone(String phone) {
        String normalized = phone.trim().replace(" ", "").replace("-", "");
        if (normalized.startsWith("+86") && normalized.length() == 14) {
            normalized = normalized.substring(3);
        }
        return normalized;
    }
}
