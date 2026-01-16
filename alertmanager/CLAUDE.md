## 컴포넌트 상세

### Alertmanager (알림 관리)

| 항목 | 설정 |
|------|------|
| 역할 | Prometheus 알림을 수신하여 그룹화/라우팅 |
| 포트 | 9093 |
| 알림 대상 | Monitor Agent (webhook) |

#### alertmanager.yml

```yaml
global:
  resolve_timeout: 5m

route:
  group_by: ['alertname', 'severity']
  group_wait: 10s
  group_interval: 10s
  repeat_interval: 1h
  receiver: 'monitor-agent'

  routes:
    - match:
        severity: critical
      receiver: 'monitor-agent'
      group_wait: 0s
    - match:
        severity: warning
      receiver: 'monitor-agent'

receivers:
  - name: 'monitor-agent'
    webhook_configs:
      - url: 'http://monitor-agent:8000/webhook/alertmanager'
        send_resolved: true

inhibit_rules:
  - source_match:
      severity: 'critical'
    target_match:
      severity: 'warning'
    equal: ['alertname']
```

#### 설정 설명

| 설정 | 설명 |
|------|------|
| `group_by` | 동일한 alertname과 severity로 알림 그룹화 |
| `group_wait` | 그룹 내 첫 알림 후 대기 시간 (추가 알림 수집) |
| `group_interval` | 그룹에 새 알림 추가 시 대기 시간 |
| `repeat_interval` | 동일 알림 재전송 간격 |
| `send_resolved` | 알림 해제 시에도 알림 전송 |
| `inhibit_rules` | critical 알림 발생 시 동일 alertname의 warning 억제 |

#### Prometheus 연동

Prometheus의 `prometheus.yml`에서 Alertmanager 주소 설정:

```yaml
alerting:
  alertmanagers:
    - static_configs:
        - targets: ['alertmanager:9093']
```

#### 알림 흐름

```
Prometheus (alert-rules.yml)
         │
         ▼ 알림 발생
    Alertmanager
         │
         ├── 그룹화 (group_by)
         ├── 중복 제거 (inhibit_rules)
         └── 라우팅 (routes)
                │
                ▼ webhook POST
         Monitor Agent
```
