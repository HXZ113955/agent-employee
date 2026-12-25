package com.agentemployee.javaapi;

import org.junit.jupiter.api.Assertions;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@org.springframework.test.context.ActiveProfiles("test")
@SpringBootTest
@AutoConfigureMockMvc
class JavaApiApplicationTests {

	@Autowired
	private MockMvc mockMvc;

	@Test
	void contextLoads() {
	}

	@Test
	void healthEndpointUsesLayeredResponseContract() throws Exception {
		mockMvc.perform(get("/api/v1/health").header("X-Request-Id", "test-request-1"))
				.andExpect(status().isOk())
				.andExpect(header().string("X-Request-Id", "test-request-1"))
				.andExpect(jsonPath("$.request_id").value("test-request-1"))
				.andExpect(jsonPath("$.code").value("OK"))
				.andExpect(jsonPath("$.message").value("Success"))
				.andExpect(jsonPath("$.data.status").value("UP"));
	}

	@Test
	void invalidRequestIdIsReplacedWithGeneratedIdentifier() throws Exception {
		String responseRequestId = mockMvc.perform(get("/api/v1/health").header("X-Request-Id", "not valid"))
				.andExpect(status().isOk())
				.andReturn()
				.getResponse()
				.getHeader("X-Request-Id");

		Assertions.assertNotNull(responseRequestId);
		Assertions.assertTrue(responseRequestId.matches("[A-Za-z0-9._:-]{1,128}"));
	}

}
