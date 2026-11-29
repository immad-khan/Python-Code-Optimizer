"""PyOptimize engine loader.

The implementation is split into ordered parts to keep concerns separated while
preserving a single shared namespace.  Importing this module executes the parts
in order; the Pyodide worker also loads the same parts in order.
"""
from pathlib import Path

_PARTS = [
    "engine_01_foundation.py",
    "engine_02_runtime.py",
    "engine_03_rules.py",
    "engine_04_optimize.py",
    "engine_05_pipeline.py",
]

_dir = Path(__file__).resolve().parent
for _name in _PARTS:
    _code = (_dir / _name).read_text()
    exec(compile(_code, str(_dir / _name), "exec"), globals())

del _PARTS, _dir, _name, _code

if __name__ == "__main__":
    import argparse
    import sys as _sys

    _ap = argparse.ArgumentParser(description="VeriFlow Optimizer — Verified Python Complexity & Neural Cost-Guided Optimizer")
    _ap.add_argument("file", help="Path to Python source file (or '-' for stdin)")
    _ap.add_argument("--stdin", default="", help="Program stdin string")
    _ap.add_argument("--hints", default="", help="Input shape hints")
    _args = _ap.parse_args()

    _src = _sys.stdin.read() if _args.file == "-" else Path(_args.file).read_text()
    _sys.stdout.write(run_pipeline(_src, stdin=_args.stdin, hints=_args.hints) + "\n")
