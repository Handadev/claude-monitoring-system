## 구현 규칙 (필수)

### TDD 기반 개발 원칙

이 컴포넌트의 모든 구현 작업은 **반드시** 아래 TDD 사이클을 따라야 한다.

#### Red-Green-Refactor 사이클

```
1. RED: 실패하는 테스트 먼저 작성
   └── 구현하려는 기능의 테스트 코드를 먼저 작성
   └── 테스트 실행 → 반드시 실패 확인

2. GREEN: 테스트를 통과하는 최소한의 코드 작성
   └── 오직 테스트를 통과시키기 위한 코드만 작성
   └── 불필요한 추가 구현 금지
   └── 테스트 실행 → 통과 확인

3. REFACTOR: 코드 개선 (테스트 유지)
   └── 중복 제거, 가독성 개선
   └── 테스트는 계속 통과해야 함
```

#### 작업 절차

1. **테스트 먼저**: 기능 구현 전 테스트 클래스/메서드 작성
2. **실패 확인**: `./gradlew test` 실행하여 테스트 실패 확인
3. **최소 구현**: 테스트 통과에 필요한 최소한의 코드만 작성
4. **통과 확인**: `./gradlew test` 실행하여 테스트 통과 확인
5. **리팩토링**: 필요시 코드 정리 (테스트 통과 상태 유지)

#### 금지 사항

- 테스트 없이 프로덕션 코드 작성 금지
- 테스트 범위를 벗어나는 "미리" 구현 금지
- 테스트 실패 상태에서 다음 기능으로 넘어가기 금지
- 테스트를 통과시키기 위해 테스트 코드 수정 금지 (버그 수정 제외)

#### 테스트 작성 기준

| 계층 | 테스트 방식 | 예시 |
|------|------------|------|
| Controller | `@WebMvcTest` + MockMvc | HTTP 요청/응답 검증 |
| Service | `@ExtendWith(MockitoExtension.class)` | 비즈니스 로직 단위 테스트 |
| Repository | `@DataJpaTest` | 데이터 접근 테스트 |
| 통합 | `@SpringBootTest` | 전체 흐름 검증 |

#### 테스트 실행 명령어

```bash
# 전체 테스트
./gradlew test

# 특정 테스트 클래스
./gradlew test --tests "TestControllerTest"

# 특정 테스트 메서드
./gradlew test --tests "TestControllerTest.shouldReturnOkForNormalEndpoint"
```

---

## 컴포넌트 상세

### Spring Boot 웹 서버

| 항목 | 설정 |
|------|------|
| Spring Boot | 4.0.1 |
| Java | 21 |
| 빌드 도구 | Gradle Groovy |
| 로그 포맷 | JSON (Logback) |
| 메트릭 | Actuator 기본 제공 |

#### 의존성

```groovy
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-web'
    implementation 'org.springframework.boot:spring-boot-starter-actuator'
    implementation 'io.micrometer:micrometer-registry-prometheus'

    // JSON 로깅
    implementation 'net.logstash.logback:logstash-logback-encoder:7.4'

    // 테스트 (TDD 필수)
    testImplementation 'org.springframework.boot:spring-boot-starter-test'
    testImplementation 'org.mockito:mockito-core'
}
```

#### application.yml

```yaml
spring:
  application:
    name: spring-app

management:
  endpoints:
    web:
      exposure:
        include: health, info, prometheus, metrics
  endpoint:
    health:
      show-details: always
    prometheus:
      enabled: true
  metrics:
    tags:
      application: ${spring.application.name}

logging:
  level:
    root: INFO
  file:
    name: /var/log/app/application.log
```

#### logback-spring.xml (JSON 포맷)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<configuration>
    <appender name="JSON_FILE" class="ch.qos.logback.core.rolling.RollingFileAppender">
        <file>/var/log/app/application.log</file>
        <encoder class="net.logstash.logback.encoder.LogstashEncoder"/>
        <rollingPolicy class="ch.qos.logback.core.rolling.TimeBasedRollingPolicy">
            <fileNamePattern>/var/log/app/application.%d{yyyy-MM-dd}.log</fileNamePattern>
            <maxHistory>7</maxHistory>
        </rollingPolicy>
    </appender>

    <root level="INFO">
        <appender-ref ref="JSON_FILE"/>
    </root>
</configuration>
```

#### spring boot 테스트용 API

```java
@RestController
@RequestMapping("/api")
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
```

#### GlobalExceptionHandler (전역 예외 처리)

모든 미처리 예외를 로그 파일에 스택 트레이스와 함께 기록합니다.
Monitor Agent가 Loki에서 에러 로그를 수집하고 코드 수정 제안을 생성할 수 있게 합니다.

```java
@RestControllerAdvice
public class GlobalExceptionHandler {
    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(Exception.class)
    public ResponseEntity<Map<String, Object>> handleException(Exception ex) {
        // 스택 트레이스를 포함하여 에러 로그 기록
        log.error("Unhandled exception occurred: {}", ex.getMessage(), ex);

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("timestamp", Instant.now().toString());
        body.put("error", "Internal Server Error");
        body.put("message", ex.getMessage());

        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(body);
    }
}
```

> **참고**: `log.error("...", ex.getMessage(), ex)`에서 마지막 `ex` 인자가
> Logback의 LogstashEncoder에 의해 `stack_trace` 필드로 JSON에 포함됩니다.