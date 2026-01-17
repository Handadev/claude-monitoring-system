---
name: task-management
description: 프로젝트의 task 관리 규칙을 설명합니다. 루트/컴포넌트 task 구조, 상태 표시, 동기화 규칙, Git Commit 규칙을 안내합니다. task 파일 작성법이나 작업 관리 방법을 알고 싶을 때 사용합니다.
---

# Task 관리 가이드

이 프로젝트는 **루트 tasks**와 **컴포넌트 tasks**로 분리하여 작업을 관리합니다.

## Task 파일 구조

```
claude-monitor/
├── tasks/                          ← 루트: Phase별 전체 진행
│   └── task_yyyyMMdd.md
│
├── spring-app/
│   └── tasks/                      ← 컴포넌트: 세부 구현
│       └── task_yyyyMMdd.md
│
├── monitor-agent/
│   └── tasks/
│       └── task_yyyyMMdd.md
│
└── (다른 컴포넌트)/
    └── tasks/
        └── task_yyyyMMdd.md
```

## 역할 구분

| 구분 | 위치 | 역할 | 대분류 | 소분류 |
|------|------|------|--------|--------|
| **루트** | `./tasks/` | 전체 Phase 진행 상황 | Phase | 컴포넌트별 작업 + Commit ID |
| **컴포넌트** | `./{컴포넌트}/tasks/` | 해당 컴포넌트 세부 작업 | Phase | 구현 단계 |

## 작업 상태 표시

| 표시 | 상태 | 설명 |
|------|------|------|
| `[ ]` | 미진행 | 아직 시작하지 않은 작업 |
| `[-]` | 진행중 | 현재 진행 중인 작업 |
| `[x]` | 완료 | 완료된 작업 |

## 루트 task 템플릿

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

## 컴포넌트 task 템플릿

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

## 상태 업데이트 규칙

> **중요**: 작업 상태가 변경될 때마다 **반드시** 즉시 task 파일을 업데이트해야 한다.
> 이 규칙은 **루트 task**와 **컴포넌트 task** 모두에 해당한다.

1. **작업 시작 시**: `[ ]` → `[-]` 로 변경 후 작업 진행
2. **작업 완료 시**: `[-]` → `[x]` 로 변경
3. **하위 작업 모두 완료 시**: 상위 작업도 `[x]`로 변경

## 루트-컴포넌트 동기화 규칙

```
컴포넌트 작업 완료 시:
1. 컴포넌트 task 파일에서 해당 작업 [x] 표시
2. 루트 task 파일에서 해당 컴포넌트 항목도 [x] 표시
3. 루트의 Phase 내 모든 컴포넌트 완료 시 → Phase도 [x] 표시
```

## Git Commit 규칙

### Commit 시점

```
컴포넌트 작업 완료 시:
1. qa-validator 검증 통과
2. 컴포넌트 task 파일 [x] 표시
3. git commit 수행
4. 루트 task의 해당 소분류에 commit ID 추가
```

### Commit ID 형식

```markdown
### [-] Phase 1: Spring Boot 앱 + Prometheus + Grafana 기본 연동
- [x] spring-app 설정 | a1b2c3d
- [x] prometheus 설정 | b2c3d4e
- [-] grafana 설정
```

### Commit ID 규칙

| 상황 | 규칙 | 예시 |
|------|------|------|
| **독립 작업** | 각 컴포넌트가 별도 commit | spring-app: `a1b2c3d`, prometheus: `b2c3d4e` |
| **연관 작업** | 하나의 Phase 내 소분류들이 같은 commit | 모두: `a1b2c3d` |

### 독립 작업 예시 (다른 Claude Code 세션)

```markdown
### [x] Phase 1: Spring Boot 앱 + Prometheus + Grafana 기본 연동
- [x] spring-app 설정 | a1b2c3d    ← 세션 A가 작업
- [x] prometheus 설정 | b2c3d4e    ← 세션 B가 작업
- [x] grafana 설정 | c3d4e5f       ← 세션 C가 작업
```

### 연관 작업 예시 (하나의 작업 단위)

```markdown
### [x] Phase 3: Monitor Agent 기본 구조
- [x] 프로젝트 초기화 | d4e5f6g
- [x] collectors 모듈 구현 | d4e5f6g    ← 같은 commit
- [x] filters 모듈 구현 | d4e5f6g       ← 같은 commit
```

### Commit 메시지 형식

```bash
# 형식
git commit -m "Phase N: {컴포넌트명} - {작업 요약}"

# 예시
git commit -m "Phase 1: spring-app - Actuator 및 Prometheus 메트릭 설정"
git commit -m "Phase 3: monitor-agent - collectors, filters 모듈 구현"
```

## 전체 작업 흐름

```
작업 시작
    ↓
루트 task 확인 → 진행할 Phase/컴포넌트 파악
    ↓
컴포넌트 task에서 [ ] → [-] 변경
    ↓
코드 작업 수행
    ↓
qa-validator 검증
    ↓
컴포넌트 task [-] → [x] 변경
    ↓
git commit 수행
    ↓
루트 task [x] 표시 + commit ID 기록
    ↓
다음 작업으로 이동
```

## Context 유실 대비

프로그램 종료, 오류, context 유실 시:

1. 먼저 `tasks/task_yyyyMMdd.md` (루트) 확인하여 전체 진행 상황 파악
2. `[-]` 상태인 컴포넌트의 task 파일 확인
3. 컴포넌트 task에서 `[-]` 상태인 작업부터 재개

## 금지 사항

- 작업 상태 변경 없이 다음 작업으로 넘어가기 금지
- task 파일 업데이트 없이 코드 작업 진행 금지
- `[-]` 상태 작업이 2개 이상 동시에 존재하는 것 금지
- 컴포넌트 작업 완료 후 루트 task 미업데이트 금지
- 루트 task만 업데이트하고 컴포넌트 task 미업데이트 금지
- 작업 완료 후 git commit 없이 다음 작업으로 넘어가기 금지
- 루트 task에 commit ID 미기록 금지
