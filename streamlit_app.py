"""Entry point for Streamlit Community Cloud, where nothing puts src/ on the import path."""

import runpy
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
runpy.run_path(str(SRC / "cruise" / "app" / "main.py"), run_name="__main__")
