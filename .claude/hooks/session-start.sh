#!/bin/bash
# Session Start Hook - 세션 시작 시 현재 task 상태를 확인하고 컨텍스트 제공

TODAY=$(date +%Y%m%d)
ROOT_TASK="./tasks/task_${TODAY}.md"

echo "=== Task Management Context ==="
echo ""

# 오늘 날짜의 루트 task 파일 확인
if [ -f "$ROOT_TASK" ]; then
    echo "[루트 Task] $ROOT_TASK"
    echo ""

    # 진행 중인 작업 ([-]) 찾기
    IN_PROGRESS=$(grep -n "\[-\]" "$ROOT_TASK" 2>/dev/null)
    if [ -n "$IN_PROGRESS" ]; then
        echo ">>> 현재 진행 중인 작업:"
        echo "$IN_PROGRESS"
        echo ""
    fi

    # 미완료 작업 ([ ]) 찾기
    PENDING=$(grep -n "\[ \]" "$ROOT_TASK" 2>/dev/null | head -5)
    if [ -n "$PENDING" ]; then
        echo ">>> 다음 대기 작업 (최대 5개):"
        echo "$PENDING"
        echo ""
    fi
else
    echo "[알림] 오늘 날짜의 task 파일이 없습니다: $ROOT_TASK"
    echo "새 작업을 시작하려면 task 파일을 먼저 생성하세요."
    echo ""

    # 가장 최근 task 파일 찾기
    LATEST_TASK=$(ls -t ./tasks/task_*.md 2>/dev/null | head -1)
    if [ -n "$LATEST_TASK" ]; then
        echo "[최근 Task] $LATEST_TASK"
        IN_PROGRESS=$(grep -n "\[-\]" "$LATEST_TASK" 2>/dev/null)
        if [ -n "$IN_PROGRESS" ]; then
            echo ">>> 진행 중이던 작업:"
            echo "$IN_PROGRESS"
        fi
    fi
fi

echo ""
echo "=== 워크플로우 규칙 알림 ==="
echo "1. 작업 시작 전: task 파일에서 [ ] → [-] 로 상태 변경"
echo "2. 코드 작업 완료 후: qa-validator 에이전트 호출 (필수)"
echo "3. 검증 통과 후: task [x] 표시 → git commit → commit ID 기록"
echo "================================"
