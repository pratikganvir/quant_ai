"""Serve the strategy research dashboard on http://127.0.0.1:8770."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import uvicorn

from quant.dashboard.app import create_app


def main() -> None:
    uvicorn.run(create_app(), host="127.0.0.1", port=8770)


if __name__ == "__main__":
    main()
