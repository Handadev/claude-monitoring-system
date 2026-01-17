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
from typing import Any

import yaml
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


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


async def monitoring_job():
    """주기적 모니터링 작업 (1분마다 실행)"""
    logger.info("Starting monitoring cycle...")

    try:
        # TODO: Wave 5에서 구현
        # 1. collectors로 메트릭/로그 수집
        # 2. filters로 1차 필터링
        # 3. 이상 감지 시 analyzers로 분석
        # 4. 분석 결과 storage에 저장
        # 5. 필요시 notifiers로 알림 전송

        logger.info("Monitoring cycle completed")
    except Exception as e:
        logger.error(f"Monitoring cycle failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 라이프사이클 관리"""
    global config

    # 시작 시
    logger.info("Monitor Agent starting...")
    config = load_config()

    # 스케줄러 시작
    interval = config.get("collection", {}).get("interval_seconds", 60)
    scheduler.add_job(monitoring_job, "interval", seconds=interval, id="monitoring")
    scheduler.start()
    logger.info(f"Scheduler started with {interval}s interval")

    yield

    # 종료 시
    logger.info("Monitor Agent shutting down...")
    scheduler.shutdown(wait=False)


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


@app.post("/webhook/alertmanager")
async def alertmanager_webhook(request: Request):
    """Alertmanager 알림 수신 엔드포인트"""
    try:
        payload = await request.json()
        logger.info(f"Received alertmanager webhook: {payload}")

        # TODO: Wave 7에서 구현
        # 1. 알림 파싱
        # 2. Claude 분석 트리거
        # 3. 알림 전송

        return {"status": "received", "alerts_count": len(payload.get("alerts", []))}
    except Exception as e:
        logger.error(f"Failed to process alertmanager webhook: {e}")
        return JSONResponse(
            status_code=500,
            content={"status": "error", "message": str(e)}
        )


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
