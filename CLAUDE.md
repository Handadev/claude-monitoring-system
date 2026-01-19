# Claude AI 기반 서비스 모니터링 및 이상감지 시스템 POC

## 개요

Claude AI를 활용한 서버 모니터링 및 이상 탐지 시스템의 로컬 POC 구현 명세서입니다.

### 목표

- 웹 서버의 메트릭과 로그를 수집하여 이상 상황 감지
- Claude AI를 통한 지능형 분석 및 근본 원인 추론
- 자동 알림 및 (고도화) 코드 수정 PR 생성

---

## 구현시 지켜야할 법칙

- 컴포넌트 구현작업시 공식문서 및 구현방법 웹 검색이 필요하다면 `무조건` librarian 에이전트를 호출하여 작업을 위임한다
- 작업이 완료되면 **반드시** qa-validator 에이전트에게 검증을 위임할 것

### 검증 프로세스 (필수)

```
작업 완료 시:
1. qa-validator 에이전트 호출하여 검증 위임
2. 검증 결과 확인
   ├── 성공 → task 파일에 작업 완료([x]) 표시
   └── 실패 → 실패 사유 확인 후 수정 → 1번으로 돌아가 재검증
```

#### qa-validator 호출 규칙

- 작업 완료 후 **무조건** qa-validator 에이전트를 호출해야 함
- 검증 실패 시 해당 부분을 수정하고 **반드시 재검증** 받아야 함
- 검증 통과 전까지 작업을 완료([x])로 표시하지 않음
- qa-validator가 "통과" 또는 "성공"으로 응답해야만 작업 완료 처리 가능

---

## 작업 관리 규약 (필수)

### 작업 파일 구조 (2단계)

작업은 **루트 tasks**와 **컴포넌트 tasks**로 분리하여 관리한다.

```
claude-monitor/
├── tasks/
│   └── task_yyyyMMdd.md           ← 루트: Phase별 전체 진행 상황
│
├── spring-app/
│   └── tasks/
│       └── task_yyyyMMdd.md       ← 컴포넌트: 세부 구현 작업
│
├── monitor-agent/
│   └── tasks/
│       └── task_yyyyMMdd.md
│
└── (other components)/
    └── tasks/
        └── task_yyyyMMdd.md
```

### 루트 tasks vs 컴포넌트 tasks

| 구분 | 위치 | 역할 | 대분류 | 소분류 |
|------|------|------|--------|--------|
| **루트** | `./tasks/` | 전체 Phase 진행 상황 | Phase | 컴포넌트별 작업 |
| **컴포넌트** | `./{컴포넌트}/tasks/` | 해당 컴포넌트 세부 작업 | Phase | 구현 단계 |

### 작업 상태 표시 (필수)

| 표시 | 상태 | 설명 |
|------|------|------|
| `[ ]` | 미진행 | 아직 시작하지 않은 작업 |
| `[-]` | 진행중 | 현재 진행 중인 작업 |
| `[x]` | 완료 | 완료된 작업 |

### 루트 task 템플릿

```markdown
# 작업 일지 - yyyy-MM-dd

## 작업 목표
- (오늘의 목표 기술)

## 작업 내역

### [-] Phase 1: Spring Boot 앱 + Prometheus + Grafana 기본 연동
- [x] spring-app 설정 | a1b2c3d
- [-] prometheus 설정
- [ ] grafana 설정

### [ ] Phase 2: Loki + Promtail 로그 수집 추가
- [ ] loki 설정
- [ ] promtail 설정
- [ ] spring-app 로그 연동

## 메모
- (작업 중 특이사항, 이슈, 참고사항 기록)
```

### 컴포넌트 task 템플릿

