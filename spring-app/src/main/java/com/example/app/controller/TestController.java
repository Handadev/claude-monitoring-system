package com.example.app.controller;

import org.springframework.context.annotation.Profile;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.List;

@RestController
@RequestMapping("/api")
@Profile({"dev", "test"})
public class TestController {

    @GetMapping("/normal")
    public String normal() {
        return "OK";
    }

    @GetMapping("/slow")
    public String slow() throws InterruptedException {
        Thread.sleep(3000);
        return "Slow OK";
    }

    @GetMapping("/error")
    public String error() {
        throw new RuntimeException("Simulated Error");
    }

    @GetMapping("/memory-leak")
    public String memoryLeak() {
        List<byte[]> leak = new ArrayList<>();
        for (int i = 0; i < 100; i++) {
            leak.add(new byte[1024 * 1024]);
        }
        return "Memory allocated";
    }
}