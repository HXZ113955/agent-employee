package com.agentemployee.javaapi.document.controller;

import com.agentemployee.javaapi.auth.model.JwtPrincipal;
import com.agentemployee.javaapi.common.ApiResponse;
import com.agentemployee.javaapi.common.config.RequestIdFilter;
import com.agentemployee.javaapi.document.service.DocumentService;
import com.agentemployee.javaapi.document.service.DocumentUploadValidation;
import jakarta.validation.constraints.Positive;
import org.springframework.context.annotation.Profile;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import jakarta.servlet.http.HttpServletRequest;

@RestController @Profile("mysql")
public class DocumentController {
    private final DocumentService service;
    public DocumentController(DocumentService service) { this.service=service; }
    @PostMapping(value="/api/v1/documents",consumes="multipart/form-data") @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<DocumentService.UploadResult> upload(@AuthenticationPrincipal JwtPrincipal principal,
            @Positive @RequestParam("knowledge_base_id") long kbId, @RequestParam(required=false) String title,
            @RequestParam MultipartFile file, @RequestHeader(value="Idempotency-Key",required=false) String key,
            HttpServletRequest request) throws java.io.IOException {
        DocumentUploadValidation.validate(kbId, title, file.getOriginalFilename(), file.getSize(), key);
        return ApiResponse.success(String.valueOf(request.getAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE)),
                service.upload(principal,kbId,title,file.getOriginalFilename(),file.getBytes(),key));
    }
}