```markdown
# spring-app 작업 일지 - yyyy-MM-dd

## 작업 내역

### [-] Phase 1: spring-app 기본 구성 및 메트릭 연동
- [x] 1. Spring Boot 프로젝트 초기화
- [-] 2. Actuator 의존성 추가 및 설정
- [ ] 3. Prometheus 메트릭 엔드포인트 노출
- [ ] 4. TDD 기반 테스트 구성

### [ ] Phase 2: spring-app 로그 수집 연동
- [ ] 1. logback-spring.xml 파일 생성
- [ ] 2. JSON 포맷 로그 출력 설정
- [ ] 3. /var/log/app 경로로 로그 파일 저장

## 메모
- (작업 중 특이사항, 이슈, 참고사항 기록)
```

### 상태 업데이트 규칙 (강제)

> **중요**: 작업 상태가 변경될 때마다 **반드시** 즉시 task 파일을 업데이트해야 한다.
> 이 규칙은 **루트 task**와 **컴포넌트 task** 모두에 해당하는 필수 법칙이다.

1. **작업 시작 시**: `[ ]` → `[-]` 로 변경 후 작업 진행
2. **작업 완료 시**: `[-]` → `[x]` 로 변경
3. **하위 작업 모두 완료 시**: 상위 작업도 `[x]`로 변경

### 루트-컴포넌트 동기화 규칙 (필수)

```
컴포넌트 작업 완료 시:
1. 컴포넌트 task 파일에서 해당 작업 [x] 표시
2. 루트 task 파일에서 해당 컴포넌트 항목도 [x] 표시
3. 루트의 Phase 내 모든 컴포넌트 완료 시 → Phase도 [x] 표시
```

**예시 흐름:**

```
[컴포넌트] spring-app/tasks/task_20260117.md
  Phase 1의 모든 작업 완료 → [x] 표시
          ↓
[루트] tasks/task_20260117.md
  Phase 1의 "spring-app 설정" → [x] 표시
          ↓
  Phase 1의 모든 컴포넌트 완료 시 → Phase 1 [x] 표시
```

### Git Commit 규칙 (필수)

> **중요**: 컴포넌트 작업 완료 시 **반드시** git commit을 수행하고, 루트 task에 commit ID를 기록해야 한다.

#### Commit 시점

```
컴포넌트 작업 완료 시:
1. qa-validator 검증 통과
2. 컴포넌트 task 파일 [x] 표시
3. git commit 수행
4. 루트 task의 해당 소분류에 commit ID 추가
```

#### 루트 task Commit ID 형식

```markdown
### [-] Phase 1: Spring Boot 앱 + Prometheus + Grafana 기본 연동
- [x] spring-app 설정 | a1b2c3d
- [x] prometheus 설정 | b2c3d4e
- [-] grafana 설정
```

#### Commit ID 규칙

| 상황 | 규칙 | 예시 |
|------|------|------|
| **독립 작업** | 각 컴포넌트가 별도 commit | spring-app: `a1b2c3d`, prometheus: `b2c3d4e` |
| **연관 작업** | 하나의 Phase 내 소분류들이 같은 commit | spring-app, prometheus 모두: `a1b2c3d` |

#### 독립 작업 예시 (다른 Claude Code 세션)

```markdown
### [x] Phase 1: Spring Boot 앱 + Prometheus + Grafana 기본 연동
- [x] spring-app 설정 | a1b2c3d    ← 세션 A가 작업
- [x] prometheus 설정 | b2c3d4e    ← 세션 B가 작업
- [x] grafana 설정 | c3d4e5f       ← 세션 C가 작업
```

#### 연관 작업 예시 (하나의 작업 단위)

```markdown
### [x] Phase 3: Monitor Agent 기본 구조
- [x] 프로젝트 초기화 | d4e5f6g
- [x] collectors 모듈 구현 | d4e5f6g    ← 같은 commit
- [x] filters 모듈 구현 | d4e5f6g       ← 같은 commit
```

#### Commit 메시지 형식

