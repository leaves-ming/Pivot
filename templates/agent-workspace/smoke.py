#!/usr/bin/env python3
from pathlib import Path
import runpy
import sys

root = Path(__file__).resolve().parents[2]
sys.argv = [str(root / "scripts/template_package_smoke.py"), str(Path(__file__).resolve().parent)]
runpy.run_path(str(root / "scripts/template_package_smoke.py"), run_name="__main__")
