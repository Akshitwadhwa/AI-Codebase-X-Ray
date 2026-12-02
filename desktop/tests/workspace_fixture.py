"""Isolated API fixture for workspace.smoke.cjs; no repository code executes."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

import uvicorn
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18761)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='xray-workspace-fixture-') as temporary:
        directory = Path(temporary)
        os.environ.update(XRAY_DESKTOP='1', XRAY_CLOUD='0',
            XRAY_ANALYSIS_DIR=str(directory / 'analyses'),
            XRAY_ENV_FILE=str(directory / 'empty.env'))
        from backend.main import app, store
        from backend.analyzer import analyze_source
        from backend.graph import build_graph

        def save(result):
            store.save_analysis(result)
            graph = build_graph(result)
            graph.analysis_id = result.analysis_id
            store.save_graph(graph)

        items = {}
        for name, identifier in [('billing-api', 'aaaaaaaaaaaa'), ('node-store', 'bbbbbbbbbbbb')]:
            result = analyze_source(ROOT / 'eval/repos' / name, 'demo/' + name, 'main')
            result.analysis_id = identifier
            save(result)
            items[name] = result

        @app.middleware('http')
        async def fixture_ingestion(request, call_next):
            if request.method == 'POST' and request.url.path == '/api/analyze':
                body = await request.json()
                if body.get('repository_url') != 'https://github.com/demo/fresh-scan':
                    return JSONResponse({'detail': 'Only the fresh-scan fixture URL is accepted here'}, status_code=422)
                result = items['billing-api'].model_copy(deep=True)
                result.analysis_id, result.repository = 'cccccccccccc', 'demo/fresh-scan'
                save(result)
                return JSONResponse(result.model_dump(mode='json'))
            return await call_next(request)

        uvicorn.run(app, host='127.0.0.1', port=args.port, log_level='warning')


if __name__ == '__main__':
    main()