```bash
# 형식
git commit -m "Phase N: {컴포넌트명} - {작업 요약}"

# 예시
git commit -m "Phase 1: spring-app - Actuator 및 Prometheus 메트릭 설정"
git commit -m "Phase 3: monitor-agent - collectors, filters 모듈 구현"
```

### 파일 생성/추가 규칙

```
작업 시작 시:
1. 오늘 날짜의 task 파일이 존재하는가? (루트 & 컴포넌트 각각 확인)
   ├── YES → 기존 파일의 "작업 내역" 섹션 하단에 새 작업 추가
   └── NO  → 새 task 파일 생성 (템플릿 사용)
```

- **동일 날짜**: 기존 `task_yyyyMMdd.md` 파일에 작업 추가
- **다른 날짜**: 새로운 `task_yyyyMMdd.md` 파일 생성

### Context 유실 대비

- 프로그램 종료, 오류, context 유실 시:
  1. 먼저 `tasks/task_yyyyMMdd.md` (루트) 확인하여 전체 진행 상황 파악
  2. `[-]` 상태인 컴포넌트의 task 파일 확인
  3. 컴포넌트 task에서 `[-]` 상태인 작업부터 재개
- 작업 재개 시 반드시 루트 → 컴포넌트 순으로 task 파일 읽고 현재 상태 확인

### 금지 사항

- 작업 상태 변경 없이 다음 작업으로 넘어가기 금지
- task 파일 업데이트 없이 코드 작업 진행 금지
- `[-]` 상태 작업이 2개 이상 동시에 존재하는 것 금지 (한 번에 하나의 작업만 진행)
- **컴포넌트 작업 완료 후 루트 task 미업데이트 금지**
- **루트 task만 업데이트하고 컴포넌트 task 미업데이트 금지**
- **작업 완료 후 git commit 없이 다음 작업으로 넘어가기 금지**
- **루트 task에 commit ID 미기록 금지**

---

## 아키텍처

```
┌─────────────────────────────────────────────────────────────────┐
│                         app-network                              │
│  ┌─────────────────┐                                            │
│  │  Spring Boot    │ ◀── 로그 ──▶ [app-logs volume]             │
│  │  (Java 21)      │                     │                      │
│  │  Port: 8080     │                     ▼                      │
│  └────────┬────────┘              ┌─────────────┐               │
│           │                       │  Promtail   │               │
│           │ /actuator/prometheus  └──────┬──────┘               │
└───────────┼──────────────────────────────┼──────────────────────┘
            │                              │
────────────┼──────────────────────────────┼──────────────────────
            │      monitoring-network      │
            ▼                              ▼
     ┌─────────────┐               ┌─────────────┐
     │ Prometheus  │               │    Loki     │
     │ Port: 9090  │               │ Port: 3100  │
     └──────┬──────┘               └──────┬──────┘
            │                              │
            ▼                              │
     ┌─────────────┐                       │
     │Alertmanager │                       │
     │ Port: 9093  │                       │
     └──────┬──────┘                       │
            │                              │
            ▼                              ▼
     ┌────────────────────────────────────────────┐
     │            Monitor Agent (Python)          │
     │  ┌─────────────────────────────────────┐   │
     │  │ Prometheus 조회                      │   │
     │  │ Loki 조회                            │   │
     │  │ 1차 필터링 (규칙 기반)               │   │
     │  │         ↓                           │   │
     │  │ Claude API (Haiku → Sonnet)         │   │
     │  │         ↓                           │   │
     │  │ 알림 (Slack + Webhook)              │   │
     │  │ 분석 이력 저장 (SQLite)             │   │
     │  │ (고도화) GitHub PR 생성             │   │
     │  └─────────────────────────────────────┘   │
     └────────────────────────────────────────────┘
                          │
                          ▼
                   ┌─────────────┐
                   │   Grafana   │
                   │ Port: 3000  │
                   └─────────────┘
```

---
## 컴포넌트 상세

