FROM python:3.12-slim
RUN python -m pip install --no-cache-dir pytest==8.4.2
COPY runner.py /opt/xray/runner.py
COPY pytest.ini /opt/xray/pytest.ini
RUN mkdir /input && chmod 755 /input
USER 10001:10001
ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
LABEL com.codebasexray.worker="python-v1"
ENTRYPOINT ["python", "/opt/xray/runner.py"]
