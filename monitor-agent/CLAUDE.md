## 컴포넌트 상세

### Monitor Agent (핵심)

| 항목 | 설정 |
|------|------|
| 언어 | Python |
| 분석 주기 | 1분 |
| 상태 저장 | SQLite |
| 헬스체크 | 자체 장애 알림 |

#### 디렉토리 구조

```
monitor-agent/
├── Dockerfile
├── requirements.txt
├── config/
│   └── settings.yml
├── prompts/
│   ├── classify.yml
│   └── analyze.yml
├── src/
│   ├── main.py
│   ├── collectors/
│   │   ├── __init__.py
│   │   ├── prometheus.py
│   │   └── loki.py
│   ├── analyzers/
│   │   ├── __init__.py
│   │   └── claude.py
│   ├── filters/
│   │   ├── __init__.py
│   │   └── rules.py
│   ├── notifiers/
│   │   ├── __init__.py
│   │   ├── slack.py
│   │   └── webhook.py
│   ├── storage/
│   │   ├── __init__.py
│   │   └── history.py
│   └── github_pr/
│       ├── __init__.py
│       └── pr_generator.py
└── data/
    └── history.db
```

#### requirements.txt

```
anthropic>=0.18.0
httpx>=0.27.0
pyyaml>=6.0
apscheduler>=3.10.0
aiosqlite>=0.19.0
tenacity>=8.2.0
PyGithub>=2.1.0
```

#### config/settings.yml

```yaml
# 수집 설정
collection:
  interval_seconds: 60
  prometheus_url: ${PROMETHEUS_URL}
  loki_url: ${LOKI_URL}

# Claude API 설정
claude:
  classification_model: claude-3-5-haiku-20241022
  analysis_model: claude-sonnet-4-20250514
  max_retries: 3
  history_count: 10

# 알림 설정
notification:
  slack_webhook_url: ${SLACK_WEBHOOK_URL}
  custom_webhook_url: ${CUSTOM_WEBHOOK_URL}
  cooldown_minutes: 30

# GitHub 설정 (고도화)
github:
  enabled: true
  dry_run: true
  token: ${GITHUB_TOKEN}
  repo: ${GITHUB_REPO}
  daily_pr_limit: 5
  allowed_paths:
    - "spring-app/src/main/java/**"

# 헬스체크
health:
  enabled: true
  check_interval_seconds: 30
```

---

### Claude API 연동

#### 3단계 파이프라인

```
[1단계] 규칙 기반 필터 (로컬, 무료)
    └── CPU > 80%, 에러 로그 존재 등
                ↓ (이상 감지 시만)

[2단계] Haiku - 빠른 분류 (저렴)
    └── "이 상황이 정말 문제인가?" 판단
    └── 심각도 분류: low/medium/high/critical
                ↓ (medium 이상만)

[3단계] Sonnet - 상세 분석 (균형)
    └── 근본 원인 분석
    └── 조치 방안 제안
    └── 알림 메시지 생성
```

#### 실패 처리

- 3회 재시도 (exponential backoff)
- 실패 시 해당 분석 스킵, 다음 주기에 재시도

---

### 프롬프트 설계

#### prompts/classify.yml

```yaml
system: |
  당신은 서버 모니터링 시스템입니다.
  다음 데이터를 보고 이상 여부를 빠르게 판단하세요.

user_template: |
  ## 메트릭
  {metrics_json}

  ## 최근 에러 로그
  {error_logs_json}

  ## 응답 형식 (JSON만 출력)
  {
    "is_anomaly": true/false,
    "severity": "low" | "medium" | "high" | "critical",
    "reason": "판단 근거 한 줄"
  }
```

#### prompts/analyze.yml

```yaml
system: |
  당신은 숙련된 SRE 엔지니어입니다.
  다음 이상 상황을 분석하고 조치 방안을 제시하세요.

user_template: |
  ## 서비스 정보
  - 애플리케이션: Spring Boot 웹 서버
  - 환경: Docker 컨테이너

  ## 현재 메트릭
  {metrics_json}

  ## 관련 로그 (최근 5분)
  {logs_json}

  ## 이전 분석 이력 (최근 10건)
  {history_json}

  ## 응답 형식 (JSON만 출력)
  {
    "summary": "상황 요약 (1-2문장)",
    "root_cause": "추정 원인",
    "evidence": ["근거1", "근거2"],
    "recommendations": [
      {"action": "조치1", "priority": "high"},
      {"action": "조치2", "priority": "medium"}
    ],
    "alert_message": "사용자에게 보낼 알림 메시지"
  }
```

#### prompts/code_fix.yml (고도화)

```yaml
system: |
  당신은 Java/Spring Boot 전문가입니다.
  다음 에러를 분석하고 코드 수정안을 제시하세요.
  수정이 불가능하거나 확실하지 않은 경우 can_fix: false로 응답하세요.

user_template: |
  ## 에러 정보
  - 에러 메시지: {error_message}
  - 파일 경로: {file_path}
  - 라인 번호: {line_number}
  - 스택 트레이스: {stack_trace}

  ## 관련 소스 코드
  ```java
  {source_code}
  ```

  ## 응답 형식 (JSON만 출력)
  {
    "can_fix": true/false,
    "confidence": 0.0-1.0,
    "file_path": "수정할 파일 경로",
    "original_code": "기존 코드",
    "fixed_code": "수정된 코드",
    "explanation": "수정 이유",
    "test_suggestion": "테스트 방법 제안"
  }
```

#### CodeFixResult 응답 구조

| 필드 | 타입 | 설명 |
|------|------|------|
| `can_fix` | bool | 코드 수정 가능 여부 |
| `confidence` | float | 수정안 신뢰도 (0.0~1.0) |
| `file_path` | str | 수정 대상 파일 경로 |
| `original_code` | str | 기존 코드 스니펫 |
| `fixed_code` | str | 수정된 코드 스니펫 |
| `explanation` | str | 수정 이유 설명 |
| `test_suggestion` | str | 테스트 방법 제안 |

> **참고**: `confidence`가 0.8 이상이고 `can_fix: true`인 경우에만 PR 생성 권장

---

### 알림 시스템

| 항목 | 설정 |
|------|------|
| 채널 | Slack + Webhook |
| 중복 방지 | 30분 쿨다운 |

#### Slack 메시지 포맷

```json
{
  "blocks": [
    {
      "type": "header",
      "text": {"type": "plain_text", "text": "🚨 서버 이상 감지"}
    },
    {
      "type": "section",
      "fields": [
        {"type": "mrkdwn", "text": "*심각도:*\n{severity}"},
        {"type": "mrkdwn", "text": "*시간:*\n{timestamp}"}
      ]
    },
    {
      "type": "section",
      "text": {"type": "mrkdwn", "text": "*요약:* {summary}"}
    },
    {
      "type": "section",
      "text": {"type": "mrkdwn", "text": "*추정 원인:* {root_cause}"}
    },
    {
      "type": "section",
      "text": {"type": "mrkdwn", "text": "*권장 조치:*\n{recommendations}"}
    }
  ]
}
```