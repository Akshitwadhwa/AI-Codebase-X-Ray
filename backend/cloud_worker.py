"""Trusted scan worker. Repository tests are never executed by this service."""
import json
import logging
import os
from pathlib import Path
import tempfile
import time

from .analyzer import analyze_source
from .cloud import CloudStore, load_cloud_secrets, timestamp
from .github import parse_repository_url
from .graph import build_graph
from .services.git import GitService
from .services.orchestrator import Orchestrator


def process_job(store, identifier):
    job = store.get_job(identifier)
    if not job or job['status'] == 'completed':
        return
    try:
        job.update(status='running', started_at=timestamp())
        store.save_job(job)
        owner, repo = parse_repository_url(job['repository_url'])
        with tempfile.TemporaryDirectory(prefix='xray-cloud-scan-') as temporary:
            root = Path(temporary)
            branch = GitService().download(owner, repo, root)
            roots = [p for p in (root / 'source').iterdir() if p.is_dir()]
            source = roots[0] if roots else root / 'source'
            result = analyze_source(source, f'{owner}/{repo}', branch)
            result.analysis_id = identifier[:12]
            store.save_analysis(result)
            graph = build_graph(result)
            graph.analysis_id = result.analysis_id
            store.save_graph(graph)
            Orchestrator(artifacts=store).index(result)
            store.record(result.repository, job['client'], 'analysis', {'summary': result.summary.model_dump()}, result.analysis_id)
        job.update(status='completed', analysis_id=result.analysis_id, finished_at=timestamp())
    except Exception:
        logging.exception('Cloud scan failed: %s', identifier)
        job.update(status='failed', error='Repository scan failed. Inspect the CloudWatch worker logs using this job ID.', finished_at=timestamp())
    store.save_job(job)


def main():
    logging.basicConfig(level=logging.INFO)
    load_cloud_secrets()
    store = CloudStore(Path('/tmp/xray/analyses'))
    while True:
        try:
            response = store.sqs.receive_message(QueueUrl=store.queue_url, MaxNumberOfMessages=1,
                WaitTimeSeconds=20, VisibilityTimeout=900)
            for message in response.get('Messages', []):
                body = json.loads(message['Body'])
                scoped = store.for_workspace(body['workspace_id']) if body.get('workspace_id') else store
                process_job(scoped, body['id'])
                store.sqs.delete_message(QueueUrl=store.queue_url, ReceiptHandle=message['ReceiptHandle'])
        except Exception:
            logging.exception('Scan queue processing failed')
            time.sleep(5)


if __name__ == '__main__':
    main()
