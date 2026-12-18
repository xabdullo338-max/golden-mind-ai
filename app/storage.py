from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping


def validate_worker_storage(
    run_trading_worker: bool,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Require an explicitly mounted persistent data directory for live workers.

    Serverless /tmp storage and implicit repository-relative paths are not
    suitable for order journals and execution watermarks used across restarts.
    """
    if not run_trading_worker:
        return

    env = os.environ if environ is None else environ
    if env.get("VERCEL") == "1":
        raise RuntimeError(
            "Trading worker cannot run on Vercel serverless storage; use a dedicated always-on worker"
        )

    configured = env.get("GMAI_DATA_DIR", "").strip()
    if not configured:
        raise RuntimeError(
            "Trading worker requires GMAI_DATA_DIR to point to a persistent mounted volume"
        )
    if not Path(configured).expanduser().is_absolute():
        raise RuntimeError("GMAI_DATA_DIR must be an absolute path to a persistent mounted volume")


def data_path(filename: str) -> str:
    """Return a writable path for local and serverless runtimes.

    Vercel's deployed filesystem is read-only except for /tmp. Local runs
    continue to use the repository's data/ directory.
    """
    if os.getenv("VERCEL") == "1":
        root = Path("/tmp/golden-mind-ai")
    else:
        root = Path(os.getenv("GMAI_DATA_DIR", "data"))
    root.mkdir(parents=True, exist_ok=True)
    return str(root / filename)
