"""PRGenerator - GitHub PR 자동 생성기

이상 감지 분석 결과를 바탕으로 코드 수정 제안 및 PR을 자동 생성합니다.

주요 기능:
- 소스코드 조회 (GitHub API)
- 브랜치 생성 및 파일 수정
- Pull Request 생성 (dry-run 모드 지원)

보안:
- allowed_paths 화이트리스트로 수정 가능 경로 제한
- daily_pr_limit으로 일일 PR 생성 제한
"""

import fnmatch
import logging
from dataclasses import dataclass, field
from datetime import datetime, date
from typing import Any, Optional

from github import Github, Auth, GithubException
from github.Repository import Repository
from github.ContentFile import ContentFile

logger = logging.getLogger(__name__)


@dataclass
class CodeFix:
    """코드 수정 정보"""
    file_path: str
    original_code: str
    fixed_code: str
    explanation: str
    test_suggestion: str

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "file_path": self.file_path,
            "original_code": self.original_code,
            "fixed_code": self.fixed_code,
            "explanation": self.explanation,
            "test_suggestion": self.test_suggestion,
        }


@dataclass
class PRResult:
    """PR 생성 결과"""
    success: bool
    message: str
    pr_url: Optional[str] = None
    pr_number: Optional[int] = None
    branch_name: Optional[str] = None
    dry_run: bool = False
    skipped: bool = False
    skip_reason: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "success": self.success,
            "message": self.message,
            "pr_url": self.pr_url,
            "pr_number": self.pr_number,
            "branch_name": self.branch_name,
            "dry_run": self.dry_run,
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
        }


@dataclass
class DailyPRCounter:
    """일일 PR 생성 카운터"""
    date: date = field(default_factory=date.today)
    count: int = 0

    def increment(self) -> None:
        """카운터 증가 (날짜 변경 시 리셋)"""
        today = date.today()
        if self.date != today:
            self.date = today
            self.count = 0
        self.count += 1

    def get_count(self) -> int:
        """현재 카운트 반환 (날짜 변경 시 리셋)"""
        today = date.today()
        if self.date != today:
            self.date = today
            self.count = 0
        return self.count


