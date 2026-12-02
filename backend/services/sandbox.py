"""Restricted Docker test execution. No host test execution or runtime package installation."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid
import xml.etree.ElementTree as ET
import atexit

from ..github import RepositoryError

IMAGE = os.getenv('XRAY_TEST_IMAGE', 'xray-python-tests:0.1')
MAX_FILES = 2000
MAX_BYTES = 25_000_000
MAX_REPORT = 2_000_000
EXCLUDED = {'.git', '.venv', 'venv', 'env', 'node_modules', '__pycache__', '.pytest_cache', 'dist', 'build', '.aws', '.ssh', '.idea'}
_active_containers = set()


def remove_owned_container(name):
    if not re.fullmatch(r'xray-test-[0-9a-f]{32}', name):
        raise WorkerUnavailable('Invalid worker container identifier')
    command(['rm', '--force', name], timeout=15)


def _cleanup_at_exit():
    for name in list(_active_containers):
        try:
            remove_owned_container(name)
        except Exception:
            pass


atexit.register(_cleanup_at_exit)


class WorkerUnavailable(RepositoryError):
    pass


def docker_binary():
    for candidate in (shutil.which('docker'), '/usr/local/bin/docker', '/opt/homebrew/bin/docker', '/Applications/Docker.app/Contents/Resources/bin/docker'):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    raise WorkerUnavailable('Install and start Docker Desktop, then build the X-Ray worker image. No tests ran.')


def command(args, timeout=15, limit=100_000, check=True):
    # Spool CLI output to disk, then read only a bounded amount into the API process.
    with tempfile.TemporaryFile() as output:
        try:
            subprocess.run([docker_binary(), *args], stdin=subprocess.DEVNULL, stdout=output,
                           stderr=subprocess.STDOUT, timeout=timeout, check=check)
        except (subprocess.SubprocessError, OSError) as exc:
            output.seek(0)
            detail = output.read(2000).decode(errors='replace')
            raise WorkerUnavailable(f'Docker worker operation failed: {detail or type(exc).__name__}') from exc
        output.seek(0)
        data = output.read(limit + 1)
        if len(data) > limit:
            raise WorkerUnavailable('Worker output exceeded the permitted size.')
        return data


def worker_status():
    try:
        image = json.loads(command(['image', 'inspect', IMAGE]))[0]
        if image.get('Config', {}).get('Labels', {}).get('com.codebasexray.worker') != 'python-v1':
            raise WorkerUnavailable('Configured image is not an X-Ray Python worker.')
        identifier = image['Id']
        if not re.fullmatch(r'sha256:[0-9a-f]{64}', identifier):
            raise WorkerUnavailable('Worker image has no immutable image ID.')
        return {'available': True, 'image': IMAGE, 'image_id': identifier, 'message': 'Restricted Python worker ready'}
    except (RepositoryError, ValueError, KeyError, IndexError) as exc:
        return {'available': False, 'image': IMAGE, 'message': str(exc)}


def sanitized_copy(source: Path, destination: Path):
    count = total = 0
    warnings = []
    destination.mkdir(parents=True, exist_ok=True)
    for current, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = [d for d in dirs if d not in EXCLUDED and not (Path(current) / d).is_symlink()]
        for name in files:
            path = Path(current) / name
            relative = path.relative_to(source)
            mode = path.lstat().st_mode
            if not stat.S_ISREG(mode) or name.startswith('.env') or path.suffix.lower() in {'.pem', '.key', '.p12', '.pfx', '.pyc', '.so', '.dylib'} or name in {'.npmrc', '.pypirc', '.netrc', 'credentials'}:
                warnings.append(f'Excluded sensitive, binary, or nonregular file: {relative}')
                continue
            size = path.stat().st_size
            if size > 1_000_000:
                raise WorkerUnavailable(f'File exceeds the worker limit: {relative}')
            count += 1
            total += size
            if count > MAX_FILES or total > MAX_BYTES:
                raise WorkerUnavailable('Repository exceeds worker limits (2000 files / 25 MB).')
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            target.chmod(0o644)
    return warnings[:100]


def container_arguments(name: str, image_id: str):
    return ['create', '--interactive', '--name', name, '--label', 'com.codebasexray.job=true',
            '--network', 'none', '--read-only', '--user', '10001:10001',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges=true',
            '--pids-limit', '64', '--memory', '512m', '--memory-swap', '512m', '--cpus', '1',
            '--ulimit', 'nofile=256:256', '--ulimit', 'fsize=8388608:8388608',
            '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=134217728,mode=1777',
            '--log-driver', 'local', '--log-opt', 'max-size=1m', '--log-opt', 'max-file=1', '--log-opt', 'compress=false',
            '--workdir', '/tmp', '--env', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD=1',
            '--env', 'PYTHONDONTWRITEBYTECODE=1', '--entrypoint', 'python',
            image_id, '/opt/xray/runner.py']


def parse_junit(data: bytes):
    # Older Node reporters can include Testing Library's terminal colours in XML
    # failure messages. Remove formatting, never cases or failure/error elements.
    if len(data) > MAX_REPORT:
        raise WorkerUnavailable('Invalid or oversized test report.')
    data = re.sub(rb'\x1b\[[0-?]*[ -/]*[@-~]', b'', data)
    if len(data) > MAX_REPORT or b'<!DOCTYPE' in data or b'<!ENTITY' in data:
        raise WorkerUnavailable('Invalid or oversized test report.')
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise WorkerUnavailable('Worker returned an invalid test report.') from exc
    cases = []
    for element in root.iter('testcase'):
        path = element.attrib.get('file', '').removeprefix('/tmp/work/')
        if path and (path.startswith('/') or '..' in Path(path).parts):
            path = ''
        outcome = 'failed' if element.find('failure') is not None or element.find('error') is not None else 'skipped' if element.find('skipped') is not None else 'passed'
        cases.append({'file': path, 'name': element.attrib.get('name', '')[:300], 'outcome': outcome})
        if len(cases) > 2000:
            raise WorkerUnavailable('Test report exceeds the case limit.')
    return cases


def run_restricted(source: Path, cancel: threading.Event | None = None, timeout=120, run_id=None):
    status = worker_status()
    if not status['available']:
        raise WorkerUnavailable(status['message'])
    identifier = run_id or uuid.uuid4().hex
    if not re.fullmatch('[0-9a-f]{32}', identifier):
        raise WorkerUnavailable('Invalid worker run ID')
    name = f'xray-test-{identifier}'
    created = False
    attached = None
    archive_input = tempfile.TemporaryFile()
    try:
        with tempfile.TemporaryDirectory(prefix='xray-worker-input-') as staging:
            snapshot = Path(staging) / 'source'
            sanitized_copy(source, snapshot)
            with tarfile.open(fileobj=archive_input, mode='w') as archive:
                for file in snapshot.rglob('*'):
                    if file.is_file():
                        archive.add(file, arcname=file.relative_to(snapshot).as_posix(), recursive=False)
        archive_input.seek(0)
        # No bind mounts, inherited environment values, privileged flags, or Docker socket.
        command(container_arguments(name, status['image_id']))
        created = True
        _active_containers.add(name)
        attached = subprocess.Popen([docker_binary(), 'start', '--attach', '--interactive', name],
                                    stdin=archive_input, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + timeout
        test_exit_code = None
        while True:
            if cancel and cancel.is_set():
                return {'status': 'cancelled', 'cases': [], 'image_id': status['image_id']}
            state = json.loads(command(['inspect', '--format', '{{json .State}}', name]))
            if state['Status'] in {'exited', 'dead'}:
                break
            if attached.poll() is not None and state['Status'] == 'created':
                raise WorkerUnavailable('Could not start the restricted worker container.')
            if state['Running']:
                finished = command(['exec', name, 'python', '-I', '-c',
                    "from pathlib import Path; p=Path('/tmp/xray-finished.json'); print(p.read_text() if p.is_file() else '')"], limit=2000)
                if finished.strip():
                    test_exit_code = json.loads(finished)['exit_code']
                    if type(test_exit_code) is not int or not 0 <= test_exit_code <= 255:
                        raise WorkerUnavailable('Invalid worker exit status.')
                    break
            if time.monotonic() >= deadline:
                return {'status': 'timed_out', 'cases': [], 'image_id': status['image_id']}
            time.sleep(.25)
        logs = command(['logs', '--tail', '300', name], limit=1_100_000).decode(errors='replace')[-30000:]
        report_warning = None
        cases = []
        try:
            data = command(['exec', name, 'python', '-I', '-c',
                "import sys,stat; from pathlib import Path; p=Path('/tmp/xray-results.xml'); "
                "assert stat.S_ISREG(p.lstat().st_mode), 'Report must be a regular file'; "
                "sys.stdout.buffer.write(p.open('rb').read(2000001))"], limit=MAX_REPORT)
            cases = parse_junit(data)
        except RepositoryError as exc:
            report_warning = str(exc)
        exit_code = test_exit_code if test_exit_code is not None else state['ExitCode']
        outcome = 'completed' if exit_code == 0 and cases else 'no_tests' if exit_code == 5 else 'failed'
        return {'status': outcome, 'exit_code': exit_code, 'cases': cases, 'logs': logs,
                'image_id': status['image_id'], 'oom_killed': state.get('OOMKilled', False), 'report_warning': report_warning}
    finally:
        try:
            if created:
                remove_owned_container(name)
                _active_containers.discard(name)
        finally:
            if attached:
                try:
                    attached.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    attached.kill()
                    attached.wait()
            archive_input.close()


def attach_feature_outcomes(features: list[dict], execution: dict):
    for feature in features:
        matching = [case for case in execution.get('cases', []) if case['file'] in {test['path'] for test in feature['tests']}]
        if not feature['supported']:
            feature['status'] = 'unsupported'
        elif not feature['tests']:
            feature['status'] = 'no_matching_tests'
        elif not matching:
            feature['status'] = 'not_run'
        elif any(case['outcome'] == 'failed' for case in matching):
            feature['status'] = 'failed'
        elif all(case['outcome'] == 'skipped' for case in matching):
            feature['status'] = 'skipped'
        elif execution.get('status') in {'cancelled', 'timed_out'}:
            feature['status'] = 'not_run'
        elif any(case['outcome'] == 'skipped' for case in matching):
            feature['status'] = 'partial'
        else:
            feature['status'] = 'passed'
        feature['matched_cases'] = matching
    return features
