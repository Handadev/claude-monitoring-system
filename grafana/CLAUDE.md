## 컴포넌트 상세

### Grafana (시각화)

| 항목 | 설정 |
|------|------|
| 데이터 소스 | Prometheus, Loki |
| 대시보드 | JSON 사전 구성 (Provisioning) |
| Claude 분석 이력 | 포함 |

#### 대시보드 패널 구성

| 패널 | 데이터 소스 |
|------|-------------|
| CPU/Memory 사용률 | Prometheus |
| HTTP 요청량/에러율 | Prometheus |
| 응답 시간 (p50, p95, p99) | Prometheus |
| JVM Heap 사용량 | Prometheus |
| 최근 에러 로그 | Loki |
| Claude 분석 이력 | Loki 또는 SQLite API |

---

### 9. 자동 PR 기능 (고도화)

| 항목 | 설정 |
|------|------|
| GitHub 인증 | Personal Access Token |
| 일일 PR 제한 | 5개 (설정 가능) |
| 초기 모드 | Dry-run (제안만) |

#### 처리 흐름

1. 반복적/패턴화된 에러 식별
2. 스택트레이스에서 파일/라인 추출
3. GitHub API로 소스코드 조회
4. Claude로 수정 코드 생성
5. (Dry-run) 수정 제안을 알림으로 전송
6. (실제 모드) 브랜치 생성 → 커밋 → PR 오픈

#### 안전장치

- 자동 머지 금지 (PR 생성까지만)
- 파일 허용 목록으로 수정 범위 제한
- 일일 PR 개수 제한
- `auto-generated`, `needs-review` 라벨 자동 부착