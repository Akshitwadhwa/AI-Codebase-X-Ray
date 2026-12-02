"""Trusted test coordinator: prepares snapshots; never imports repository code."""
import ast
import json
import logging
import os
from pathlib import Path
import re
import signal
import tempfile
import threading

from .analyzer import analyze_source
from .cloud import CloudStore, timestamp
from .cloud_tests import ACTIVE, CloudTestJobs
from .github import RepositoryError
from .services.features import discover_features, is_test
from .services.fargate import FargateExecutor
from .services.git import GitService
from .services.sandbox import EXCLUDED, attach_feature_outcomes, sanitized_copy
from .services.test_generation import CODE_SUFFIXES, NoTestTargets, generate_suite, is_js_test, source_snapshot
from .services.test_support import inspect_support, unsupported_message


def has_python_tests(root):
    # Inspect names only: datasets need not be copied or read to establish this.
    for directory, folders, files in os.walk(root):
        folders[:] = [name for name in folders if name not in EXCLUDED and not (Path(directory) / name).is_symlink()]
        if any(is_test(name) and not (Path(directory) / name).is_symlink()
               and (Path(directory) / name).is_file() for name in files):
            return True
    return False


def existing_suites(root):
    suites = {'python': [], 'javascript': []}
    sources, unsupported = set(), []
    for directory, folders, files in os.walk(root):
        folders[:] = [n for n in folders if n not in EXCLUDED and n != '__xray_generated__' and not (Path(directory) / n).is_symlink()]
        for name in files:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if is_test(name):
                try:
                    tree = ast.parse(path.read_text()) if path.stat().st_size <= 1_000_000 else None
                    executable = tree and any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith('test') for n in ast.walk(tree))
                except (SyntaxError, UnicodeError):
                    executable = True  # Let pytest report an existing suite's syntax failure.
                if executable:
                    suites['python'].append(relative)
            elif is_js_test(name):
                if path.suffix in {'.js', '.mjs', '.cjs'} and path.stat().st_size <= 1_000_000 and re.search(r'''(?:node:test|node:assert)''', path.read_text(errors='replace')):
                    suites['javascript'].append(relative)
                else:
                    unsupported.append(relative)
            elif path.suffix in CODE_SUFFIXES and name not in {'setup.py', '__init__.py', 'conftest.py'}:
                sources.add('python' if path.suffix == '.py' else 'javascript')
    return suites, sources, unsupported


