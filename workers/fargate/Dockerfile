FROM node:24-bookworm-slim AS node_runtime
WORKDIR /opt/xray
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force
FROM python:3.12-slim
COPY --from=node_runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node_runtime /opt/xray/node_modules /opt/xray/node_modules
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 libatomic1 && rm -rf /var/lib/apt/lists/* && node --version
RUN python -m pip install --no-cache-dir pytest==8.4.2
COPY runner.py /opt/xray/runner.py
COPY pytest.ini /opt/xray/pytest.ini
COPY pytest_entry.py /opt/xray/pytest_entry.py
COPY node_reporter.cjs /opt/xray/node_reporter.cjs
RUN mkdir /work && chmod 755 /work
VOLUME ["/work"]
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# The trusted bootstrap drops UID/GID and all effective capabilities for pytest.
USER 0:0
ENTRYPOINT ["python", "-I", "/opt/xray/runner.py"]
