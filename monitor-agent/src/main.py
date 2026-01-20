"""
Monitor Agent - Claude AI 기반 서버 모니터링 및 이상감지 시스템

3단계 파이프라인:
1. 규칙 기반 필터 (로컬, 무료)
2. Haiku - 빠른 분류 (저렴)
3. Sonnet - 상세 분석 (균형)
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Literal, Optional

import yaml
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# 내부 모듈 임포트
from collectors import PrometheusCollector, LokiCollector
from analyzers import ClaudeAnalyzer, ClassificationResult, AnalysisResult, CodeFixResult
from filters import RuleBasedFilter
from storage import HistoryStorage
from notifiers import SlackNotifier, WebhookNotifier
from github_pr import PRGenerator, CodeFix, PRResult

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


# ================== Alertmanager 페이로드 모델 ==================

class AlertmanagerAlert(BaseModel):
    """Alertmanager 개별 알림"""
    status: str  # "firing" | "resolved"
    labels: dict[str, str]
    annotations: dict[str, str]
    startsAt: datetime
    endsAt: datetime
    generatorURL: str = ""
    fingerprint: Optional[str] = None


class AlertmanagerPayload(BaseModel):
    """Alertmanager Webhook 페이로드"""
    receiver: str
    status: Literal["firing", "resolved"]
    alerts: list[AlertmanagerAlert]
    groupLabels: dict[str, str] = Field(default_factory=dict)
    commonLabels: dict[str, str] = Field(default_factory=dict)
    commonAnnotations: dict[str, str] = Field(default_factory=dict)
    externalURL: str = ""
    version: str = "4"
    groupKey: str = ""


class AlertProcessingResult(BaseModel):
    """알림 처리 결과"""
    alert_fingerprint: str
    status: str
    severity: str
    analyzed: bool
    classification: Optional[dict] = None
    analysis: Optional[dict] = None
    code_fix: Optional[dict] = None
    pr_result: Optional[dict] = None
    notifications_sent: dict[str, bool] = Field(default_factory=dict)


def load_config() -> dict[str, Any]:
    """설정 파일 로드 및 환경 변수 치환"""
    config_path = os.path.join(os.path.dirname(__file__), "..", "config", "settings.yml")

    with open(config_path, "r") as f:
        content = f.read()

    # 환경 변수 치환
    for key, value in os.environ.items():
        content = content.replace(f"${{{key}}}", value)

    return yaml.safe_load(content)


# 전역 설정 및 스케줄러
config: dict[str, Any] = {}
scheduler = AsyncIOScheduler()

# 전역 모듈 인스턴스 (lifespan에서 초기화)
prometheus_collector: Optional[PrometheusCollector] = None
loki_collector: Optional[LokiCollector] = None
rule_filter: Optional[RuleBasedFilter] = None
claude_analyzer: Optional[ClaudeAnalyzer] = None
history_storage: Optional[HistoryStorage] = None
slack_notifier: Optional[SlackNotifier] = None
webhook_notifier: Optional[WebhookNotifier] = None
pr_generator: Optional[PRGenerator] = None


async def monitoring_job():
    """주기적 모니터링 작업 (1분마다 실행)

    3단계 파이프라인:
    1. 규칙 기반 필터 (로컬, 무료) - 메트릭/로그 수집 및 1차 필터링
    2. Haiku - 빠른 분류 (저렴) - 이상 여부 확인 및 심각도 분류
    3. Sonnet - 상세 분석 (균형) - 근본 원인 분석 및 조치 제안
    """
    logger.info("Starting monitoring cycle...")

    try:
        # 1. 메트릭 수집
        metrics_data = {}
        if prometheus_collector:
            try:
                metrics_data = await prometheus_collector.collect_all_metrics()
                logger.info(f"Collected metrics: cpu={metrics_data.get('cpu_usage')}, "
                           f"memory={metrics_data.get('memory_bytes')}, "
                           f"error_rate={metrics_data.get('http_error_rate')}")
            except Exception as e:
                logger.warning(f"Failed to collect metrics: {e}")

        # 2. 로그 수집
        logs_data: list[dict[str, Any]] = []
        all_logs_response = {}
        if loki_collector:
            try:
                all_logs_response = await loki_collector.collect_all_logs(job="spring-app", minutes=5)
                # error_logs, warn_logs, exception_logs 병합
                logs_data = (
                    all_logs_response.get("error_logs", []) +
                    all_logs_response.get("warn_logs", []) +
                    all_logs_response.get("exception_logs", [])
                )
                logger.info(f"Collected logs: error={all_logs_response.get('error_count', 0)}, "
                           f"warn={all_logs_response.get('warn_count', 0)}, "
                           f"exception={all_logs_response.get('exception_count', 0)}")
            except Exception as e:
                logger.warning(f"Failed to collect logs: {e}")

        # 3. 규칙 기반 1차 필터링
        filter_result = None
        if rule_filter:
            filter_result = rule_filter.filter(metrics_data, logs_data)
            logger.info(f"Filter result: is_anomaly={filter_result.is_anomaly}, "
                       f"triggered_rules={filter_result.triggered_rules}")

            # 이상이 감지되지 않으면 종료
            if not filter_result.is_anomaly:
                logger.info("No anomaly detected, monitoring cycle completed")
                return

        # 이상 감지됨 - Claude 분석 파이프라인 진행
        logger.warning(f"Anomaly detected! Triggered rules: {filter_result.triggered_rules if filter_result else 'N/A'}")

        # 4. Claude 분류 (Haiku) - 빠른 분류
        classification = None
        if claude_analyzer and filter_result:
            try:
                classification = await claude_analyzer.classify(
                    metrics_summary=filter_result.metrics_summary,
                    triggered_rules=filter_result.triggered_rules,
                    error_logs=filter_result.error_logs,
                )
                logger.info(f"Classification result: is_anomaly={classification.is_anomaly}, "
                           f"severity={classification.severity}, reason={classification.reason}")

                # 분류 결과: 이상 아님 또는 low severity면 상세 분석 스킵
                if not classification.is_anomaly:
                    logger.info("Classification determined no real anomaly, skipping detailed analysis")
                    return

                if not classification.should_escalate():
                    logger.info(f"Severity {classification.severity} does not require escalation, skipping detailed analysis")
                    return

            except Exception as e:
                logger.error(f"Classification failed: {e}", exc_info=True)
                return

        # 5. Claude 상세 분석 (Sonnet) - medium 이상만
        analysis = None
        if claude_analyzer and classification:
            try:
                # 이전 이력 조회
                history = []
                if history_storage:
                    history = await history_storage.get_recent_history(limit=10)

                analysis = await claude_analyzer.analyze(
                    classification=classification,
                    metrics=metrics_data,
                    logs=logs_data,
                    history=history,
                )
                logger.info(f"Analysis completed: summary={analysis.summary[:100] if analysis.summary else 'N/A'}...")

            except Exception as e:
                logger.error(f"Analysis failed: {e}", exc_info=True)
                return

        # 6. 분석 결과 저장
        if history_storage and classification and analysis:
            try:
                await history_storage.save_analysis(
                    severity=classification.severity,
                    summary=analysis.summary,
                    root_cause=analysis.root_cause,
                    evidence=analysis.evidence,
                    recommendations=analysis.recommendations,
                    alert_message=analysis.alert_message,
                    metrics_snapshot=metrics_data,
                    logs_snapshot=logs_data[:10],
                )
                logger.info("Analysis saved to history storage")
            except Exception as e:
                logger.error(f"Failed to save analysis: {e}", exc_info=True)

        # 7. 알림 전송
        if classification and analysis:
            # Slack 알림
            if slack_notifier:
                try:
                    slack_result = await slack_notifier.send(
                        severity=classification.severity,
                        summary=analysis.summary,
                        root_cause=analysis.root_cause,
                        recommendations=analysis.recommendations,
                        alert_message=analysis.alert_message,
                    )
                    if slack_result.success:
                        logger.info("Slack notification sent successfully")
                    elif slack_result.skipped:
                        logger.info(f"Slack notification skipped: {slack_result.message}")
                    else:
                        logger.warning(f"Slack notification failed: {slack_result.message}")
                except Exception as e:
                    logger.error(f"Slack notification error: {e}", exc_info=True)

            # Webhook 알림
            if webhook_notifier:
                try:
                    webhook_result = await webhook_notifier.send(
                        severity=classification.severity,
                        summary=analysis.summary,
                        root_cause=analysis.root_cause,
                        evidence=analysis.evidence,
                        impact=analysis.impact,
                        recommendations=analysis.recommendations,
                        alert_message=analysis.alert_message,
                        follow_up=analysis.follow_up,
                        metrics_snapshot=metrics_data,
                        logs_snapshot=logs_data[:10],
                    )
                    if webhook_result.success:
                        logger.info("Webhook notification sent successfully")
                    elif webhook_result.skipped:
                        logger.info(f"Webhook notification skipped: {webhook_result.message}")
                    else:
                        logger.warning(f"Webhook notification failed: {webhook_result.message}")
                except Exception as e:
                    logger.error(f"Webhook notification error: {e}", exc_info=True)

        # 8. 코드 수정 제안 (고도화 기능)
        if pr_generator and pr_generator.enabled and classification and analysis:
            try:
                # 가상의 alert 생성 (monitoring_job에서는 Alertmanager alert가 없으므로)
                mock_alert = AlertmanagerAlert(
                    status="firing",
                    labels={"alertname": "monitoring_job_anomaly", "severity": classification.severity},
                    annotations={"summary": analysis.summary, "description": analysis.root_cause},
                    startsAt=datetime.utcnow(),
                    endsAt=datetime.utcnow(),
                    fingerprint=f"monitoring_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                )

                # 코드 수정 제안 결과를 저장할 임시 객체
                result = AlertProcessingResult(
                    alert_fingerprint=mock_alert.fingerprint or "monitoring_job",
                    status="firing",
                    severity=classification.severity,
                    analyzed=True,
                )

                await _generate_code_fix_and_pr(
                    alert=mock_alert,
                    classification=classification,
                    analysis=analysis,
                    logs_data=logs_data,
                    result=result,
                )

                if result.code_fix:
                    logger.info(f"Code fix generated: can_fix={result.code_fix.get('can_fix')}, "
                               f"confidence={result.code_fix.get('confidence')}")
                if result.pr_result:
                    logger.info(f"PR result: success={result.pr_result.get('success')}, "
                               f"url={result.pr_result.get('pr_url')}")

            except Exception as e:
                logger.error(f"Code fix generation error: {e}", exc_info=True)

        logger.info("Monitoring cycle completed with anomaly handling")

    except Exception as e:
        logger.error(f"Monitoring cycle failed: {e}", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 라이프사이클 관리"""
    global config, prometheus_collector, loki_collector, rule_filter
    global claude_analyzer, history_storage, slack_notifier, webhook_notifier, pr_generator

    # 시작 시
    logger.info("Monitor Agent starting...")
    config = load_config()

    # 모듈 초기화
    collection_config = config.get("collection", {})
    notification_config = config.get("notification", {})
    claude_config = config.get("claude", {})

    # Collectors
    prometheus_collector = PrometheusCollector(
        base_url=collection_config.get("prometheus_url", "http://prometheus:9090")
    )
    loki_collector = LokiCollector(
        base_url=collection_config.get("loki_url", "http://loki:3100")
    )

    # Filter (설정 파일의 filter 섹션 전달)
    filter_config = config.get("filter", {})
    rule_filter = RuleBasedFilter(config=filter_config)

    # Analyzer
    claude_analyzer = ClaudeAnalyzer(
        prompts_dir="/app/prompts",
        config=claude_config,
    )

    # Storage
    history_storage = HistoryStorage(db_path="/app/data/history.db")
    await history_storage.initialize()

    # Notifiers
    slack_notifier = SlackNotifier(
        webhook_url=notification_config.get("slack_webhook_url"),
        cooldown_minutes=notification_config.get("cooldown_minutes", 30),
    )
    webhook_notifier = WebhookNotifier(
        webhook_url=notification_config.get("custom_webhook_url"),
        cooldown_minutes=notification_config.get("cooldown_minutes", 30),
    )

    # PRGenerator (고도화 기능)
    github_config = config.get("github", {})
    pr_generator = PRGenerator(config=github_config)
    logger.info(
        f"PRGenerator initialized - enabled: {pr_generator.enabled}, "
        f"dry_run: {pr_generator.dry_run}"
    )

    logger.info("All modules initialized successfully")

    # 스케줄러 시작
    interval = collection_config.get("interval_seconds", 60)
    scheduler.add_job(monitoring_job, "interval", seconds=interval, id="monitoring")
    scheduler.start()
    logger.info(f"Scheduler started with {interval}s interval")

    yield

    # 종료 시
    logger.info("Monitor Agent shutting down...")
    scheduler.shutdown(wait=False)

    # 리소스 정리
    if claude_analyzer:
        await claude_analyzer.close()
    if slack_notifier:
        await slack_notifier.close()
    if webhook_notifier:
        await webhook_notifier.close()
    if pr_generator:
        pr_generator.close()
    # HistoryStorage는 각 쿼리마다 연결을 열고 닫으므로 별도 close 불필요

    logger.info("All resources cleaned up")


