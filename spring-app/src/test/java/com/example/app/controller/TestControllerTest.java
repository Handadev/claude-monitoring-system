package com.example.app.controller;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@WebMvcTest(TestController.class)
class TestControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    @DisplayName("GET /api/normal - 정상 응답 반환")
    void shouldReturnOkForNormalEndpoint() throws Exception {
        mockMvc.perform(get("/api/normal"))
                .andExpect(status().isOk())
                .andExpect(content().string("OK"));
    }

    @Test
    @DisplayName("GET /api/slow - 지연 후 응답 반환")
    void shouldReturnSlowOkForSlowEndpoint() throws Exception {
        mockMvc.perform(get("/api/slow"))
                .andExpect(status().isOk())
                .andExpect(content().string("Slow OK"));
    }

    @Test
    @DisplayName("GET /api/error - 500 에러 반환")
    void shouldReturn500ForErrorEndpoint() throws Exception {
        mockMvc.perform(get("/api/error"))
                .andExpect(status().isInternalServerError());
    }

    @Test
    @DisplayName("GET /api/memory-leak - 메모리 할당 후 응답 반환")
    void shouldReturnMemoryAllocatedForMemoryLeakEndpoint() throws Exception {
        mockMvc.perform(get("/api/memory-leak"))
                .andExpect(status().isOk())
                .andExpect(content().string("Memory allocated"));
    }
}
