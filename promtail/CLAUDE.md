## 컴포넌트 상세

### promtail

#### promtail-config.yml

```yaml
server:
  http_listen_port: 9080
  grpc_listen_port: 0

positions:
  filename: /tmp/positions.yaml

clients:
  - url: http://loki:3100/loki/api/v1/push

scrape_configs:
  - job_name: spring-app
    static_configs:
      - targets:
          - localhost
        labels:
          job: spring-app
          __path__: /var/log/app/*.log
    pipeline_stages:
      # Stage 1: JSON 파싱 (JMESPath에서 @문자는 큰따옴표로 감싸야 함)
      - json:
          expressions:
            timestamp: '"@timestamp"'
            level: level
            message: message
            logger: logger_name
            thread: thread_name
      # Stage 2: Timestamp 파싱 (ISO8601 형식)
      - timestamp:
          source: timestamp
          format: RFC3339Nano
      # Stage 3: Labels 추출
      - labels:
          level:
          logger:
```

> **주의**: JMESPath 표현식에서 `@` 문자는 특수 문자이므로 `'"@timestamp"'` 형태로 사용해야 합니다.
> 외부 작은따옴표는 YAML용, 내부 큰따옴표는 JMESPath 문자열 리터럴용입니다.