class PRGenerator:
    """GitHub PR 자동 생성기

    이상 감지 분석 결과를 바탕으로 코드 수정 제안 및 PR을 자동 생성합니다.
    dry-run 모드, allowed_paths 화이트리스트, daily_pr_limit 등의
    안전장치를 제공합니다.
    """

    def __init__(
        self,
        token: Optional[str] = None,
        repo_name: Optional[str] = None,
        config: Optional[dict[str, Any]] = None,
    ):
        """PR 생성기 초기화

        Args:
            token: GitHub Personal Access Token
            repo_name: 레포지토리 이름 (owner/repo 형식)
            config: GitHub 설정 (settings.yml의 github 섹션)
        """
        self.config = config or {}

        # 설정 값 로드
        self.enabled = self.config.get("enabled", False)
        self.dry_run = self.config.get("dry_run", True)
        self.token = token or self.config.get("token")
        self.repo_name = repo_name or self.config.get("repo")
        self.daily_pr_limit = self.config.get("daily_pr_limit", 5)
        self.allowed_paths = self.config.get("allowed_paths", ["src/main/java/**"])
        self.base_branch = self.config.get("base_branch", "main")

        # GitHub 클라이언트 (lazy initialization)
        self._github: Optional[Github] = None
        self._repo: Optional[Repository] = None

        # 일일 PR 카운터
        self._daily_counter = DailyPRCounter()

        logger.info(
            f"PRGenerator initialized - enabled: {self.enabled}, "
            f"dry_run: {self.dry_run}, repo: {self.repo_name}"
        )

    def _get_github(self) -> Github:
        """GitHub 클라이언트 가져오기 (lazy initialization)"""
        if self._github is None:
            if not self.token:
                raise ValueError("GitHub token is required")
            auth = Auth.Token(self.token)
            self._github = Github(auth=auth)
        return self._github

    def _get_repo(self) -> Repository:
        """레포지토리 가져오기 (lazy initialization)"""
        if self._repo is None:
            if not self.repo_name:
                raise ValueError("Repository name is required")
            self._repo = self._get_github().get_repo(self.repo_name)
        return self._repo

    def is_path_allowed(self, file_path: str) -> bool:
        """파일 경로가 화이트리스트에 허용되는지 확인

        Args:
            file_path: 확인할 파일 경로

        Returns:
            허용 여부
        """
        for pattern in self.allowed_paths:
            if fnmatch.fnmatch(file_path, pattern):
                return True
        return False

    def can_create_pr(self) -> tuple[bool, Optional[str]]:
        """PR 생성 가능 여부 확인

        Returns:
            (생성 가능 여부, 불가능 사유)
        """
        if not self.enabled:
            return False, "GitHub PR generation is disabled"

        if not self.token:
            return False, "GitHub token is not configured"

        if not self.repo_name:
            return False, "GitHub repository is not configured"

        current_count = self._daily_counter.get_count()
        if current_count >= self.daily_pr_limit:
            return False, f"Daily PR limit reached ({current_count}/{self.daily_pr_limit})"

        return True, None

    def get_file_content(self, file_path: str, ref: Optional[str] = None) -> Optional[str]:
        """파일 내용 조회

        Args:
            file_path: 파일 경로
            ref: 브랜치 또는 커밋 SHA (기본값: 기본 브랜치)

        Returns:
            파일 내용 (없으면 None)
        """
        try:
            repo = self._get_repo()
            ref = ref or self.base_branch

            content: ContentFile = repo.get_contents(file_path, ref=ref)

            if isinstance(content, list):
                logger.warning(f"Path is a directory: {file_path}")
                return None

            return content.decoded_content.decode("utf-8")

        except GithubException as e:
            if e.status == 404:
                logger.warning(f"File not found: {file_path}")
                return None
            logger.error(f"GitHub API error: {e.status} - {e.data}")
            raise

    def _generate_branch_name(self, fix: CodeFix) -> str:
        """브랜치 이름 생성

        Args:
            fix: 코드 수정 정보

        Returns:
            브랜치 이름
        """
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        # 파일 경로에서 파일명 추출
        file_name = fix.file_path.split("/")[-1].replace(".", "-")
        return f"fix/{file_name}-{timestamp}"

    def _generate_pr_title(self, fix: CodeFix) -> str:
        """PR 제목 생성

        Args:
            fix: 코드 수정 정보

        Returns:
            PR 제목
        """
        file_name = fix.file_path.split("/")[-1]
        # 설명에서 첫 줄만 추출
        short_explanation = fix.explanation.split("\n")[0][:50]
        return f"fix({file_name}): {short_explanation}"

    def _generate_pr_body(self, fix: CodeFix, analysis_summary: Optional[str] = None) -> str:
        """PR 본문 생성

        Args:
            fix: 코드 수정 정보
            analysis_summary: 이상 분석 요약

        Returns:
            PR 본문
        """
        body_parts = [
            "## Summary",
            "",
            fix.explanation,
            "",
            "## Changes",
            "",
            f"- Modified: `{fix.file_path}`",
            "",
            "## Test Suggestion",
            "",
            fix.test_suggestion,
            "",
        ]

        if analysis_summary:
            body_parts.extend([
                "## Related Analysis",
                "",
                analysis_summary,
                "",
            ])

        body_parts.extend([
            "---",
            "*This PR was automatically generated by Monitor Agent.*",
        ])

        return "\n".join(body_parts)

    def create_pr(
        self,
        fix: CodeFix,
        analysis_summary: Optional[str] = None,
        force: bool = False,
    ) -> PRResult:
        """PR 생성

        Args:
            fix: 코드 수정 정보
            analysis_summary: 이상 분석 요약
            force: dry_run 모드 무시 여부

        Returns:
            PRResult: PR 생성 결과
        """
        # 생성 가능 여부 확인
        can_create, reason = self.can_create_pr()
        if not can_create:
            return PRResult(
                success=False,
                message=reason or "Cannot create PR",
                skipped=True,
                skip_reason=reason,
            )

        # 경로 화이트리스트 확인
        if not self.is_path_allowed(fix.file_path):
            return PRResult(
                success=False,
                message=f"Path not allowed: {fix.file_path}",
                skipped=True,
                skip_reason=f"Path '{fix.file_path}' is not in allowed_paths whitelist",
            )

        branch_name = self._generate_branch_name(fix)
        pr_title = self._generate_pr_title(fix)
        pr_body = self._generate_pr_body(fix, analysis_summary)

        # dry-run 모드
        if self.dry_run and not force:
            logger.info(
                f"[DRY-RUN] Would create PR:\n"
                f"  Branch: {branch_name}\n"
                f"  Title: {pr_title}\n"
                f"  File: {fix.file_path}"
            )
            return PRResult(
                success=True,
                message="PR would be created (dry-run mode)",
                branch_name=branch_name,
                dry_run=True,
            )

        try:
            repo = self._get_repo()

            # 1. 기본 브랜치에서 새 브랜치 생성
            base_branch = repo.get_branch(self.base_branch)
            repo.create_git_ref(
                ref=f"refs/heads/{branch_name}",
                sha=base_branch.commit.sha,
            )
            logger.info(f"Created branch: {branch_name}")

            # 2. 파일 수정
            try:
                # 기존 파일이 있는 경우
                content = repo.get_contents(fix.file_path, ref=branch_name)
                repo.update_file(
                    path=fix.file_path,
                    message=f"fix: {fix.explanation.split(chr(10))[0][:50]}",
                    content=fix.fixed_code,
                    sha=content.sha,
                    branch=branch_name,
                )
            except GithubException as e:
                if e.status == 404:
                    # 새 파일 생성
                    repo.create_file(
                        path=fix.file_path,
                        message=f"fix: {fix.explanation.split(chr(10))[0][:50]}",
                        content=fix.fixed_code,
                        branch=branch_name,
                    )
                else:
                    raise

            logger.info(f"Updated file: {fix.file_path}")

            # 3. PR 생성
            pr = repo.create_pull(
                title=pr_title,
                body=pr_body,
                head=branch_name,
                base=self.base_branch,
                draft=False,
            )

            # 카운터 증가
            self._daily_counter.increment()

            logger.info(f"Created PR #{pr.number}: {pr.html_url}")

            return PRResult(
                success=True,
                message="PR created successfully",
                pr_url=pr.html_url,
                pr_number=pr.number,
                branch_name=branch_name,
            )

        except GithubException as e:
            logger.error(f"GitHub API error: {e.status} - {e.data}")
            return PRResult(
                success=False,
                message=f"GitHub API error: {e.status} - {e.data.get('message', 'Unknown error')}",
                branch_name=branch_name,
            )
        except Exception as e:
            logger.error(f"Unexpected error creating PR: {e}")
            return PRResult(
                success=False,
                message=f"Unexpected error: {str(e)}",
                branch_name=branch_name,
            )

    def get_daily_pr_count(self) -> int:
        """오늘 생성한 PR 수 반환

        Returns:
            오늘 생성한 PR 수
        """
        return self._daily_counter.get_count()

    def get_remaining_pr_quota(self) -> int:
        """남은 PR 생성 가능 수 반환

        Returns:
            남은 PR 생성 가능 수
        """
        return max(0, self.daily_pr_limit - self._daily_counter.get_count())

    def close(self) -> None:
        """리소스 정리"""
        if self._github:
            self._github.close()
            self._github = None
            self._repo = None
        logger.info("PRGenerator closed")

    def __enter__(self) -> "PRGenerator":
        """Context Manager 진입"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context Manager 종료"""
        self.close()
