from __future__ import annotations

import logging
import os
import json
import secrets
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from .gateway import router
from .store import NetworkXGraphStore

load_dotenv(os.environ.get("XRAY_ENV_FILE") or None)
CLOUD = os.getenv('XRAY_CLOUD') == '1'
if CLOUD:
    from .cloud import CloudStore, load_cloud_secrets
    load_cloud_secrets()
    if not os.getenv('XRAY_TEAM_KEY'):
        raise RuntimeError('Cloud mode requires a team access key in Secrets Manager')
logging.basicConfig(level=logging.INFO, format="%(message)s" if CLOUD else "%(levelname)s %(name)s: %(message)s")
app = FastAPI(title="AI Codebase X-Ray", version="0.8.0", description="Gateway in front of knowledge, embedding, retrieval, graph, and git services")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
ANALYSIS_DIR = Path(os.environ["XRAY_ANALYSIS_DIR"]) if os.environ.get("XRAY_ANALYSIS_DIR") else Path(__file__).resolve().parent.parent / "data" / "analyses"
store = CloudStore(ANALYSIS_DIR) if CLOUD else NetworkXGraphStore(ANALYSIS_DIR)


@app.middleware('http')
async def request_monitoring(request, call_next):
    started = time.monotonic()
    request_id = uuid.uuid4().hex
    if CLOUD and request.url.path.startswith('/api/') and request.url.path != '/api/health':
        if not secrets.compare_digest(request.headers.get('x-xray-access-key', '').encode(), os.environ['XRAY_TEAM_KEY'].encode()):
            return JSONResponse({'detail': 'A valid team access key is required. Configure it in the desktop Backend Settings.'}, status_code=401)
    response = await call_next(request)
    response.headers['X-Request-ID'] = request_id
    # Hosted UI updates must not leave the desktop client on an obsolete script.
    response.headers['Cache-Control'] = 'no-store'
    logging.getLogger('xray.requests').info(json.dumps({'event': 'http_request', 'request_id': request_id,
        'method': request.method, 'path': request.url.path, 'status': response.status_code,
        'duration_ms': round((time.monotonic() - started) * 1000)}))
    return response

app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    return {"status": "ok", "service": "AI Codebase X-Ray", "desktop": os.getenv("XRAY_DESKTOP") == "1", "cloud": CLOUD}


# Keep the catch-all static route after API routes so `/api/*` remains reachable.
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