- 컴포넌트 상세의 경우 각각 ./{컴포넌트}/CLAUDE.md 파일을 필히 참조하여 진행할 것

## Docker Compose 구성

### 컨테이너 목록 (7개)

1. spring-app - Spring Boot 웹 서버
2. prometheus - 메트릭 수집/저장
3. alertmanager - Prometheus 알림 관리
4. loki - 로그 저장소
5. promtail - 로그 수집기
6. grafana - 시각화 대시보드
7. monitor-agent - Claude 연동 핵심 에이전트

### 네트워크

- **app-network**: spring-app, promtail
- **monitoring-network**: 모든 모니터링 컴포넌트

### 볼륨 (최소 영속화)

- grafana-data - Grafana 설정/대시보드
- agent-data - SQLite 분석 이력

### docker-compose.yml

```yaml
version: '3.8'

services:
  # === 모니터링 대상 ===
  spring-app:
    build: ./spring-app
    ports:
      - "8080:8080"
    volumes:
      - app-logs:/var/log/app
    environment:
      - SPRING_PROFILES_ACTIVE=docker
    networks:
      - app-network
      - monitoring-network
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health"]
      interval: 10s
      timeout: 5s
      retries: 3

  # === 메트릭 수집 ===
  prometheus:
    image: prom/prometheus:latest
    ports:
      - "9090:9090"
    volumes:
      - ./prometheus/prometheus.yml:/etc/prometheus/prometheus.yml
      - ./prometheus/alert-rules.yml:/etc/prometheus/alert-rules.yml
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
    networks:
      - monitoring-network

  alertmanager:
    image: prom/alertmanager:latest
    ports:
      - "9093:9093"
    volumes:
      - ./alertmanager/alertmanager.yml:/etc/alertmanager/alertmanager.yml
    networks:
      - monitoring-network

  # === 로그 수집 ===
  loki:
    image: grafana/loki:latest
    ports:
      - "3100:3100"
    volumes:
      - ./loki/loki-config.yml:/etc/loki/local-config.yaml
    command: -config.file=/etc/loki/local-config.yaml
    networks:
      - monitoring-network

  promtail:
    image: grafana/promtail:latest
    volumes:
      - ./promtail/promtail-config.yml:/etc/promtail/config.yml
      - app-logs:/var/log/app:ro
    command: -config.file=/etc/promtail/config.yml
    depends_on:
      - loki
    networks:
      - app-network
      - monitoring-network

  # === 시각화 ===
  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"
    volumes:
      - ./grafana/provisioning:/etc/grafana/provisioning
      - ./grafana/dashboards:/var/lib/grafana/dashboards
      - grafana-data:/var/lib/grafana
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=admin
      - GF_USERS_ALLOW_SIGN_UP=false
    networks:
      - monitoring-network

  # === 핵심: Claude 연동 에이전트 ===
  monitor-agent:
    build: ./monitor-agent
    volumes:
      - ./monitor-agent/config:/app/config
      - ./monitor-agent/prompts:/app/prompts
      - agent-data:/app/data
    environment:
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - PROMETHEUS_URL=http://prometheus:9090
      - LOKI_URL=http://loki:3100
      - SLACK_WEBHOOK_URL=${SLACK_WEBHOOK_URL}
      - CUSTOM_WEBHOOK_URL=${CUSTOM_WEBHOOK_URL}
      - GITHUB_TOKEN=${GITHUB_TOKEN}
      - GITHUB_REPO=${GITHUB_REPO}
    depends_on:
      - prometheus
      - loki
    networks:
      - monitoring-network

volumes:
  app-logs:
  grafana-data:
  agent-data:

networks:
  app-network:
    driver: bridge
  monitoring-network:
    driver: bridge
```

---

## 디렉토리 구조

