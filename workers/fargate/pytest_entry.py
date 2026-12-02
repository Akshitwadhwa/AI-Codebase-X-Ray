"""Load trusted pytest before making repository modules importable."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, '/work/source')
if Path('/work/source/src').is_dir():
    sys.path.insert(0, '/work/source/src')
raise SystemExit(pytest.main(sys.argv[1:]))