app = FastAPI(
    title="Monitor Agent",
    description="Claude AI 기반 서버 모니터링 및 이상감지 시스템",
    version="0.1.0",
    lifespan=lifespan
)


@app.get("/health")
async def health_check():
    """헬스체크 엔드포인트"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "scheduler_running": scheduler.running
    }


@app.get("/status")
async def get_status():
    """상태 조회 엔드포인트"""
    return {
        "status": "running",
        "config": {
            "collection_interval": config.get("collection", {}).get("interval_seconds"),
            "prometheus_url": config.get("collection", {}).get("prometheus_url"),
            "loki_url": config.get("collection", {}).get("loki_url"),
        },
        "scheduler": {
            "running": scheduler.running,
            "jobs": [job.id for job in scheduler.get_jobs()]
        }
    }


def _extract_error_info_from_logs(logs: list[dict[str, Any]]) -> dict[str, str]:
    """로그에서 에러 정보 추출

    Args:
        logs: 에러 로그 목록

    Returns:
        에러 정보 (error_type, error_message, stack_trace, file_path)
    """
    error_type = "Unknown"
    error_message = ""
    stack_trace = ""
    file_path = ""

    for log in logs:
        log_text = log.get("message", "") or log.get("line", "") or str(log)

        # Exception 타입 추출
        if "Exception" in log_text or "Error" in log_text:
            # java.lang.RuntimeException: message 형식
            import re
            exception_match = re.search(r'(\w+(?:\.\w+)*(?:Exception|Error))[:\s]+(.+?)(?:\n|$)', log_text)
            if exception_match:
                error_type = exception_match.group(1).split(".")[-1]
                error_message = exception_match.group(2).strip()

        # 스택 트레이스 수집
        if "at " in log_text or "Caused by" in log_text:
            stack_trace += log_text + "\n"

        # 파일 경로 추출 (Java 스택 트레이스에서)
        # 예: at com.example.app.controller.TestController.error(TestController.java:27)
        file_match = re.search(r'at\s+([\w.]+)\.([\w]+)\(([\w]+\.java):(\d+)\)', log_text) if 'at ' in log_text else None
        if file_match and not file_path:
            full_package = file_match.group(1)  # com.example.app.controller.TestController
            java_file = file_match.group(3)     # TestController.java
            # 패키지 경로를 파일 경로로 변환 (마지막 요소는 클래스명이므로 제외)
            package_parts = full_package.split(".")
            # 클래스명 제외하고 패키지 경로만 사용
            package_path = "/".join(package_parts[:-1]) if len(package_parts) > 1 else full_package.replace(".", "/")
            # spring-app 디렉토리 접두사 추가 (GitHub 레포 구조에 맞춤)
            file_path = f"spring-app/src/main/java/{package_path}/{java_file}"

    return {
        "error_type": error_type,
        "error_message": error_message or "No error message found",
        "stack_trace": stack_trace or "No stack trace available",
        "file_path": file_path or "spring-app/src/main/java/com/example/app/controller/TestController.java",
    }


async def _generate_code_fix_and_pr(
    alert: AlertmanagerAlert,
    classification: ClassificationResult,
    analysis: AnalysisResult,
    logs_data: list[dict[str, Any]],
    result: AlertProcessingResult,
) -> None:
    """코드 수정 제안 생성 및 PR 생성 (고도화 기능)

    Args:
        alert: Alertmanager 알림
        classification: 분류 결과
        analysis: 분석 결과
        logs_data: 로그 데이터
        result: 처리 결과 (업데이트됨)
    """
    fingerprint = alert.fingerprint or alert.labels.get("alertname", "unknown")

    try:
        # 에러 정보 추출
        error_info = _extract_error_info_from_logs(logs_data)

        # 소스 코드 가져오기 (GitHub API 사용)
        source_code = ""
        if pr_generator:
            source_code = pr_generator.get_file_content(error_info["file_path"]) or ""

        if not source_code:
            logger.warning(f"Could not fetch source code for {error_info['file_path']}")
            # 소스 코드 없이도 수정 제안 시도 (Claude가 일반적인 조언 제공)
            source_code = "// Source code not available"

        # Claude에게 코드 수정 제안 요청
        if claude_analyzer:
            code_fix_result = await claude_analyzer.generate_code_fix(
                error_type=error_info["error_type"],
                error_message=error_info["error_message"],
                stack_trace=error_info["stack_trace"],
                root_cause=analysis.root_cause,
                severity=classification.severity,
                file_path=error_info["file_path"],
                source_code=source_code,
            )

            result.code_fix = code_fix_result.to_dict()
            logger.info(
                f"Code fix generated - can_fix: {code_fix_result.can_fix}, "
                f"confidence: {code_fix_result.confidence}"
            )

            # PR 생성 (수정 가능하고 confidence가 높을 때만)
            if code_fix_result.can_fix and code_fix_result.confidence >= 0.7:
                if pr_generator and code_fix_result.file_path and code_fix_result.fixed_code:
                    code_fix = CodeFix(
                        file_path=code_fix_result.file_path,
                        original_code=code_fix_result.original_code or "",
                        fixed_code=code_fix_result.fixed_code,
                        explanation=code_fix_result.explanation.get("solution", "자동 수정"),
                        test_suggestion=code_fix_result.test_suggestion.get("unit_test", ""),
                    )

                    pr_result = pr_generator.create_pr(
                        fix=code_fix,
                        analysis_summary=analysis.summary,
                    )

                    result.pr_result = pr_result.to_dict()
                    logger.info(
                        f"PR creation result - success: {pr_result.success}, "
                        f"dry_run: {pr_result.dry_run}, url: {pr_result.pr_url}"
                    )
            else:
                logger.info(
                    f"Skipping PR creation - can_fix: {code_fix_result.can_fix}, "
                    f"confidence: {code_fix_result.confidence}"
                )

    except Exception as e:
        logger.error(f"Error generating code fix for {fingerprint}: {e}", exc_info=True)


async def process_alert(alert: AlertmanagerAlert) -> AlertProcessingResult:
    """개별 알림 처리 (Claude 분석 및 알림 전송)

    Args:
        alert: Alertmanager 알림

    Returns:
        AlertProcessingResult: 처리 결과
    """
    fingerprint = alert.fingerprint or f"{alert.labels.get('alertname', 'unknown')}"
    severity = alert.labels.get("severity", "medium")

    logger.info(f"Processing alert: {fingerprint} (severity: {severity})")

    result = AlertProcessingResult(
        alert_fingerprint=fingerprint,
        status=alert.status,
        severity=severity,
        analyzed=False,
        notifications_sent={},
    )

    # resolved 상태면 분석 스킵
    if alert.status == "resolved":
        logger.info(f"Alert {fingerprint} resolved, skipping analysis")
        return result

    try:
        # 1. 메트릭/로그 수집 (최근 5분)
        metrics_data = {}
        logs_data = []

        if prometheus_collector:
            metrics_data = await prometheus_collector.collect_all_metrics()

        if loki_collector:
            logs_response = await loki_collector.collect_all_logs(job="spring-app", minutes=5)
            # error_logs와 warn_logs 병합
            logs_data = logs_response.get("error_logs", []) + logs_response.get("warn_logs", [])

        # 2. 분류 (Haiku)
        classification = None
        if claude_analyzer:
            triggered_rules = [
                f"{alert.labels.get('alertname', 'unknown')}: {alert.annotations.get('summary', '')}"
            ]

            classification = await claude_analyzer.classify(
                metrics_summary=metrics_data,
                triggered_rules=triggered_rules,
                error_logs=logs_data,
            )

            result.classification = classification.to_dict()
            logger.info(
                f"Classification result: is_anomaly={classification.is_anomaly}, "
                f"severity={classification.severity}"
            )

            # 3. 상세 분석 (Sonnet) - medium 이상만
            if classification.should_escalate():
                # 이전 이력 조회
                history = []
                if history_storage:
                    history = await history_storage.get_recent_history(limit=10)

                analysis = await claude_analyzer.analyze(
                    classification=classification,
                    metrics=metrics_data,
                    logs=logs_data,
                    history=history,
                )

                result.analysis = analysis.to_dict()
                result.analyzed = True

                # 4. 이력 저장
                if history_storage:
                    await history_storage.save_analysis(
                        severity=classification.severity,
                        summary=analysis.summary,
                        root_cause=analysis.root_cause,
                        evidence=analysis.evidence,
                        recommendations=analysis.recommendations,
                        alert_message=analysis.alert_message,
                        metrics_snapshot=metrics_data,
                        logs_snapshot=logs_data[:10],
                    )

                # 5. 알림 전송
                # Slack 알림
                if slack_notifier:
                    slack_result = await slack_notifier.send(
                        severity=classification.severity,
                        summary=analysis.summary,
                        root_cause=analysis.root_cause,
                        recommendations=analysis.recommendations,
                        alert_message=analysis.alert_message,
                    )
                    result.notifications_sent["slack"] = slack_result.success
                    if not slack_result.success and not slack_result.skipped:
                        logger.warning(f"Slack notification failed: {slack_result.message}")

                # Webhook 알림
                if webhook_notifier:
                    webhook_result = await webhook_notifier.send(
                        severity=classification.severity,
                        summary=analysis.summary,
                        root_cause=analysis.root_cause,
                        evidence=analysis.evidence,
                        impact=analysis.impact,
                        recommendations=analysis.recommendations,
                        alert_message=analysis.alert_message,
                        follow_up=analysis.follow_up,
                        metrics_snapshot=metrics_data,
                        logs_snapshot=logs_data[:10],
                    )
                    result.notifications_sent["webhook"] = webhook_result.success
                    if not webhook_result.success and not webhook_result.skipped:
                        logger.warning(f"Webhook notification failed: {webhook_result.message}")

                logger.info(f"Alert {fingerprint} analyzed and notifications sent")

                # 6. 코드 수정 제안 (고도화 기능)
                if pr_generator and pr_generator.enabled:
                    await _generate_code_fix_and_pr(
                        alert=alert,
                        classification=classification,
                        analysis=analysis,
                        logs_data=logs_data,
                        result=result,
                    )
            else:
                logger.info(
                    f"Alert {fingerprint} classified as {classification.severity}, "
                    "skipping detailed analysis"
                )

    except Exception as e:
        logger.error(f"Error processing alert {fingerprint}: {e}", exc_info=True)

    return result


@app.post("/webhook/alertmanager")
async def alertmanager_webhook(
    payload: AlertmanagerPayload,
    background_tasks: BackgroundTasks,
):
    """Alertmanager 알림 수신 엔드포인트

    Alertmanager에서 전송한 알림을 수신하여 처리합니다.
    - firing 알림: Claude 분석 파이프라인 실행
    - resolved 알림: 로깅만 수행
    """
    logger.info(
        f"Received alertmanager webhook: status={payload.status}, "
        f"alerts_count={len(payload.alerts)}, receiver={payload.receiver}"
    )

    # 처리 결과 수집
    results: list[AlertProcessingResult] = []

    # 알림별 처리 (비동기 병렬 처리)
    firing_alerts = [a for a in payload.alerts if a.status == "firing"]
    resolved_alerts = [a for a in payload.alerts if a.status == "resolved"]

    # Resolved 알림은 로깅만
    for alert in resolved_alerts:
        fingerprint = alert.fingerprint or alert.labels.get("alertname", "unknown")
        logger.info(f"Alert resolved: {fingerprint}")
        results.append(AlertProcessingResult(
            alert_fingerprint=fingerprint,
            status="resolved",
            severity=alert.labels.get("severity", "low"),
            analyzed=False,
        ))

    # Firing 알림 처리
    if firing_alerts:
        processing_tasks = [process_alert(alert) for alert in firing_alerts]
        firing_results = await asyncio.gather(*processing_tasks, return_exceptions=True)

        for result in firing_results:
            if isinstance(result, Exception):
                logger.error(f"Alert processing failed: {result}")
            else:
                results.append(result)

    return {
        "status": "processed",
        "alerts_received": len(payload.alerts),
        "alerts_firing": len(firing_alerts),
        "alerts_resolved": len(resolved_alerts),
        "results": [r.model_dump() for r in results],
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/analyze")
async def trigger_analysis():
    """수동 분석 트리거 엔드포인트"""
    logger.info("Manual analysis triggered")

    # 즉시 모니터링 작업 실행
    asyncio.create_task(monitoring_job())

    return {"status": "analysis_triggered", "timestamp": datetime.utcnow().isoformat()}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