```
claude-monitor/
├── CLAUDE.md
├── docker-compose.yml
├── .env.example
├── .gitignore
│
├── tasks/                              ← 루트 tasks (Phase별 전체 진행)
│   └── task_yyyyMMdd.md
│
├── e2e/                                ← E2E 테스트 (Wave 9)
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   ├── conftest.py
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── run_tests.sh
│   ├── infrastructure/                 # Level 1: Docker 인프라 검증
│   ├── integration/                    # Level 2: 컴포넌트 연동 검증
│   ├── functional/                     # Level 3: 모듈 기능 검증
│   ├── scenarios/                      # Level 4: E2E 시나리오
│   ├── mocks/                          # Mock 서버 (Claude, Slack, Webhook)
│   └── utils/                          # 테스트 유틸리티
│
├── spring-app/
│   ├── CLAUDE.md
│   ├── tasks/                          ← 컴포넌트 tasks
│   │   └── task_yyyyMMdd.md
│   ├── Dockerfile
│   ├── build.gradle
│   ├── settings.gradle
│   └── src/
│       └── main/
│           ├── java/
│           │   └── com/example/app/
│           │       ├── Application.java
│           │       └── controller/
│           │           └── TestController.java
│           └── resources/
│               ├── application.yml
│               └── logback-spring.xml
│
├── prometheus/
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   ├── prometheus.yml
│   └── alert-rules.yml
│
├── alertmanager/
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   └── alertmanager.yml
│
├── loki/
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   └── loki-config.yml
│
├── promtail/
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   └── promtail-config.yml
│
├── grafana/
│   ├── CLAUDE.md
│   ├── tasks/
│   │   └── task_yyyyMMdd.md
│   ├── provisioning/
│   │   ├── datasources/
│   │   │   └── datasources.yml
│   │   └── dashboards/
│   │       └── dashboards.yml
│   └── dashboards/
│       └── spring-app.json
│
└── monitor-agent/
    ├── CLAUDE.md
    ├── tasks/
    │   └── task_yyyyMMdd.md
    ├── Dockerfile
    ├── requirements.txt
    ├── config/
    │   └── settings.yml
    ├── prompts/
    │   ├── classify.yml
    │   ├── analyze.yml
    │   └── code_fix.yml
    ├── src/
    │   ├── main.py
    │   ├── collectors/
    │   ├── analyzers/
    │   ├── filters/
    │   ├── notifiers/
    │   ├── storage/
    │   └── github_pr/
    └── data/
```

---

## 환경 변수

### .env.example

```bash
# Anthropic API
ANTHROPIC_API_KEY=sk-ant-xxxxx

# Slack 알림
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/xxxxx

# 커스텀 Webhook (선택)
CUSTOM_WEBHOOK_URL=http://your-webhook-endpoint

# GitHub (고도화 기능)
GITHUB_TOKEN=ghp_xxxxx
GITHUB_REPO=username/repo-name
```

---

## 운영 가이드

### 시작

```bash
# 환경 변수 설정
cp .env.example .env
# .env 파일 편집하여 API 키 입력

# 전체 시작
docker-compose up -d

# 로그 확인
docker-compose logs -f monitor-agent
```

### 접속 URL

| 서비스 | URL |
|--------|-----|
| Spring App | http://localhost:8080 |
| Prometheus | http://localhost:9090 |
| Alertmanager | http://localhost:9093 |
| Loki | http://localhost:3100 |
| Grafana | http://localhost:3000 (admin/admin) |
| Monitor Agent | http://localhost:8000 |

### Monitor Agent 엔드포인트

| 엔드포인트 | 메서드 | 설명 |
|------------|--------|------|
| `/health` | GET | 헬스체크 |
| `/status` | GET | 상태 조회 |
| `/webhook/alertmanager` | POST | Alertmanager 웹훅 수신 |
| `/analyze` | POST | 수동 분석 트리거 |

### 중지

```bash
# 중지
docker-compose down

# 볼륨 포함 완전 정리
docker-compose down -v
```

