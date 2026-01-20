"""ClaudeAnalyzer - Claude API를 사용한 이상 분석

3단계 파이프라인의 2-3단계:
- 2단계 (classify): Haiku로 이상 여부 빠른 분류
- 3단계 (analyze): Sonnet으로 근본 원인 상세 분석
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml
from anthropic import AsyncAnthropic, APIConnectionError, RateLimitError, APIStatusError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

logger = logging.getLogger(__name__)


@dataclass
class ClassificationResult:
    """분류 결과 (2단계 Haiku)"""
    is_anomaly: bool
    severity: str
    confidence: float
    reason: str
    key_indicators: list[str]
    raw_response: str

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "is_anomaly": self.is_anomaly,
            "severity": self.severity,
            "confidence": self.confidence,
            "reason": self.reason,
            "key_indicators": self.key_indicators,
        }

    def should_escalate(self) -> bool:
        """상세 분석이 필요한지 여부 (medium 이상)"""
        severity_order = ["low", "medium", "high", "critical"]
        return self.severity in severity_order[1:]  # medium, high, critical


@dataclass
class AnalysisResult:
    """상세 분석 결과 (3단계 Sonnet)"""
    summary: str
    root_cause: str
    evidence: list[str]
    impact: dict[str, str]
    recommendations: list[dict[str, str]]
    related_history: Optional[str]
    alert_message: str
    follow_up: str
    raw_response: str

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "summary": self.summary,
            "root_cause": self.root_cause,
            "evidence": self.evidence,
            "impact": self.impact,
            "recommendations": self.recommendations,
            "related_history": self.related_history,
            "alert_message": self.alert_message,
            "follow_up": self.follow_up,
        }


@dataclass
class CodeFixResult:
    """코드 수정 제안 결과 (고도화 기능)"""
    can_fix: bool
    confidence: float
    file_path: Optional[str]
    original_code: Optional[str]
    fixed_code: Optional[str]
    changes: list[dict[str, str]]
    explanation: dict[str, str]
    risk_assessment: dict[str, Any]
    test_suggestion: dict[str, str]
    pr_metadata: dict[str, Any]
    cannot_fix_reason: Optional[str]
    raw_response: str

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "can_fix": self.can_fix,
            "confidence": self.confidence,
            "file_path": self.file_path,
            "original_code": self.original_code,
            "fixed_code": self.fixed_code,
            "changes": self.changes,
            "explanation": self.explanation,
            "risk_assessment": self.risk_assessment,
            "test_suggestion": self.test_suggestion,
            "pr_metadata": self.pr_metadata,
            "cannot_fix_reason": self.cannot_fix_reason,
        }


class ClaudeAnalyzer:
    """Claude API를 사용한 이상 분석기

    3단계 파이프라인:
    1단계: 규칙 기반 필터 (RuleBasedFilter)
    2단계: Haiku - 빠른 분류 (classify)
    3단계: Sonnet - 상세 분석 (analyze)
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        prompts_dir: str = "/app/prompts",
        config: Optional[dict[str, Any]] = None,
    ):
        """분석기 초기화

        Args:
            api_key: Anthropic API 키 (None이면 환경변수 사용)
            prompts_dir: 프롬프트 파일 디렉토리
            config: Claude API 설정 (settings.yml의 claude 섹션)
        """
        self.client = AsyncAnthropic(api_key=api_key)
        self.prompts_dir = Path(prompts_dir)
        self.config = config or {}

        # 모델 설정
        self.classification_model = self.config.get(
            "classification_model", "claude-haiku-3-5-20241022"
        )
        self.analysis_model = self.config.get(
            "analysis_model", "claude-sonnet-4-20250514"
        )
        self.max_retries = self.config.get("max_retries", 3)
        self.history_count = self.config.get("history_count", 10)

        # 프롬프트 로드
        self._classify_prompt: Optional[dict] = None
        self._analyze_prompt: Optional[dict] = None
        self._code_fix_prompt: Optional[dict] = None

        logger.info(
            f"ClaudeAnalyzer initialized - classification: {self.classification_model}, "
            f"analysis: {self.analysis_model}"
        )

    def _load_prompt(self, name: str) -> dict[str, Any]:
        """프롬프트 파일 로드

        Args:
            name: 프롬프트 이름 (classify, analyze)

        Returns:
            프롬프트 설정 딕셔너리
        """
        prompt_path = self.prompts_dir / f"{name}.yml"
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            logger.error(f"Prompt file not found: {prompt_path}")
            raise
        except yaml.YAMLError as e:
            logger.error(f"Failed to parse prompt file: {prompt_path}, error: {e}")
            raise

    @property
    def classify_prompt(self) -> dict[str, Any]:
        """분류 프롬프트 (lazy loading)"""
        if self._classify_prompt is None:
            self._classify_prompt = self._load_prompt("classify")
        return self._classify_prompt

    @property
    def analyze_prompt(self) -> dict[str, Any]:
        """분석 프롬프트 (lazy loading)"""
        if self._analyze_prompt is None:
            self._analyze_prompt = self._load_prompt("analyze")
        return self._analyze_prompt

    @property
    def code_fix_prompt(self) -> dict[str, Any]:
        """코드 수정 프롬프트 (lazy loading)"""
        if self._code_fix_prompt is None:
            self._code_fix_prompt = self._load_prompt("code_fix")
        return self._code_fix_prompt

    def _parse_json_response(self, text: str) -> dict[str, Any]:
        """JSON 응답 파싱

        Claude 응답에서 JSON 블록을 추출하고 파싱합니다.

        Args:
            text: Claude 응답 텍스트

        Returns:
            파싱된 JSON 딕셔너리
        """
        # 코드 블록 내 JSON 추출 시도
        # 주의: JSON 내부에 코드 블록(```)이 있을 수 있으므로 마지막 ```를 찾아야 함
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.rfind("```")  # 마지막 ``` 찾기
            if end > start:
                text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            # 첫 줄바꿈 이후부터 시작 (언어 지정자 스킵)
            newline_pos = text.find("\n", start)
            if newline_pos > start:
                start = newline_pos + 1
            end = text.rfind("```")  # 마지막 ``` 찾기
            if end > start:
                text = text[start:end].strip()

        # JSON 파싱
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # 응답 전체가 JSON인 경우
            text = text.strip()
            if text.startswith("{") and text.endswith("}"):
                return json.loads(text)
            # 제어 문자 제거 후 재시도
            import re
            cleaned = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)
            return json.loads(cleaned)

    @retry(
        retry=retry_if_exception_type((RateLimitError, APIConnectionError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Retrying classify after error: {retry_state.outcome.exception()}"
        ),
    )
    async def classify(
        self,
        metrics_summary: dict[str, Any],
        triggered_rules: list[str],
        error_logs: list[dict[str, Any]],
    ) -> ClassificationResult:
        """이상 여부 분류 (2단계 Haiku)

        규칙 기반 필터를 통과한 데이터를 Claude Haiku로 빠르게 분류합니다.

        Args:
            metrics_summary: 메트릭 요약
            triggered_rules: 트리거된 규칙 목록
            error_logs: 에러 로그 목록

        Returns:
            ClassificationResult: 분류 결과
        """
        prompt = self.classify_prompt

        # 사용자 메시지 생성
        user_content = prompt["user_template"].format(
            metrics_summary=json.dumps(metrics_summary, indent=2, ensure_ascii=False),
            triggered_rules="\n".join(f"- {rule}" for rule in triggered_rules),
            error_logs=json.dumps(
                error_logs[:10], indent=2, ensure_ascii=False
            ),  # 최대 10건
        )

        logger.debug(f"Calling classify with model: {self.classification_model}")

        try:
            response = await self.client.messages.create(
                model=self.classification_model,
                max_tokens=prompt.get("max_tokens", 500),
                temperature=prompt.get("temperature", 0.1),
                system=prompt["system"],
                messages=[{"role": "user", "content": user_content}],
            )

            raw_response = response.content[0].text
            logger.debug(f"Classify raw response: {raw_response}")

            # JSON 파싱
            result = self._parse_json_response(raw_response)

            return ClassificationResult(
                is_anomaly=result.get("is_anomaly", False),
                severity=result.get("severity", "low"),
                confidence=result.get("confidence", 0.0),
                reason=result.get("reason", ""),
                key_indicators=result.get("key_indicators", []),
                raw_response=raw_response,
            )

        except APIStatusError as e:
            logger.error(f"Claude API error in classify: {e.status_code} - {e.message}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse classify response: {e}")
            # 파싱 실패 시 기본 응답 반환
            return ClassificationResult(
                is_anomaly=True,
                severity="medium",
                confidence=0.5,
                reason="응답 파싱 실패, 수동 확인 필요",
                key_indicators=triggered_rules,
                raw_response=raw_response if "raw_response" in locals() else "",
            )

    @retry(
        retry=retry_if_exception_type((RateLimitError, APIConnectionError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Retrying analyze after error: {retry_state.outcome.exception()}"
        ),
    )
    async def analyze(
        self,
        classification: ClassificationResult,
        metrics: dict[str, Any],
        logs: list[dict[str, Any]],
        history: list[dict[str, Any]],
    ) -> AnalysisResult:
        """상세 분석 (3단계 Sonnet)

        분류 단계에서 medium 이상으로 판단된 이상 상황을 상세 분석합니다.

        Args:
            classification: 분류 결과
            metrics: 전체 메트릭 데이터
            logs: 관련 로그 (최근 5분)
            history: 이전 분석 이력 (최근 N건)

        Returns:
            AnalysisResult: 상세 분석 결과
        """
        prompt = self.analyze_prompt

        # 이력 요약 생성
        history_summary = self._format_history(history)

        # 사용자 메시지 생성
        user_content = prompt["user_template"].format(
            severity=classification.severity,
            classification_reason=classification.reason,
            confidence=classification.confidence,
            metrics_json=json.dumps(metrics, indent=2, ensure_ascii=False),
            logs_json=json.dumps(logs[:50], indent=2, ensure_ascii=False),  # 최대 50건
            history_json=history_summary,
        )

        logger.debug(f"Calling analyze with model: {self.analysis_model}")

        try:
            response = await self.client.messages.create(
                model=self.analysis_model,
                max_tokens=prompt.get("max_tokens", 2000),
                temperature=prompt.get("temperature", 0.2),
                system=prompt["system"],
                messages=[{"role": "user", "content": user_content}],
            )

            raw_response = response.content[0].text
            logger.debug(f"Analyze raw response: {raw_response}")

            # JSON 파싱
            result = self._parse_json_response(raw_response)

            return AnalysisResult(
                summary=result.get("summary", ""),
                root_cause=result.get("root_cause", ""),
                evidence=result.get("evidence", []),
                impact=result.get("impact", {}),
                recommendations=result.get("recommendations", []),
                related_history=result.get("related_history"),
                alert_message=result.get("alert_message", ""),
                follow_up=result.get("follow_up", ""),
                raw_response=raw_response,
            )

        except APIStatusError as e:
            logger.error(f"Claude API error in analyze: {e.status_code} - {e.message}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse analyze response: {e}")
            # 파싱 실패 시 기본 응답 반환
            return AnalysisResult(
                summary="분석 응답 파싱 실패",
                root_cause="수동 확인 필요",
                evidence=[classification.reason],
                impact={"current": "알 수 없음", "potential": "알 수 없음"},
                recommendations=[
                    {"action": "수동 확인 필요", "priority": "high", "reason": "자동 분석 실패"}
                ],
                related_history=None,
                alert_message=f"[{classification.severity}] 자동 분석 실패 - 수동 확인 필요",
                follow_up="모든 메트릭 및 로그 수동 검토",
                raw_response=raw_response if "raw_response" in locals() else "",
            )

    def _format_history(self, history: list[dict[str, Any]]) -> str:
        """분석 이력 포맷팅

        Args:
            history: 분석 이력 목록

        Returns:
            포맷된 이력 문자열
        """
        if not history:
            return "이전 분석 이력 없음"

        formatted = []
        for i, h in enumerate(history[: self.history_count], 1):
            formatted.append(
                f"{i}. [{h.get('timestamp', 'N/A')}] "
                f"심각도: {h.get('severity', 'N/A')}, "
                f"원인: {h.get('root_cause', h.get('summary', 'N/A'))}"
            )

        return "\n".join(formatted)

    @retry(
        retry=retry_if_exception_type((RateLimitError, APIConnectionError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        before_sleep=lambda retry_state: logger.warning(
            f"Retrying generate_code_fix after error: {retry_state.outcome.exception()}"
        ),
    )
    async def generate_code_fix(
        self,
        error_type: str,
        error_message: str,
        stack_trace: str,
        root_cause: str,
        severity: str,
        file_path: str,
        source_code: str,
        recent_commits: str = "최근 커밋 이력 없음",
    ) -> CodeFixResult:
        """코드 수정 제안 생성 (고도화 기능)

        에러 정보와 소스 코드를 바탕으로 코드 수정안을 생성합니다.

        Args:
            error_type: 에러 타입 (예: RuntimeException)
            error_message: 에러 메시지
            stack_trace: 스택 트레이스
            root_cause: 분석된 근본 원인
            severity: 심각도
            file_path: 수정 대상 파일 경로
            source_code: 관련 소스 코드
            recent_commits: 최근 관련 커밋 이력

        Returns:
            CodeFixResult: 코드 수정 제안 결과
        """
        prompt = self.code_fix_prompt

        # 사용자 메시지 생성
        from datetime import datetime
        user_content = prompt["user_template"].format(
            timestamp=datetime.utcnow().isoformat(),
            error_type=error_type,
            error_message=error_message,
            stack_trace=stack_trace,
            root_cause=root_cause,
            severity=severity,
            file_path=file_path,
            source_code=source_code,
            recent_commits=recent_commits,
        )

        logger.info(f"Generating code fix for: {file_path}")
        logger.debug(f"Calling generate_code_fix with model: {self.analysis_model}")

        try:
            response = await self.client.messages.create(
                model=self.analysis_model,
                max_tokens=prompt.get("max_tokens", 4000),
                temperature=prompt.get("temperature", 0.1),
                system=prompt["system"],
                messages=[{"role": "user", "content": user_content}],
            )

            raw_response = response.content[0].text
            logger.debug(f"Code fix raw response: {raw_response}")

            # JSON 파싱
            result = self._parse_json_response(raw_response)

            return CodeFixResult(
                can_fix=result.get("can_fix", False),
                confidence=result.get("confidence", 0.0),
                file_path=result.get("file_path"),
                original_code=result.get("original_code"),
                fixed_code=result.get("fixed_code"),
                changes=result.get("changes", []),
                explanation=result.get("explanation", {}),
                risk_assessment=result.get("risk_assessment", {}),
                test_suggestion=result.get("test_suggestion", {}),
                pr_metadata=result.get("pr_metadata", {}),
                cannot_fix_reason=result.get("cannot_fix_reason"),
                raw_response=raw_response,
            )

        except APIStatusError as e:
            logger.error(f"Claude API error in generate_code_fix: {e.status_code} - {e.message}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse code fix response: {e}")
            # 파싱 실패 시 기본 응답 반환
            return CodeFixResult(
                can_fix=False,
                confidence=0.0,
                file_path=None,
                original_code=None,
                fixed_code=None,
                changes=[],
                explanation={},
                risk_assessment={},
                test_suggestion={},
                pr_metadata={},
                cannot_fix_reason="코드 수정 응답 파싱 실패",
                raw_response=raw_response if "raw_response" in locals() else "",
            )

    async def close(self) -> None:
        """리소스 정리"""
        await self.client.close()
        logger.info("ClaudeAnalyzer closed")

    async def __aenter__(self) -> "ClaudeAnalyzer":
        """Context Manager 진입"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context Manager 종료"""
        await self.close()
