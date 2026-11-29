"""`f1pipeline` command: start the pipeline API on localhost only."""

import os

import uvicorn

from f1pipeline.app import Config, create_app
from f1pipeline.framework import FrameworkError

HOST = "127.0.0.1"  # never expose the pipeline beyond this machine (ADR 0002)


def serve(config: Config | None = None) -> None:
    try:
        app = create_app(config or Config())
    except FrameworkError as exc:
        raise SystemExit(f"pipeline did not start: {exc}")
    uvicorn.run(app, host=HOST, port=int(os.environ.get("F1_PIPELINE_PORT", "8000")))
