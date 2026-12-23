"""Forwarder: project settings written before 0.4 still call this path."""
from pathlib import Path
import runpy
import sys

sys.argv.append("--question")
runpy.run_path(str(Path(__file__).resolve().parent.parent / "companion/claude_hooks.py"), run_name="__main__")
