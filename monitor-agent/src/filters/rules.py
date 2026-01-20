"""RuleBasedFilter - 규칙 기반 1차 필터링

3단계 파이프라인의 1단계로, 메트릭과 로그를 규칙 기반으로 필터링하여
이상 여부를 판단합니다. 이상 감지 시에만 Claude API를 호출하여 비용을 절감합니다.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FilterResult:
    """필터링 결과"""
    is_anomaly: bool
    triggered_rules: list[str] = field(default_factory=list)
    metrics_summary: dict[str, Any] = field(default_factory=dict)
    error_logs: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "is_anomaly": self.is_anomaly,
            "triggered_rules": self.triggered_rules,
            "metrics_summary": self.metrics_summary,
            "error_logs": self.error_logs
        }


@dataclass
class FilterConfig:
    """필터링 규칙 설정"""
    cpu_threshold: float = 80.0
    memory_threshold: float = 90.0
    error_rate_threshold: float = 5.0
    response_time_threshold_ms: float = 2000.0
    error_log_keywords: list[str] = field(default_factory=lambda: [
        "ERROR", "Exception", "FATAL", "CRITICAL"
    ])


class RuleBasedFilter:
    """규칙 기반 1차 필터

    메트릭과 로그를 분석하여 이상 여부를 판단합니다.
    다음 규칙들을 적용합니다:
    - CPU 사용률 > 임계값 (기본 80%)
    - 메모리 사용률 > 임계값 (기본 90%)
    - 에러율 > 임계값 (기본 5%)
    - 응답 시간 > 임계값 (기본 2000ms)
    - 에러 로그 존재 여부
    """

    def __init__(self, config: dict[str, Any] | None = None):
        """필터 초기화

        Args:
            config: 필터링 설정 (settings.yml의 filter 섹션)
        """
        filter_config = config or {}
        self.config = FilterConfig(
            cpu_threshold=filter_config.get("cpu_threshold", 80.0),
            memory_threshold=filter_config.get("memory_threshold", 90.0),
            error_rate_threshold=filter_config.get("error_rate_threshold", 5.0),
            response_time_threshold_ms=filter_config.get("response_time_threshold_ms", 2000.0),
            error_log_keywords=filter_config.get("error_log_keywords", [
                "ERROR", "Exception", "FATAL", "CRITICAL"
            ])
        )
        logger.info(f"RuleBasedFilter initialized with config: {self.config}")

    def filter(
        self,
        metrics: dict[str, Any],
        logs: list[dict[str, Any]]
    ) -> FilterResult:
        """메트릭과 로그를 필터링하여 이상 여부 판단

        Args:
            metrics: Prometheus에서 수집한 메트릭 데이터
            logs: Loki에서 수집한 로그 데이터

        Returns:
            FilterResult: 필터링 결과
        """
        triggered_rules: list[str] = []
        metrics_summary: dict[str, Any] = {}

        # 메트릭 기반 규칙 체크
        metric_rules = self._check_metrics(metrics)
        triggered_rules.extend(metric_rules["triggered"])
        metrics_summary = metric_rules["summary"]

        # 로그 기반 규칙 체크
        error_logs = self._check_logs(logs)
        if error_logs:
            triggered_rules.append(f"error_logs_found: {len(error_logs)} errors")

        is_anomaly = len(triggered_rules) > 0

        if is_anomaly:
            logger.warning(f"Anomaly detected! Triggered rules: {triggered_rules}")
        else:
            logger.debug("No anomaly detected")

        return FilterResult(
            is_anomaly=is_anomaly,
            triggered_rules=triggered_rules,
            metrics_summary=metrics_summary,
            error_logs=error_logs
        )

    def _check_metrics(self, metrics: dict[str, Any]) -> dict[str, Any]:
        """메트릭 기반 규칙 체크

        Args:
            metrics: 메트릭 데이터

        Returns:
            트리거된 규칙과 메트릭 요약
        """
        triggered: list[str] = []
        summary: dict[str, Any] = {}

        # CPU 사용률 체크
        cpu_usage = self._extract_metric_value(metrics, "cpu")
        if cpu_usage is not None:
            summary["cpu_usage"] = cpu_usage
            if cpu_usage > self.config.cpu_threshold:
                triggered.append(f"high_cpu: {cpu_usage:.1f}% > {self.config.cpu_threshold}%")

        # 메모리 사용률 체크
        memory_usage = self._extract_metric_value(metrics, "memory")
        if memory_usage is not None:
            summary["memory_usage"] = memory_usage
            if memory_usage > self.config.memory_threshold:
                triggered.append(f"high_memory: {memory_usage:.1f}% > {self.config.memory_threshold}%")

        # 에러율 체크
        error_rate = self._extract_metric_value(metrics, "error_rate")
        if error_rate is not None:
            summary["error_rate"] = error_rate
            if error_rate > self.config.error_rate_threshold:
                triggered.append(f"high_error_rate: {error_rate:.2f}% > {self.config.error_rate_threshold}%")

        # 응답 시간 체크
        response_time = self._extract_metric_value(metrics, "response_time")
        if response_time is not None:
            summary["response_time_ms"] = response_time
            if response_time > self.config.response_time_threshold_ms:
                triggered.append(f"slow_response: {response_time:.0f}ms > {self.config.response_time_threshold_ms}ms")

        return {"triggered": triggered, "summary": summary}

    def _extract_metric_value(
        self,
        metrics: dict[str, Any],
        metric_type: str
    ) -> float | None:
        """메트릭 값 추출

        Prometheus 메트릭 응답에서 해당 메트릭 타입의 값을 추출합니다.

        Args:
            metrics: 메트릭 데이터
            metric_type: 추출할 메트릭 타입 (cpu, memory, error_rate, response_time)

        Returns:
            메트릭 값 또는 None
        """
        metric_keys = {
            "cpu": ["process_cpu_usage", "system_cpu_usage", "cpu_usage"],
            "memory": ["jvm_memory_used_bytes", "process_memory_usage", "memory_usage"],
            "error_rate": ["http_server_requests_error_rate", "error_rate"],
            "response_time": ["http_server_requests_seconds_mean", "response_time_ms"]
        }

        keys = metric_keys.get(metric_type, [])

        for key in keys:
            if key in metrics:
                value = metrics[key]
                # None 값은 스킵
                if value is None:
                    continue
                # 퍼센트 변환 필요 여부 확인
                if metric_type in ["cpu", "memory"] and 0 <= value <= 1:
                    return value * 100
                # 응답 시간은 초 → 밀리초 변환
                if metric_type == "response_time" and value < 100:
                    return value * 1000
                return float(value)

        return None

    def _check_logs(self, logs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """로그 기반 규칙 체크

        에러 키워드를 포함하는 로그를 필터링합니다.

        Args:
            logs: 로그 데이터 리스트

        Returns:
            에러 로그 리스트
        """
        error_logs: list[dict[str, Any]] = []

        for log in logs:
            log_message = self._extract_log_message(log)
            if self._is_error_log(log_message):
                error_logs.append(log)

        return error_logs

    def _extract_log_message(self, log: dict[str, Any]) -> str:
        """로그 메시지 추출

        다양한 로그 포맷을 지원합니다.

        Args:
            log: 로그 항목

        Returns:
            로그 메시지 문자열
        """
        # Loki 로그 포맷: values 배열 내 [timestamp, message]
        if "values" in log:
            for value in log["values"]:
                if isinstance(value, list) and len(value) >= 2:
                    return str(value[1])

        # JSON 포맷 로그
        if "message" in log:
            return str(log["message"])
        if "msg" in log:
            return str(log["msg"])
        if "log" in log:
            return str(log["log"])

        # 문자열 로그
        if isinstance(log, str):
            return log

        return str(log)

    def _is_error_log(self, message: str) -> bool:
        """에러 로그 여부 판단

        Args:
            message: 로그 메시지

        Returns:
            에러 로그 여부
        """
        message_upper = message.upper()
        return any(keyword.upper() in message_upper for keyword in self.config.error_log_keywords)

    def update_config(self, new_config: dict[str, Any]) -> None:
        """필터 설정 업데이트

        Args:
            new_config: 새 설정값
        """
        if "cpu_threshold" in new_config:
            self.config.cpu_threshold = new_config["cpu_threshold"]
        if "memory_threshold" in new_config:
            self.config.memory_threshold = new_config["memory_threshold"]
        if "error_rate_threshold" in new_config:
            self.config.error_rate_threshold = new_config["error_rate_threshold"]
        if "response_time_threshold_ms" in new_config:
            self.config.response_time_threshold_ms = new_config["response_time_threshold_ms"]
        if "error_log_keywords" in new_config:
            self.config.error_log_keywords = new_config["error_log_keywords"]

        logger.info(f"Filter config updated: {self.config}")
