"""Only runs inside the restricted worker. Never import repository code on the host."""
import os
import shutil
import sys
import tarfile
import json
import time
from pathlib import Path

Path('/tmp/work').mkdir()
total = count = 0
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|') as archive:
    for member in archive:
        parts = Path(member.name).parts
        if not member.isfile() or member.name.startswith('/') or '..' in parts or member.size > 1_000_000:
            raise RuntimeError('Invalid worker input archive')
        total += member.size
        count += 1
        if total > 25_000_000 or count > 2000:
            raise RuntimeError('Worker input limit exceeded')
        target = Path('/tmp/work') / member.name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('wb') as output:
            shutil.copyfileobj(archive.extractfile(member), output)
os.chdir('/tmp/work')
sys.path.insert(0, '/tmp/work')
if os.path.isdir('/tmp/work/src'):
    sys.path.insert(0, '/tmp/work/src')
import pytest
exit_code = int(pytest.main(['-c', '/opt/xray/pytest.ini', '--rootdir=/tmp/work',
    '-p', 'no:cacheprovider', '--junitxml=/tmp/xray-results.xml', '-q', '/tmp/work']))
Path('/tmp/xray-finished.json').write_text(json.dumps({'exit_code': exit_code}))
# Keep tmpfs available only while the host collects the report, then it removes the container.
time.sleep(3600)
