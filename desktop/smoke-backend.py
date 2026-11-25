"""Explicit integration check of the frozen backend against a public repository."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import urllib.request

root = Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory(prefix="xray-bundled-smoke-") as temporary:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    env = {k: v for k, v in os.environ.items() if not k.endswith("API_KEY") and k != "GITHUB_TOKEN"}
    env.update(XRAY_ENV_FILE=str(Path(temporary) / "empty.env"), XRAY_ANALYSIS_DIR=str(Path(temporary) / "analyses"), XRAY_DESKTOP="1")
    log = open(Path(temporary) / "backend.log", "w+")
    process = subprocess.Popen([str(root / "desktop/backend-dist/xray-backend/xray-backend"), "--port", str(port)], cwd=temporary, env=env, stdout=log, stderr=log)

    def request(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(origin + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.load(response)

    try:
        for attempt in range(100):
            if process.poll() is not None:
                log.seek(0)
                raise RuntimeError(log.read())
            try:
                assert request('/api/health')['desktop'] is True
                break
            except OSError:
                time.sleep(.3)
        else:
            raise RuntimeError('Bundled backend did not start')
        analysis = request('/api/analyze', {"repository_url": "https://github.com/psf/requests"})
        identifier = analysis['analysis_id']
        assert analysis['summary']['functions'] > 0
        assert request('/api/analyses')[0]['analysis_id'] == identifier
        graph = request(f'/api/analyses/{identifier}/graph')
        assert graph['nodes']
        answer = request(f'/api/analyses/{identifier}/ask', {"question": "What language is this repository written in?", "provider": "offline"})
        assert answer['answers'][0]['answer']
        report = {"backend": "bundled executable", "repository": analysis['repository'], "summary": analysis['summary'], "graph_nodes": len(graph['nodes']), "history": "passed", "offline_answer": "passed"}
        print(json.dumps(report, indent=2))
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        log.close()
