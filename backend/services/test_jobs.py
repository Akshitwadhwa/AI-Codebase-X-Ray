"""One bounded background worker with durable reports and explicit cancellation."""
from __future__ import annotations
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import threading
import uuid

from ..analyzer import analyze_source
from ..github import RepositoryError
from .features import discover_features
from .git import GitService, _redact
from .sandbox import attach_feature_outcomes, run_restricted, sanitized_copy, worker_status, remove_owned_container


class JobBusy(RepositoryError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


class TestJobs:
    __test__ = False
    def __init__(self, directory: Path):
        self.directory = directory
        self._slot = threading.Lock()
        self._events = {}
        self._io = threading.RLock()
        # A previous process may have stopped during a run. Preserve that evidence,
        # and clean up only the deterministic container belonging to its saved job.
        if self.directory.exists():
            for path in self.directory.glob('*.json'):
                try:
                    job = json.loads(path.read_text())
                    if job.get('status') not in {'queued', 'cloning', 'discovering', 'testing'}:
                        continue
                    if job.get('container_name'):
                        try:
                            remove_owned_container(job['container_name'])
                        except RepositoryError:
                            pass
                    job['status'] = 'interrupted'
                    job['error'] = 'The backend stopped before this run completed.'
                    job['finished_at'] = now()
                    self.save(job)
                except (ValueError, OSError):
                    continue

    def _path(self, identifier):
        if not re.fullmatch('[0-9a-f]{32}', identifier):
            raise RepositoryError('Invalid test-run ID')
        return self.directory / f'{identifier}.json'

    def save(self, job):
        with self._io:
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self._path(job['id'])
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(job, indent=2), encoding='utf-8')
            temporary.replace(path)

    def get(self, identifier):
        with self._io:
            path = self._path(identifier)
            return json.loads(path.read_text()) if path.exists() else None

    def list(self, analysis_id):
        if not self.directory.exists():
            return []
        jobs = []
        for path in sorted(self.directory.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                job = self.get(path.stem)
            except (ValueError, RepositoryError):
                continue
            if job and job['analysis_id'] == analysis_id:
                jobs.append({key: job.get(key) for key in ('id', 'analysis_id', 'repository', 'status', 'created_at', 'commit_sha')})
            if len(jobs) == 20:
                break
        return jobs

    def start(self, analysis):
        availability = worker_status()
        if not availability['available']:
            raise RepositoryError(availability['message'])
        if not self._slot.acquire(blocking=False):
            raise JobBusy('A test run is already active. Wait or cancel it before starting another.')
        job = {'id': uuid.uuid4().hex, 'analysis_id': analysis.analysis_id, 'repository': analysis.repository,
               'branch': analysis.default_branch, 'created_at': now(), 'status': 'queued', 'events': [],
               'features': [], 'warnings': [], 'commit_sha': None}
        cancel = threading.Event()
        self._events[job['id']] = cancel
        try:
            self.save(job)
            threading.Thread(target=self._run, args=(job, cancel), daemon=True).start()
        except Exception:
            self._events.pop(job['id'], None)
            self._slot.release()
            raise
        return job

    def cancel(self, identifier):
        job = self.get(identifier)
        if not job:
            return None
        event = self._events.get(identifier)
        if event:
            event.set()
        return {'id': identifier, 'status': 'cancellation_requested' if event else job['status']}

    def _step(self, job, status):
        job['status'] = status
        job['events'].append({'status': status, 'at': now()})
        self.save(job)

    def _run(self, job, cancel):
        try:
            service = GitService()
            owner, repo = service._identity(*job['repository'].split('/', 1))
            ref = service._validate_ref(job['branch'])
            self._step(job, 'cloning')
            with tempfile.TemporaryDirectory(prefix='xray-feature-tests-') as temporary:
                checkout = Path(temporary) / 'checkout'
                service._clone_ref(owner, repo, ref, checkout)
                sha = service._run_git(['git', '-C', str(checkout), 'rev-parse', 'HEAD']).stdout.strip()
                if not re.fullmatch('[0-9a-f]{40}', sha):
                    raise RepositoryError('Checkout did not resolve to a valid commit SHA')
                job['commit_sha'] = sha
                if cancel.is_set():
                    self._step(job, 'cancelled')
                    return
                self._step(job, 'discovering')
                source = Path(temporary) / 'input'
                job['warnings'] = sanitized_copy(checkout, source)
                fresh = analyze_source(source, job['repository'], sha)
                plan = discover_features(fresh, source)
                job['features'] = plan['features']
                job['warnings'].extend(plan['warnings'] + fresh.warnings + [
                    'This run tests a fresh checkout at the recorded SHA; the earlier saved scan may represent a different revision.',
                    'No repository dependencies are installed during execution. Missing dependencies appear as collection errors.'])
                if not plan['test_files']:
                    self._step(job, 'no_tests')
                    return
                if cancel.is_set():
                    self._step(job, 'cancelled')
                    return
                self._step(job, 'testing')
                job['container_name'] = f'xray-test-{job["id"]}'
                self.save(job)
                execution = run_restricted(source, cancel, run_id=job['id'])
                if execution.get('logs'):
                    execution['logs'] = _redact(execution['logs'])
                job['execution'] = execution
                job['features'] = attach_feature_outcomes(job['features'], execution)
                self._step(job, execution['status'])
        except Exception as exc:
            job['error'] = _redact(str(exc))[:2000]
            self._step(job, 'failed')
        finally:
            job['finished_at'] = now()
            try:
                self.save(job)
            finally:
                self._events.pop(job['id'], None)
                self._slot.release()


_managers = {}
_manager_lock = threading.Lock()


def jobs_for(directory):
    path = Path(directory).resolve()
    with _manager_lock:
        if path not in _managers:
            _managers[path] = TestJobs(path)
        return _managers[path]
