FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-cloud.txt ./
RUN pip install --no-cache-dir -r requirements-cloud.txt
COPY backend ./backend
COPY workers/fargate/package.json workers/fargate/package-lock.json ./backend/test_harness/runtime/
COPY frontend ./frontend
RUN useradd --uid 10001 --create-home xray && mkdir -p /tmp/xray && chown 10001:10001 /tmp/xray
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 XRAY_ANALYSIS_DIR=/tmp/xray/analyses
EXPOSE 8001
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
