package com.agentemployee.javaapi.rag.client;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.Map;

/** HTTP adapter to the Python RAG service; parsing, retrieval, and generation live in Python. */
@Component @Profile("mysql")
public class RagDocumentClient {
    private final URI endpoint;
    private final HttpClient client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5))
            .followRedirects(HttpClient.Redirect.NEVER).build();
    private final ObjectMapper json=new ObjectMapper();
    public RagDocumentClient(@Value("${rag.base-url:http://127.0.0.1:8000}") String base) {
        endpoint=URI.create(base+"/rag/documents");
    }
    public boolean dispatch(String token, String key, String requestId, Map<String,Object> payload) throws Exception {
        var request=HttpRequest.newBuilder(endpoint).timeout(Duration.ofSeconds(10))
                .header("Authorization","Bearer "+token).header("Idempotency-Key",key)
                .header("X-Request-Id",requestId).header("Content-Type","application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(payload))).build();
        var response=client.send(request,HttpResponse.BodyHandlers.ofString());
        if(response.statusCode()!=202) return false;
        var ack=json.readTree(response.body());
        return ack.path("accepted").asBoolean(false) && requestId.equals(ack.path("request_id").asText())
                && ack.path("task_id").asLong(-1)==((Number)payload.get("task_id")).longValue();
    }
}
