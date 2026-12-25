package com.agentemployee.javaapi.document.service;

import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;

/** Upload metadata checks performed before reading bytes or touching persisted business state. */
public final class DocumentUploadValidation {
    public static final int MAX_FILENAME_LENGTH = 255;
    public static final long MAX_FILE_BYTES = 20L * 1024 * 1024;

    private DocumentUploadValidation() {
    }

    public static void validate(long knowledgeBaseId, String title, String filename, long size, String key) {
        if (knowledgeBaseId <= 0 || key == null || !key.matches("[A-Za-z0-9._:-]{16,128}")
                || size <= 0 || size > MAX_FILE_BYTES
                || filename == null || filename.codePointCount(0, filename.length()) > MAX_FILENAME_LENGTH
                || !filename.matches("[^/\\\\\\p{Cc}]+\\.(?i:pdf|docx|md|txt)")
                || (title != null && (title.isBlank() || title.length() > 512))) {
            throw new ApiException(ErrorCode.BAD_REQUEST);
        }
    }
}
