"""GitHub - PR 자동 생성 모듈 (고도화)

이상 감지 분석 결과를 바탕으로 코드 수정 제안 및 PR을 자동 생성합니다.

주요 기능:
- 소스코드 조회 (GitHub API)
- 브랜치 생성 및 파일 수정
- Pull Request 생성 (dry-run 모드 지원)

보안:
- allowed_paths 화이트리스트로 수정 가능 경로 제한
- daily_pr_limit으로 일일 PR 생성 제한
"""

from .pr_generator import PRGenerator, PRResult, CodeFix

__all__ = ["PRGenerator", "PRResult", "CodeFix"]
