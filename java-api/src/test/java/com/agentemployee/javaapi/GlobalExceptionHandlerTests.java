package com.agentemployee.javaapi;

import com.agentemployee.javaapi.common.config.RequestIdFilter;
import com.agentemployee.javaapi.common.exception.ApiException;
import com.agentemployee.javaapi.common.exception.ErrorCode;
import com.agentemployee.javaapi.common.exception.GlobalExceptionHandler;
import com.agentemployee.javaapi.common.ApiResponse;
import jakarta.servlet.http.HttpServletRequest;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.http.ResponseEntity;

import static org.junit.jupiter.api.Assertions.assertEquals;

class GlobalExceptionHandlerTests {

    @Test
    void apiExceptionUsesEnglishErrorContract() {
        HttpServletRequest request = new MockHttpServletRequest();
        request.setAttribute(RequestIdFilter.REQUEST_ID_ATTRIBUTE, "exception-test");

        ResponseEntity<ApiResponse<Void>> response = new GlobalExceptionHandler()
                .handleApiException(new ApiException(ErrorCode.FORBIDDEN), request);

        assertEquals(403, response.getStatusCode().value());
        assertEquals("exception-test", response.getBody().requestId());
        assertEquals("FORBIDDEN", response.getBody().code());
        assertEquals("You do not have permission to perform this action.", response.getBody().message());
        assertEquals(null, response.getBody().data());
    }
}
