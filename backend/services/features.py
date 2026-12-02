"""Static feature candidates and evidence-based, file-level test associations."""
import ast
from pathlib import Path

from ..models import AnalysisResult


def is_test(path: str) -> bool:
    p = Path(path)
    return p.suffix == '.py' and (p.name == 'test.py' or p.name.startswith('test_') or p.name.endswith('_test.py'))


def discover_features(result: AnalysisResult, root: Path | None = None, javascript=False) -> dict:
    import re
    def js_test(path):
        return bool(re.search(r'\.(test|spec)\.(js|mjs|cjs|ts|tsx|jsx)$', path))
    tests = sorted(path for path in result.files if is_test(path) or javascript and js_test(path))
    candidates = []
    warnings = ["Feature candidates are inferred from source structure, not a complete specification of intended behaviour.",
                "Test associations are static and file-level. Passing associated tests does not prove feature coverage."]
    for path in result.files:
        if Path(path).suffix not in {'.py', '.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx'} or is_test(path) or js_test(path) or any(part in {'tests', 'test', '__tests__'} for part in Path(path).parts):
            continue
        if Path(path).name in {'__init__.py', 'conftest.py'}:
            continue
        routes = []
        if root and path.endswith('.py'):
            try:
                tree = ast.parse((root / path).read_text(encoding='utf-8'))
                for node in ast.walk(tree):
                    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for dec in node.decorator_list:
                        if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                                and dec.func.attr in {'get', 'post', 'put', 'delete', 'patch'} and dec.args
                                and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str)):
                            routes.append((f'{dec.func.attr.upper()} {dec.args[0].value}', node.lineno))
            except (OSError, SyntaxError, UnicodeError, RecursionError):
                pass
        for label, line in routes or [(Path(path).stem.replace('_', ' '), 1)]:
            matched = []
            for test in tests:
                reasons = []
                if any(i.file_path == test and i.resolved_file == path for i in result.imports):
                    reasons.append('Test file imports this module')
                if Path(test).stem.removeprefix('test_').removesuffix('_test').removesuffix('.test').removesuffix('.spec') == Path(path).stem:
                    reasons.append('Test filename matches module name')
                if reasons:
                    matched.append({'path': test, 'reasons': reasons, 'confidence': 'module-level'})
            supported = path.endswith('.py') or javascript and Path(path).suffix in {'.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx'}
            candidates.append({'id': f'{path}:{line}', 'name': label, 'kind': 'route' if routes else 'module',
                               'path': path, 'line': line, 'supported': supported, 'tests': matched,
                               'status': ('not_run' if matched else 'no_matching_tests') if supported else 'unsupported'})
    if len(candidates) > 150:
        warnings.append(f'Feature display limited to 150 of {len(candidates)} candidates.')
    return {'repository': result.repository, 'features': candidates[:150], 'test_files': tests, 'warnings': warnings}
