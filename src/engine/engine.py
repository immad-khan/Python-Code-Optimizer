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

    _ap = argparse.ArgumentParser(description="PyOptimize — Verified Python Optimizer + Optional CEGIS AI Synthesis")
    _ap.add_argument("file", help="Path to Python source file (or '-' for stdin)")
    _ap.add_argument("--stdin", default="", help="Program stdin string")
    _ap.add_argument("--hints", default="", help="Input shape hints (e.g. 'sorted, positive')")
    _ap.add_argument("--ai", action="store_true", help="Enable Neuro-Symbolic CEGIS AI synthesis pass")
    _ap.add_argument("--base-url", default="http://localhost:11434/v1", help="OpenAI-compatible API base URL (default: Ollama)")
    _ap.add_argument("--model", default="qwen2.5-coder:7b", help="Model identifier")
    _ap.add_argument("--api-key", default="", help="API key (or set PYOPTIMIZE_API_KEY env var)")
    _ap.add_argument("--rounds", type=int, default=2, help="Max CEGIS counterexample repair rounds (1-3)")
    _ap.add_argument("--mode", choices=["smart", "always"], default="smart", help="When to invoke AI synthesis")
    _args = _ap.parse_args()

    _src = _sys.stdin.read() if _args.file == "-" else Path(_args.file).read_text()
    if _args.ai:
        import os as _os
        _key = _args.api_key or _os.environ.get("PYOPTIMIZE_API_KEY", "")
        _sys.stdout.write(run_cegis_pipeline(
            _src, stdin=_args.stdin, hints=_args.hints, mode=_args.mode,
            max_rounds=_args.rounds, model_label=_args.model,
            base_url=_args.base_url, api_key=_key, model=_args.model,
        ) + "\n")
    else:
        _sys.stdout.write(run_pipeline(_src, stdin=_args.stdin, hints=_args.hints) + "\n")

