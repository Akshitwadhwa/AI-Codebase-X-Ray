"""Trusted bootstrap. Only the UID 10001 subprocess imports repository code."""
import ctypes
import json
import os
from pathlib import Path
import resource
import selectors
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request

WORK = Path('/work')
child = None
cancelled = False


def cancel(*_):
    global cancelled
    cancelled = True
    if child and child.poll() is None:
        os.killpg(child.pid, signal.SIGKILL)


def drop_privileges():
    os.setgroups([])
    os.setgid(10001)
    os.setuid(10001)
    # Blocks elevation through setuid binaries or file capabilities after exec.
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0) != 0:
        raise RuntimeError('Cannot set no_new_privs')
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8_388_608, 8_388_608))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def extract(stream, source):
    count = total = 0
    with tarfile.open(fileobj=stream, mode='r|') as archive:
        for member in archive:
            parts = Path(member.name).parts
            if not member.isfile() or not parts or member.name.startswith('/') or '..' in parts or member.size > 1_000_000:
                raise ValueError('Invalid input archive')
            count += 1
            total += member.size
            if count > 2000 or total > 25_000_000:
                raise ValueError('Input exceeds worker limits')
            target = source / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('wb') as output:
                shutil.copyfileobj(archive.extractfile(member), output)
            target.chmod(0o444)
    for path in sorted(source.rglob('*'), reverse=True):
        if path.is_dir():
            path.chmod(0o555)
    source.chmod(0o555)


def run_tests():
    global child
    source, temporary = WORK / 'source', WORK / 'tmp'
    source.mkdir()
    temporary.mkdir()
    os.chown(temporary, 10001, 10001)
    with urllib.request.urlopen(os.environ['XRAY_INPUT_URL'], timeout=30) as response:
        extract(response, source)
    # Fail closed if the task unexpectedly has credentials or general egress.
    if os.getenv('AWS_CONTAINER_CREDENTIALS_RELATIVE_URI') or os.getenv('AWS_CONTAINER_CREDENTIALS_FULL_URI'):
        raise RuntimeError('A test task must not have an IAM task role')
    try:
        connection = socket.create_connection(('1.1.1.1', 443), timeout=2)
    except OSError:
        pass
    else:
        connection.close()
        raise RuntimeError('General network egress is unexpectedly available')
    environment = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': str(temporary), 'TMPDIR': str(temporary),
        'XRAY_RUNTIME_MODULES': '/opt/xray/node_modules',
        'PYTHONDONTWRITEBYTECODE': '1',
        'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1', 'PYTHONUNBUFFERED': '1'}
    plan_file = source / '__xray_run_plan.json'
    plan = json.loads(plan_file.read_text()) if plan_file.exists() else {'python': ['.']}
    commands = []
    for runtime in ['python', 'javascript']:
        paths = plan.get(runtime, [])
        if not isinstance(paths, list) or len(paths) > 2000:
            raise ValueError('Invalid test selection')
        resolved = []
        for value in paths:
            if not isinstance(value, str) or value.startswith('/') or '..' in Path(value).parts:
                raise ValueError('Invalid test path')
            resolved.append(str(source / value))
        if not resolved:
            continue
        report = temporary / f'{runtime}-results.xml'
        if runtime == 'python':
            command = [sys.executable, '-I', '/opt/xray/pytest_entry.py', '-c', '/opt/xray/pytest.ini', f'--rootdir={source}',
                '-p', 'no:cacheprovider', f'--basetemp={temporary / "pytest"}', f'--junitxml={report}', '-q', *resolved]
        else:
            command = ['node', '--experimental-vm-modules', '--test', '--test-concurrency=1',
                '--test-reporter=spec', '--test-reporter-destination=stdout',
                '--test-reporter=/opt/xray/node_reporter.cjs', f'--test-reporter-destination={report}', *resolved]
        commands.append((runtime, command, report))
    if not commands:
        return {'status': 'no_tests', 'exit_code': 5, 'logs': 'No executable tests selected.', 'junit_xml': ''}
    deadline = time.monotonic() + max(1, min(int(os.getenv('XRAY_TEST_TIMEOUT', '120')), 120))
    logs = b''
    timed_out = False
    outcomes, reports = [], []
    for runtime, command, report in commands:
        logs = (logs + f'\n=== {runtime} ===\n'.encode())[-30000:]
        child = subprocess.Popen(command, cwd=source, env=environment, preexec_fn=drop_privileges,
            start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        os.set_blocking(child.stdout.fileno(), False)
        selector = selectors.DefaultSelector()
        selector.register(child.stdout, selectors.EVENT_READ)
        while child.poll() is None:
            if cancelled or time.monotonic() > deadline:
                timed_out = not cancelled
                os.killpg(child.pid, signal.SIGKILL)
                break
            for key, _ in selector.select(timeout=.2):
                chunk = os.read(key.fd, 65536)
                if chunk:
                    logs = (logs + chunk)[-30000:]
                else:
                    selector.unregister(key.fileobj)
        child.wait()
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        for key in list(selector.get_map().values()):
            while True:
                try:
                    chunk = os.read(key.fd, 65536)
                except BlockingIOError:
                    break
                if not chunk:
                    break
                logs = (logs + chunk)[-30000:]
        selector.close()
        outcomes.append({'runtime': runtime, 'exit_code': child.returncode})
        try:
            descriptor = os.open(report, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if stat.S_ISREG(info.st_mode) and info.st_size <= 900000:
                    reports.append({'runtime': runtime, 'xml': stream.read(900001).decode(errors='replace')})
        except OSError:
            pass
        if timed_out or cancelled:
            break
    exit_code = next((r['exit_code'] for r in outcomes if r['exit_code'] != 0), 0)
    result = {'status': 'cancelled' if cancelled else 'timed_out' if timed_out else
              'completed' if exit_code == 0 else 'no_tests' if exit_code == 5 else 'failed',
              'exit_code': exit_code, 'logs': logs.decode(errors='replace'),
              'junit_reports': reports, 'runtimes': outcomes, 'junit_xml': '', 'isolation': {'pytest_uid': 10001, 'test_uid': 10001, 'no_new_privs': True,
              'task_role': False, 'general_egress': False, 'timeout_seconds': int(os.getenv('XRAY_TEST_TIMEOUT', '120'))}}
    if not reports:
        result['report_warning'] = 'No readable regular JUnit report was produced'
    return result


def main():
    signal.signal(signal.SIGTERM, cancel)
    signal.signal(signal.SIGINT, cancel)
    # A final bound also covers downloads, extraction and startup failures.
    def expired(*_):
        cancel()
        raise TimeoutError('Worker bootstrap deadline exceeded')
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(360)
    try:
        result = run_tests()
    except Exception as exc:
        cancel()
        result = {'status': 'failed', 'cases': [], 'junit_xml': '', 'logs': '',
                  'error': f'Worker bootstrap failed ({type(exc).__name__}): {str(exc)[:200]}'}
    finally:
        signal.alarm(0)
    payload = json.dumps(result, ensure_ascii=False).encode()
    if len(payload) > 2_100_000:
        result.update(status='failed', junit_xml='', junit_reports=[], report_warning='JUnit output exceeds the report size limit')
        payload = json.dumps(result, ensure_ascii=False).encode()
    request = urllib.request.Request(os.environ['XRAY_RESULT_URL'], data=payload,
        method='PUT', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError('Could not save worker report')
    print(json.dumps({'event': 'tests_finished', 'status': result['status'], 'exit_code': result.get('exit_code')}), flush=True)


if __name__ == '__main__':
    main()
