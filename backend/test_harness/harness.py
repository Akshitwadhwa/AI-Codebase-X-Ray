"""Runs only inside the unprivileged worker, never in the coordinator."""
import ast
from pathlib import Path


def load_functions(target, names, globals=None):
    root = Path.cwd().resolve()
    path = (root / target).resolve()
    if root not in path.parents:
        raise ValueError('Target must be inside the source snapshot')
    tree = ast.parse(path.read_text())
    definitions = {node.name: node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    missing = set(names) - definitions.keys()
    if missing:
        raise ValueError(f'Unknown source functions: {sorted(missing)}')
    module = ast.Module(body=[definitions[name] for name in names], type_ignores=[])
    ast.fix_missing_locations(module)
    namespace = {'__name__': 'xray_isolated_unit', '__file__': str(path), **(globals or {})}
    exec(compile(module, str(path), 'exec'), namespace)
    return {name: namespace[name] for name in names}
