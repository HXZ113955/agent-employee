package com.agentemployee.javaapi;

import com.agentemployee.javaapi.rag.client.RagDocumentClient;
import com.agentemployee.javaapi.task.service.TaskDispatchService;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.CopyOnWriteArrayList;
import static org.junit.jupiter.api.Assertions.*;

class RagDocumentClientTests {
    @Test void smallIdentifiersStillProduceValidStableIdempotencyHeadersOverHttp() throws Exception {
        var keys = new CopyOnWriteArrayList<String>();
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String requestId = UUID.randomUUID().toString();
        server.createContext("/rag/documents", exchange -> {
            String key = exchange.getRequestHeaders().getFirst("Idempotency-Key");
            keys.add(key);
            exchange.getRequestBody().readAllBytes();
            byte[] response = ("{\"accepted\":true,\"task_id\":1,\"request_id\":\"" + requestId + "\"}").getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(key.length() >= 16 && key.length() <= 128 ? 202 : 400, response.length);
            exchange.getResponseBody().write(response);
            exchange.close();
        });
        server.start();
        try {
            var client = new RagDocumentClient("http://127.0.0.1:" + server.getAddress().getPort());
            assertTrue(client.dispatch("synthetic-test-token", TaskDispatchService.dispatchKey(1,1), requestId, Map.of("task_id",1)));
            assertTrue(client.dispatch("new-synthetic-test-token", TaskDispatchService.dispatchKey(1,1), requestId, Map.of("task_id",1)));
            assertEquals(keys.get(0), keys.get(1));
        } finally { server.stop(0); }
    }

    @Test void acceptedStatusWithWrongTaskAcknowledgementIsNotDispatchSuccess() throws Exception {
        var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        String requestId = UUID.randomUUID().toString();
        server.createContext("/rag/documents", exchange -> {
            exchange.getRequestBody().readAllBytes();
            byte[] response = ("{\"accepted\":true,\"task_id\":2,\"request_id\":\"" + requestId + "\"}").getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(202,response.length);
            exchange.getResponseBody().write(response);
            exchange.close();
        });
        server.start();
        try {
            var client = new RagDocumentClient("http://127.0.0.1:" + server.getAddress().getPort());
            assertFalse(client.dispatch("synthetic-test-token", TaskDispatchService.dispatchKey(1,1), requestId, Map.of("task_id",1)));
        } finally { server.stop(0); }
    }
}