### 트러블슈팅

| 증상 | 확인 사항 |
|------|-----------|
| Claude API 오류 | API 키 유효성, 잔액, Rate Limit |
| 메트릭 수집 안됨 | Prometheus targets 확인 (localhost:9090/targets) |
| 로그 안보임 | Promtail → Loki 연결, 로그 경로 마운트 |
| 알림 안옴 | Slack Webhook URL 유효성, 네트워크 |

---

## E2E 테스트

### 테스트 레벨

| Level | 디렉토리 | 설명 | Marker |
|-------|----------|------|--------|
| Level 1 | `e2e/infrastructure/` | Docker 인프라 검증 | `@pytest.mark.infrastructure` |
| Level 2 | `e2e/integration/` | 컴포넌트 간 연동 검증 | `@pytest.mark.integration` |
| Level 3 | `e2e/functional/` | Monitor Agent 모듈 검증 | `@pytest.mark.functional` |
| Level 4 | `e2e/scenarios/` | 전체 파이프라인 E2E | `@pytest.mark.scenario` |

### 테스트 실행

```bash
# 의존성 설치
cd e2e && pip install -r requirements.txt

# 전체 테스트
./run_tests.sh

# 레벨별 실행
./run_tests.sh infra        # Level 1: 인프라
./run_tests.sh integration  # Level 2: 연동
./run_tests.sh functional   # Level 3: 기능
./run_tests.sh scenario     # Level 4: E2E

# 옵션
./run_tests.sh all -v       # Verbose
./run_tests.sh all -x       # 첫 실패시 중단
./run_tests.sh all -c       # Coverage 포함
```

### pytest 직접 사용

```bash
cd e2e

# 전체 테스트
pytest -v

# 특정 레벨
pytest -v -m infrastructure
pytest -v -m scenario

# 특정 테스트
pytest -v scenarios/test_full_pipeline.py::TestEndToEndScenario::test_complete_flow
```

### Mock 서버

테스트 시 실제 외부 서비스 대신 Mock 서버 사용:

| Mock | 포트 | 용도 |
|------|------|------|
| Mock Claude API | 9999 | Claude API 비용 절감 |
| Mock Slack | 9998 | Slack Webhook 검증 |
| Mock Webhook | 9997 | Custom Webhook 검증 |

### 테스트 환경 변수

`e2e/.env.test.example`을 `e2e/.env.test`로 복사하여 설정:

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `SPRING_APP_URL` | http://localhost:8080 | Spring App URL |
| `PROMETHEUS_URL` | http://localhost:9090 | Prometheus URL |
| `MONITOR_AGENT_URL` | http://localhost:8000 | Monitor Agent URL |
| `USE_MOCK_CLAUDE` | true | Claude API Mock 사용 여부 |

> 상세 문서: `e2e/CLAUDE.md` 참조

---

## 구현 순서 (권장)

1. **Wave 1**: Spring Boot 앱 + Prometheus + Grafana 기본 연동
2. **Wave 2**: Loki + Promtail 로그 수집 추가
3. **Wave 3**: Monitor Agent 기본 구조 (수집 + 필터링)
4. **Wave 4**: Claude API 연동 (분류 + 분석)
5. **Wave 5**: 알림 시스템 (Slack + Webhook)
6. **Wave 6**: Grafana 대시보드 완성 (분석 이력 포함)
7. **Wave 7**: Alertmanager 연동 및 알림 라우팅
8. **Wave 8**: (고도화) GitHub PR 자동 생성
9. **Wave 9**: E2E 테스트 인프라 구축

---

## 보안 주의사항

- `.env` 파일은 반드시 `.gitignore`에 등록
- Grafana 기본 비밀번호 변경 권장
- 프로덕션 배포 시 Actuator 엔드포인트 내부망 제한
- 자동 PR 기능은 허용 경로 화이트리스트 필수 설정