def process_job(jobs, identifier, executor=None, shutdown=None):
    job = jobs.get(identifier)
    if not job or job['status'] not in ACTIVE:
        if job:
            jobs.release(identifier)
        return
    def step(status):
        job['status'] = status
        job['events'].append({'status': status, 'at': timestamp()})
        jobs.save(job)
        logging.info('Test run %s: %s', identifier, status)
    def cancelled():
        return jobs.cancelled(identifier) or bool(shutdown and shutdown.is_set())
    try:
        if cancelled():
            step('cancelled')
            return
        executor = executor or FargateExecutor(jobs.store)
        if not job.get('task_arn'):
            service = GitService()
            owner, repo = service._identity(*job['repository'].split('/', 1))
            step('cloning')
            with tempfile.TemporaryDirectory(prefix='xray-cloud-tests-') as temporary:
                checkout, source = Path(temporary) / 'checkout', Path(temporary) / 'input'
                service._clone_ref(owner, repo, service._validate_ref(job['branch']), checkout)
                sha = service._run_git(['git', '-C', str(checkout), 'rev-parse', 'HEAD']).stdout.strip()
                if not re.fullmatch('[a-f0-9]{40}', sha):
                    raise ValueError('Invalid checkout SHA')
                job['commit_sha'] = sha
                step('discovering')
                job['support'] = inspect_support(checkout)
                suites, languages, unsupported = existing_suites(checkout)
                if not languages and not any(suites.values()):
                    supported_source = set(job['support']['languages']) & {'Python', 'JavaScript', 'JavaScript / JSX', 'TypeScript', 'TypeScript / TSX'}
                    if unsupported:
                        job['support']['unsupported'].append('existing test framework (' + ', '.join(unsupported[:5]) + ')')
                    if not supported_source or job['support']['unsupported']:
                        job['message'] = unsupported_message(job['support'])
                        step('unsupported')
                    else:
                        job['message'] = 'No executable source unit or supported test suite was selected. No tests were submitted or executed; setup files and empty modules are not behavioral tests.'
                        step('no_tests')
                    return
                has_existing = any(suites.values())
                job['warnings'] = sanitized_copy(checkout, source) if has_existing else source_snapshot(checkout, source)
                fresh = analyze_source(source, job['repository'], sha)
                plan = discover_features(fresh, source, javascript=True)
                job['features'] = plan['features']
                job['warnings'].extend(plan['warnings'] + fresh.warnings + [
                    'Tests use a fresh checkout at the recorded SHA; the saved scan may be older.',
                    'The prepared image contains Python/pytest, Node.js/node:test, esbuild, React 19, jsdom and DOM Testing Library. Repository dependencies are not installed automatically.',
                    'Network-dependent tests cannot reach the public internet. Feature mapping is static evidence, not complete business-feature coverage.'])
                if unsupported:
                    job['warnings'].append('Existing Jest/Vitest or typed test suites are not executed by this node:test runner; isolated source-grounded checks will be generated instead: ' + ', '.join(unsupported[:10]))
                if job['support']['unsupported']:
                    job['warnings'].append('Not tested by this worker: ' + ', '.join(job['support']['unsupported']))
                needed = {runtime for runtime in languages if not suites[runtime]}
                if needed:
                    step('generating')
                    job['generation'] = generate_suite(fresh, source, needed, cancelled)
                    for file in job['generation']['files']:
                        suites[file['runtime']].append(file['path'])
                        for feature in job['features']:
                            if feature['path'] == file['target']:
                                feature['tests'].append({'path': file['path'], 'reasons': ['AI-generated from this source module; expectations are inferred'], 'confidence': 'generated'})
                                feature.update(status='not_run', test_origin='generated', test_scope=file['scope'], tested_functions=file['functions'])
                    job['warnings'].append(job['generation']['notice'])
                if not any(suites.values()):
                    job['message'] = unsupported_message(job['support'])
                    step('unsupported')
                    return
                job['runtimes'] = [runtime for runtime, files in suites.items() if files]
                (source / '__xray_run_plan.json').write_text(json.dumps(suites))
                if cancelled():
                    step('cancelled')
                    return
                executor.stage(source, identifier)
                jobs.save(job)
        execution = executor.run(job, step, cancelled, deadline_seconds=420)
        if shutdown and shutdown.is_set() and not jobs.cancelled(identifier):
            execution['status'] = 'interrupted'
        job['execution'] = execution
        job['features'] = attach_feature_outcomes(job['features'], execution)
        if execution.get('error'):
            job['error'] = execution['error']
        failures = [case for case in execution.get('cases', []) if case['outcome'] == 'failed']
        generated_only = job.get('generation') and failures and all(case['file'].startswith('__xray_generated__/') for case in failures)
        if execution['status'] == 'failed' and generated_only:
            job['message'] = 'Some AI-inferred checks failed. Review the saved assumptions and source before treating them as defects; test assertions were not rewritten.'
            step('review_required')
        else:
            step(execution['status'])
    except NoTestTargets as exc:
        unsupported = bool(job.get('support', {}).get('unsupported'))
        job['message'] = unsupported_message(job['support']) if unsupported else str(exc)
        step('cancelled' if cancelled() else 'unsupported' if unsupported else 'no_tests')
    except Exception as exc:
        logging.exception('AWS test run failed: %s', identifier)
        if cancelled():
            step('cancelled')
        else:
            job['error'] = str(exc)[:1000] if isinstance(exc, RepositoryError) else f'AWS test coordination failed ({type(exc).__name__}); inspect coordinator logs with this run ID.'
            step('generation_failed' if job['status'] == 'generating' else 'failed')
    finally:
        job['finished_at'] = timestamp()
        jobs.save(job)
        jobs.release(identifier)


def main():
    logging.basicConfig(level=logging.INFO)
    shutdown = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: shutdown.set())
    store = CloudStore(Path('/tmp/xray/analyses'))
    jobs = CloudTestJobs(store)
    while not shutdown.is_set():
        try:
            response = store.sqs.receive_message(QueueUrl=jobs.queue_url, MaxNumberOfMessages=1,
                WaitTimeSeconds=20, VisibilityTimeout=900)
            for message in response.get('Messages', []):
                body = json.loads(message['Body'])
                scoped = store.for_workspace(body['workspace_id']) if body.get('workspace_id') else store
                process_job(CloudTestJobs(scoped), body['id'], shutdown=shutdown)
                store.sqs.delete_message(QueueUrl=jobs.queue_url, ReceiptHandle=message['ReceiptHandle'])
        except Exception:
            logging.exception('AWS test queue processing failed')
            shutdown.wait(5)


if __name__ == '__main__':
    main()
