"""FastAPI app factory for the pipeline service."""

import os
import time
from collections.abc import Callable
from datetime import UTC, datetime
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from f1pipeline import calendar, health, storage
from f1pipeline.fetch import FetchClient
from f1pipeline.framework import FrameworkError, load_framework

PIPELINE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = PIPELINE_DIR.parent
CHANGED_WARNING = "framework changed: check numbers file"
CONFIRMED_KEY = "framework_doc_sha256_confirmed"


@dataclass
class Config:
    doc_path: Path = REPO_ROOT / "F1 Retrospective Rating Framework (2010–).md"
    numbers_path: Path = REPO_ROOT / "framework.yaml"
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("F1_DATA_DIR", REPO_ROOT / "data")))
    commands: dict[str, list[str]] = field(default_factory=lambda: {"uv": ["uv"], "claude": ["claude"], "opencode": ["opencode"]})
    transport: httpx.BaseTransport | None = None  # None: real network; tests pass a FakeTransport
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep

    @property
    def db_path(self) -> Path:
        return self.data_dir / "f1.sqlite3"


def create_app(config: Config) -> FastAPI:
    load_framework(config.doc_path, config.numbers_path)  # invalid numbers stop startup
    storage.migrate(config.db_path)
    app = FastAPI(title="f1pipeline")
    fetch = FetchClient(config.data_dir / "cache", config.transport, config.clock, config.sleep)

    @app.exception_handler(FrameworkError)
    def framework_error(request: Request, exc: FrameworkError):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.get("/settings/framework")
    def framework_status():
        fw = load_framework(config.doc_path, config.numbers_path)
        with storage.connect(config.db_path) as conn:
            confirmed = storage.get_setting(conn, CONFIRMED_KEY)
        return {
            "doc_sha256": fw.doc_sha256,
            "numbers_sha256": fw.numbers_sha256,
            "confirmed_doc_sha256": confirmed,
            "warning": None if confirmed == fw.doc_sha256 else CHANGED_WARNING,
        }

    @app.post("/settings/framework/confirm")
    def confirm_in_sync():
        fw = load_framework(config.doc_path, config.numbers_path)
        with storage.connect(config.db_path) as conn:
            storage.set_setting(conn, CONFIRMED_KEY, fw.doc_sha256)
        return framework_status()

    @app.get("/settings/health")
    def health_checks():
        return {"checks": health.run_checks(config.commands, PIPELINE_DIR)}

    @app.get("/calendar/{season}")
    def season_calendar(season: int):
        now = datetime.fromtimestamp(config.clock(), UTC)
        if not calendar.FIRST_SEASON <= season <= now.year:
            raise HTTPException(404, f"season must be {calendar.FIRST_SEASON}-{now.year}")
        with storage.connect(config.db_path) as conn:
            return {"season": season, "rounds": calendar.load_season(fetch, conn, season, now)}

    return app
