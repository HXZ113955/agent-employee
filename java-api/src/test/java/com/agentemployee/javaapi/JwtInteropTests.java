package com.agentemployee.javaapi;

import com.agentemployee.javaapi.auth.config.JwtProperties;
import com.agentemployee.javaapi.auth.service.JwtUtil;
import org.junit.jupiter.api.Test;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.assertEquals;

/** Cross-runtime fixtures use disposable test secrets and are written only to ignored target/. */
class JwtInteropTests {
    @Test void exchangeServiceIdentitiesWithPython() throws Exception {
        var p = new JwtProperties();
        p.getUser().setSecret("user-test-key-012345678901234567890123456789");
        p.getService().setSecret("j2p-test-key-0123456789012345678901234567890");
        p.getCallback().setSecret("p2j-test-key-0123456789012345678901234567890");
        var util = new JwtUtil(p);
        var method = JwtUtil.class.getDeclaredMethod("initialize");
        method.setAccessible(true);
        method.invoke(util);
        var requestId = UUID.randomUUID().toString();
        var token = util.generateServiceToken(new JwtUtil.ServiceTokenRequest(
                "python-rag", requestId, 1L, 2L, List.of(3L), List.of(8L),
                Set.of("rag:retrieve"), UUID.randomUUID().toString()));
        Files.writeString(Path.of("target/interop-j2p.txt"), requestId + "\n" + token);
        var fixture = System.getProperty("python.callback.fixture", "");
        if (!fixture.isBlank()) {
            var lines = Files.readAllLines(Path.of(fixture));
            var claims = util.parseCallbackToken(lines.get(1), lines.get(0), 1L, 2L);
            assertEquals("python-rag", claims.getIssuer());
        }
    }
}
