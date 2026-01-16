## 컴포넌트 상세

### Prometheus (메트릭 수집)

| 항목 | 설정 |
|------|------|
| 스크래핑 주기 | 15초 |
| Alert Rules | Alertmanager + Claude 혼합 |

#### prometheus.yml

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

alerting:
  alertmanagers:
    - static_configs:
        - targets: ['alertmanager:9093']

rule_files:
  - '/etc/prometheus/alert-rules.yml'

scrape_configs:
  - job_name: 'spring-app'
    metrics_path: '/actuator/prometheus'
    static_configs:
      - targets: ['spring-app:8080']
```

#### alert-rules.yml

```yaml
groups:
  - name: spring-app-alerts
    rules:
      - alert: HighCpuUsage
        expr: process_cpu_usage > 0.8
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "High CPU usage detected"

      - alert: HighMemoryUsage
        expr: jvm_memory_used_bytes{area="heap"} / jvm_memory_max_bytes{area="heap"} > 0.8
        for: 1m
        labels:
          severity: warning

      - alert: HighErrorRate
        expr: rate(http_server_requests_seconds_count{status=~"5.."}[1m]) / rate(http_server_requests_seconds_count[1m]) > 0.05
        for: 1m
        labels:
          severity: critical

      - alert: SlowResponseTime
        expr: histogram_quantile(0.99, rate(http_server_requests_seconds_bucket[1m])) > 2
        for: 1m
        labels:
          severity: warning
```