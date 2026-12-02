"""Repository activity history. Identifiers are device pseudonyms, not authenticated users."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import uuid


def client_identifier(value):
    return value if value and re.fullmatch('[a-f0-9]{32}', value) else 'team'


class LocalActivity:
    def __init__(self, directory):
        self.directory = Path(directory)

    def record(self, repository, client, kind, payload, analysis_id=None):
        event = {'id': uuid.uuid4().hex, 'at': datetime.now(timezone.utc).isoformat(),
                 'repository': repository, 'client': client_identifier(client), 'kind': kind,
                 'analysis_id': analysis_id, 'payload': payload}
        folder = self._folder(repository, client)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'{event["at"].replace(":", "-")}-{event["id"]}.json'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(event), encoding='utf-8')
        temporary.replace(path)
        return event

    def _folder(self, repository, client):
        key = hashlib.sha256(f'{repository.lower()}:{client_identifier(client)}'.encode()).hexdigest()
        return self.directory / key

    def history(self, repository, client, limit=30):
        folder = self._folder(repository, client)
        if not folder.exists():
            return []
        return [json.loads(path.read_text()) for path in sorted(folder.glob('*.json'), reverse=True)[:limit]]
