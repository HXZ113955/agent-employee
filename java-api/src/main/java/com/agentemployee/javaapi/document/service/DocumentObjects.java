package com.agentemployee.javaapi.document.service;

import io.minio.*;
import io.minio.http.Method;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Service;
import java.io.ByteArrayInputStream;
import java.util.concurrent.TimeUnit;

/** Java alone holds S3 credentials. Bucket provisioning is an infrastructure responsibility. */
@Service @Profile("mysql")
public class DocumentObjects {
    private final MinioClient client;
    private final String bucket;
    public DocumentObjects(@Value("${document.minio.endpoint:http://127.0.0.1:9000}") String endpoint,
                           @Value("${document.minio.access-key:}") String access,
                           @Value("${document.minio.secret-key:}") String secret,
                           @Value("${document.minio.bucket:documents}") String bucket) {
        this.bucket = bucket;
        this.client = MinioClient.builder().endpoint(endpoint)
                .credentials(access.isBlank() ? "unconfigured" : access, secret.isBlank() ? "unconfigured" : secret).build();
    }
    public void put(String key, byte[] data, String mime) {
        try {
            client.putObject(PutObjectArgs.builder().bucket(bucket).object(key)
                    .stream(new ByteArrayInputStream(data), data.length, -1).contentType(mime).build());
        } catch (Exception ex) { throw new com.agentemployee.javaapi.common.exception.ApiException(
                com.agentemployee.javaapi.common.exception.ErrorCode.UPSTREAM_TIMEOUT, "Object storage is unavailable."); }
    }
    public String download(String key) throws Exception {
        return client.getPresignedObjectUrl(GetPresignedObjectUrlArgs.builder().bucket(bucket).object(key)
                .method(Method.GET).expiry(5, TimeUnit.MINUTES).build());
    }
}
