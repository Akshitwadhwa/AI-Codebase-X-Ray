"""Bounded, read-only runtime inventory; never imports repository packages/config."""
import json
import os
from pathlib import Path

from .sandbox import EXCLUDED

LANGUAGES = {'.py': 'Python', '.js': 'JavaScript', '.mjs': 'JavaScript', '.cjs': 'JavaScript',
             '.jsx': 'JavaScript / JSX', '.ts': 'TypeScript', '.tsx': 'TypeScript / TSX',
             '.go': 'Go', '.rs': 'Rust', '.java': 'Java', '.kt': 'Kotlin', '.cs': 'C#',
             '.cpp': 'C++', '.cc': 'C++', '.c': 'C', '.rb': 'Ruby', '.php': 'PHP',
             '.swift': 'Swift', '.dart': 'Dart', '.vue': 'Vue', '.svelte': 'Svelte'}
SUPPORTED = {'.py', '.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx'}


def inspect_support(root):
    languages, unsupported, frameworks = set(), set(), set()
    count = 0
    for directory, folders, files in os.walk(root):
        folders[:] = [name for name in folders if name not in EXCLUDED and name != '__xray_generated__'
                      and not (Path(directory) / name).is_symlink()]
        for name in files:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            count += 1
            if count > 10000:
                return {'languages': sorted(languages), 'unsupported': sorted(unsupported),
                        'frameworks': sorted(frameworks), 'truncated': True}
            suffix = path.suffix.lower()
            if suffix in LANGUAGES and not name.endswith('.d.ts'):
                languages.add(LANGUAGES[suffix])
                if suffix not in SUPPORTED:
                    unsupported.add(LANGUAGES[suffix])
            if name == 'package.json' and path.stat().st_size < 65536:
                try:
                    package = json.loads(path.read_text())
                    dependencies = set(package.get('dependencies', {})) | set(package.get('devDependencies', {}))
                    for dependency, label in [('react', 'React'), ('vue', 'Vue'), ('svelte', 'Svelte'),
                                              ('@angular/core', 'Angular'), ('preact', 'Preact'), ('solid-js', 'Solid')]:
                        if dependency in dependencies:
                            frameworks.add(label)
                            if label != 'React':
                                unsupported.add(label + ' component tests')
                except (ValueError, TypeError, AttributeError, UnicodeError):
                    pass
    return {'languages': sorted(languages), 'unsupported': sorted(unsupported), 'frameworks': sorted(frameworks)}


def unsupported_message(support):
    detected = ', '.join(support['unsupported'] or support['languages']) or 'an unrecognized source language/framework'
    return (f'Tests not submitted: {detected} is not supported by the prepared test worker. '
            'No tests were executed; this is not a repository test failure. '
            'Supported automatic checks: Python, JavaScript, TypeScript and React component units.')
