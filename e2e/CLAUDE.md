# E2E 테스트 컴포넌트

## 개요

Claude Monitor 프로젝트의 전체 플로우를 검증하는 E2E 테스트 인프라입니다.

### 테스트 레벨

| Level | 디렉토리 | 설명 | Marker |
|-------|----------|------|--------|
| Level 1 | `infrastructure/` | Docker 인프라 검증 | `@pytest.mark.infrastructure` |
| Level 2 | `integration/` | 컴포넌트 간 연동 검증 | `@pytest.mark.integration` |
| Level 3 | `functional/` | 모듈 기능 검증 | `@pytest.mark.functional` |
| Level 4 | `scenarios/` | E2E 시나리오 검증 | `@pytest.mark.scenario` |

---

## 디렉토리 구조

```
e2e/
├── CLAUDE.md               # 이 문서
├── conftest.py             # pytest fixtures
├── pytest.ini              # pytest 설정
├── requirements.txt        # 테스트 의존성
├── run_tests.sh            # 테스트 실행 스크립트
├── .env.test.example       # 환경 변수 템플릿
├── tasks/
│   └── task_yyyyMMdd.md    # 컴포넌트 Task 파일
│
├── infrastructure/         # Level 1: 인프라 테스트
│   ├── test_containers.py
│   ├── test_networks.py
│   └── test_volumes.py
│
├── integration/            # Level 2: 연동 테스트
│   ├── test_prometheus_scrape.py
│   ├── test_loki_ingestion.py
│   ├── test_alertmanager_webhook.py
│   └── test_monitor_agent_webhook.py
│
├── functional/             # Level 3: 기능 테스트
│   ├── test_collectors.py
│   ├── test_filters.py
│   ├── test_analyzers.py
│   ├── test_notifiers.py
│   └── test_storage.py
│
├── scenarios/              # Level 4: E2E 시나리오
│   ├── test_slow_response.py
│   ├── test_error_rate.py
│   ├── test_memory_alert.py
│   └── test_full_pipeline.py
│
├── mocks/                  # Mock 서버
│   ├── mock_claude_api.py
│   ├── mock_slack.py
│   └── mock_webhook.py
│
└── utils/                  # 유틸리티
    ├── docker_utils.py
    ├── http_client.py
    └── wait_utils.py
```

---

## 테스트 실행

### 스크립트 사용

```bash
# 전체 테스트
./run_tests.sh

# 레벨별 실행
./run_tests.sh infra        # Level 1
./run_tests.sh integration  # Level 2
./run_tests.sh functional   # Level 3
./run_tests.sh scenario     # Level 4

# 옵션
./run_tests.sh all -v       # Verbose
./run_tests.sh all -x       # Stop on first failure
./run_tests.sh all -c       # With coverage
```

### pytest 직접 사용

```bash
cd e2e

# 전체 테스트
pytest -v

# 레벨별 실행
pytest -v -m infrastructure
pytest -v -m integration
pytest -v -m functional
pytest -v -m scenario

# 특정 파일
pytest -v scenarios/test_full_pipeline.py

# 특정 테스트
pytest -v functional/test_filters.py::TestFilterThresholds::test_high_cpu_triggers_rule
```

---

## 환경 설정

### 의존성 설치

```bash
cd e2e
pip install -r requirements.txt
```

### 환경 변수

`.env.test.example`을 `.env.test`로 복사 후 필요시 수정:

```bash
cp .env.test.example .env.test
```

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `SPRING_APP_URL` | http://localhost:8080 | Spring App URL |
| `PROMETHEUS_URL` | http://localhost:9090 | Prometheus URL |
| `LOKI_URL` | http://localhost:3100 | Loki URL |
| `ALERTMANAGER_URL` | http://localhost:9093 | Alertmanager URL |
| `MONITOR_AGENT_URL` | http://localhost:8000 | Monitor Agent URL |
| `GRAFANA_URL` | http://localhost:3000 | Grafana URL |
| `USE_MOCK_CLAUDE` | true | Claude API Mock 사용 |
| `USE_MOCK_SLACK` | true | Slack Mock 사용 |

---

## 테스트 상세

### Level 1: Infrastructure Tests

Docker 컨테이너, 네트워크, 볼륨 검증:

- **test_containers.py**: 7개 컨테이너 헬스체크
- **test_networks.py**: app-network, monitoring-network 연결
- **test_volumes.py**: app-logs, grafana-data, agent-data 마운트

### Level 2: Integration Tests

컴포넌트 간 데이터 흐름 검증:

- **test_prometheus_scrape.py**: Spring Boot → Prometheus 메트릭 수집
- **test_loki_ingestion.py**: Spring Boot → Promtail → Loki 로그 수집
- **test_alertmanager_webhook.py**: Prometheus → Alertmanager 알림
- **test_monitor_agent_webhook.py**: Alertmanager → Monitor Agent 웹훅

### Level 3: Functional Tests

Monitor Agent 모듈 단위 검증:

- **test_collectors.py**: PrometheusCollector, LokiCollector
- **test_filters.py**: RuleBasedFilter 임계값 검증
- **test_analyzers.py**: ClaudeAnalyzer Mock 테스트
- **test_notifiers.py**: SlackNotifier, WebhookNotifier
- **test_storage.py**: HistoryStorage SQLite

### Level 4: E2E Scenarios

전체 파이프라인 시나리오 검증:

- **test_slow_response.py**: `/api/slow` → 응답시간 알림 흐름
- **test_error_rate.py**: `/api/error` → 에러율 알림 흐름
- **test_memory_alert.py**: `/api/memory-leak` → 메모리 알림 흐름
- **test_full_pipeline.py**: 전체 파이프라인 E2E 검증

---

## Mock 서버

### Mock Claude API (Port: 9999)

Claude API 호출을 가로채어 비용 절감:

```python
# 사용 예
from mocks.mock_claude_api import MockClaudeApiServer

server = MockClaudeApiServer(port=9999)
await server.start()
# ... 테스트 실행 ...
await server.stop()
```

### Mock Slack (Port: 9998)

Slack Webhook 수신 검증:

```python
from mocks.mock_slack import MockSlackServer

server = MockSlackServer(port=9998)
await server.start()
# 테스트 후
messages = await server.get_messages()
```

### Mock Webhook (Port: 9997)

Custom Webhook 수신 검증:

```python
from mocks.mock_webhook import MockWebhookServer

server = MockWebhookServer(port=9997)
await server.start()
# 테스트 후
alerts = await server.get_alerts()
```

---

## 유틸리티

### TestHttpClient

HTTP 요청 래퍼:

```python
from utils.http_client import TestHttpClient

client = TestHttpClient(base_url="http://localhost:8080")
response = await client.get("/api/health")
assert response.ok
```

### wait_for_condition_async

비동기 조건 대기:

```python
from utils.wait_utils import wait_for_condition_async, WaitTimeoutError

async def check_ready():
    resp = await client.get("/health")
    return resp.status_code == 200

try:
    await wait_for_condition_async(check_ready, timeout=60)
except WaitTimeoutError:
    pytest.skip("Service not ready")
```

### DockerComposeManager

Docker Compose 제어:

```python
from utils.docker_utils import DockerComposeManager
from pathlib import Path

manager = DockerComposeManager(compose_file=Path("/path/to/docker-compose.yml"))
manager.up()
# ... 테스트 ...
manager.down()
```

---

## 트러블슈팅

### 테스트 실패 원인

| 증상 | 확인 사항 |
|------|-----------|
| 컨테이너 테스트 실패 | `docker-compose up -d` 실행 여부 |
| 연동 테스트 타임아웃 | 서비스 헬스체크 상태 확인 |
| Functional 테스트 import 오류 | `monitor-agent/src`가 PYTHONPATH에 포함되었는지 |
| Scenario 테스트 skip | 인프라 미실행 - `docker-compose up -d` |

### 디버깅

```bash
# Verbose 모드로 실행
pytest -v -s scenarios/test_full_pipeline.py

# 특정 테스트만 실행
pytest -v -k "test_complete_flow"

# 실패 후 디버거 진입
pytest --pdb scenarios/test_full_pipeline.py
```

---

## 작업 관리

E2E 테스트 관련 작업은 `e2e/tasks/task_yyyyMMdd.md`에서 관리합니다.

### 현재 작업 상태 확인

```bash
cat e2e/tasks/task_$(date +%Y%m%d).md
```
