FROM python:3.12-slim

WORKDIR /app

# 시스템 의존성 설치
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 설치
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 소스 코드 복사
COPY config/ ./config/
COPY prompts/ ./prompts/
COPY src/ ./src/

# 데이터 디렉토리 생성
RUN mkdir -p /app/data

# 환경 변수 기본값
ENV PROMETHEUS_URL=http://prometheus:9090
ENV LOKI_URL=http://loki:3100
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

# 헬스체크
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# 포트 노출
EXPOSE 8000

# 실행
CMD ["python", "-m", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
