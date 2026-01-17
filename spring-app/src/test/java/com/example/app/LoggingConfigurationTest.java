package com.example.app;

import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

import static org.junit.jupiter.api.Assertions.*;

class LoggingConfigurationTest {

    private static final Path LOGBACK_CONFIG_PATH = Paths.get("src/main/resources/logback-spring.xml");

    @Test
    void logbackSpringXmlShouldExist() {
        assertTrue(Files.exists(LOGBACK_CONFIG_PATH),
            "logback-spring.xml 파일이 존재해야 합니다: " + LOGBACK_CONFIG_PATH);
    }

    @Test
    void logbackConfigShouldHaveJsonFileAppender() throws IOException {
        String content = Files.readString(LOGBACK_CONFIG_PATH);

        assertTrue(content.contains("RollingFileAppender"),
            "RollingFileAppender가 설정되어 있어야 합니다");
        assertTrue(content.contains("net.logstash.logback.encoder.LogstashEncoder"),
            "LogstashEncoder가 설정되어 있어야 JSON 포맷 로그가 출력됩니다");
    }

    @Test
    void logbackConfigShouldHaveCorrectLogPath() throws IOException {
        String content = Files.readString(LOGBACK_CONFIG_PATH);

        assertTrue(content.contains("/var/log/app"),
            "기본 로그 경로가 /var/log/app으로 설정되어야 합니다");
        assertTrue(content.contains("application.log"),
            "로그 파일명이 application.log여야 합니다");
    }

    @Test
    void logbackConfigShouldHaveDockerProfile() throws IOException {
        String content = Files.readString(LOGBACK_CONFIG_PATH);

        assertTrue(content.contains("springProfile name=\"docker\""),
            "docker 프로파일 설정이 있어야 합니다");
        assertTrue(content.contains("JSON_FILE"),
            "docker 프로파일에서 JSON_FILE appender를 사용해야 합니다");
    }

    @Test
    void logbackConfigShouldHaveTimestampSettings() throws IOException {
        String content = Files.readString(LOGBACK_CONFIG_PATH);

        assertTrue(content.contains("timestampPattern"),
            "타임스탬프 패턴이 설정되어 있어야 합니다");
        assertTrue(content.contains("timezone") && content.contains("UTC"),
            "타임존이 UTC로 설정되어 있어야 합니다");
    }

    @Test
    void logbackConfigShouldHaveRollingPolicy() throws IOException {
        String content = Files.readString(LOGBACK_CONFIG_PATH);

        assertTrue(content.contains("TimeBasedRollingPolicy"),
            "TimeBasedRollingPolicy가 설정되어 있어야 합니다");
        assertTrue(content.contains("maxHistory"),
            "maxHistory가 설정되어 있어야 합니다");
    }
}
