---
name: git-worktree
description: Git worktree 사용법을 설명하고 실습을 도와줍니다. 여러 브랜치를 동시에 작업하거나, worktree 생성/삭제/병합 방법을 알고 싶을 때 사용합니다.
---

# Git Worktree 가이드

Git worktree는 하나의 저장소에서 여러 작업 디렉토리를 동시에 유지할 수 있게 해주는 기능입니다.

## 핵심 개념

```
📁 project/              ← main 브랜치 (원본)
📁 project-feature/      ← feature 브랜치 (worktree)
📁 project-hotfix/       ← hotfix 브랜치 (worktree)

모두 같은 Git 저장소(.git)를 공유!
```

**한 줄 요약**: 같은 저장소를 여러 폴더에서 다른 브랜치로 동시에 열기

## 기본 명령어

### Worktree 생성

```bash
# 새 브랜치 + worktree 동시 생성
git worktree add ../project-feature -b feature/new-feature

# 기존 브랜치로 worktree 생성
git worktree add ../project-hotfix hotfix/bug-123
```

### Worktree 목록 확인

```bash
git worktree list
```

### Worktree 제거

```bash
# 정상 제거
git worktree remove ../project-feature

# 폴더를 직접 삭제한 경우 정리
git worktree prune
```

### Worktree 이동

```bash
# 폴더 위치 변경 (mv 사용 금지!)
git worktree move ../project-feature ../new-location
```

## 기존 방식 vs Worktree 방식

### 기존 방식 (브랜치 전환)

```
📁 project/
│
│  [main 브랜치에서 작업 중...]
│
│  $ git checkout feature/new
│
│  ⚠️ 문제:
│  - 작업 중인 파일 stash 해야 함
│  - 실행 중인 서버 중단해야 함
│  - 다시 돌아올 때 재설정 필요
```

### Worktree 방식

```
📁 project/          ← main (서버 실행 중)
📁 project-feature/  ← feature (동시 개발)

브랜치 전환 없이 폴더만 이동!
```

## 장점

| 항목 | 설명 |
|------|------|
| 병렬 작업 | 여러 브랜치 동시 작업 가능 |
| 환경 유지 | 각 worktree에서 서버/빌드 상태 유지 |
| 코드 비교 | 두 버전을 나란히 열어서 비교 |
| 빠른 전환 | stash 없이 폴더 이동으로 전환 |

## 제한사항

| 항목 | 설명 |
|------|------|
| 브랜치 중복 불가 | 같은 브랜치를 여러 worktree에서 체크아웃 불가 |
| 메인 삭제 불가 | 원본 worktree(처음 clone한 곳)는 삭제 불가 |
| 경로 이동 주의 | `mv` 대신 `git worktree move` 사용 필수 |
| 서브모듈 | 각 worktree에서 별도 `git submodule init` 필요 |

## 병합 방법

### 로컬 병합 (Main Worktree에서)

```bash
# 1. main worktree로 이동
cd ~/project

# 2. feature 브랜치 병합
git merge feature/new-feature

# 3. worktree 정리
git worktree remove ../project-feature
git branch -d feature/new-feature
```

### PR 병합

```bash
# 1. feature worktree에서 push
cd ~/project-feature
git push origin feature/new-feature

# 2. GitHub/GitLab에서 PR 생성 및 머지

# 3. 로컬 정리 (main worktree에서)
cd ~/project
git pull origin main
git worktree remove ../project-feature
git branch -d feature/new-feature
```

## 전체 워크플로우 예시

```bash
# === 1. 새 기능 개발 시작 ===
cd ~/project
git worktree add ../project-feature -b feature/new-feature

# === 2. 개발 진행 ===
cd ~/project-feature
# ... 코드 작성 ...
git add .
git commit -m "feat: 새 기능 구현"

# === 3. 개발 완료, 병합 ===
cd ~/project
git merge feature/new-feature

# === 4. 정리 ===
git worktree remove ../project-feature
git branch -d feature/new-feature

# === 5. 확인 ===
git worktree list
```

## 주의사항

### Feature Worktree에서 Main 체크아웃 불가

```bash
# ❌ 안됨
cd ~/project-feature
git checkout main  # 에러! main은 다른 worktree에서 사용 중

# ✅ 대신
cd ~/project       # main worktree로 이동
```

### 폴더 직접 조작 금지

```bash
# ❌ 잘못된 방법
mv ../project-feature ../new-location
rm -rf ../project-feature

# ✅ 올바른 방법
git worktree move ../project-feature ../new-location
git worktree remove ../project-feature
```

## 요약 표

| 항목 | 가능 여부 |
|------|----------|
| 여러 브랜치 → 여러 worktree | ✅ 가능 |
| 같은 브랜치 → 여러 worktree | ❌ 불가 |
| worktree 개수 제한 | ✅ 제한 없음 |
| 메인 worktree 삭제 | ❌ 불가 |
| worktree 간 파일 공유 | ❌ 각각 독립 |
| .git 히스토리 공유 | ✅ 공유됨 |
