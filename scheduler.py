from __future__ import annotations

import os
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from pathlib import Path

import config


class LockAlreadyHeldError(RuntimeError):
    pass


@contextmanager
def single_instance(lock_path: Path) -> Generator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise LockAlreadyHeldError(f"lock already exists: {lock_path}") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            _ = handle.write(str(os.getpid()))
        yield
    finally:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass


def run_with_optional_loop(settings: config.Settings, task: Callable[[config.Settings], int]) -> int:
    while True:
        exit_code = task(settings)
        if settings.once or settings.interval_hours is None:
            return exit_code
        time.sleep(settings.interval_hours * 60 * 60)
