import runpy
import sys
from pathlib import Path

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))
runpy.run_path(str(backend / "scripts" / "reindex.py"), run_name="__main__")
