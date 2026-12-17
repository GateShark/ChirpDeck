"""Thread-safe progress for a radio download or upload.

The clone runs in a worker thread. ``GET /api/radio/progress`` reads this
snapshot from the event loop while that worker is still inside ``sync_in``
or ``sync_out``.
"""

from __future__ import annotations

import threading
import time
from typing import Any


class RadioProgress:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.active = False
        self.operation: str | None = None
        self.percent: int | None = None
        self.cur: int | None = None
        self.max: int | None = None
        self.stage_text = ""
        self.message = ""
        self.error: str | None = None
        self._started: float | None = None
        self._elapsed_ms = 0

    def reset(self) -> None:
        with self._lock:
            self._clear_locked()

    def begin(self, operation: str, stage: str) -> None:
        with self._lock:
            self._clear_locked()
            self.active = True
            self.operation = operation
            self.stage_text = stage
            self.message = stage
            self.percent = None
            self._started = time.monotonic()

    def stage(self, text: str, *, percent: int | None = None) -> None:
        with self._lock:
            if not self.active:
                return
            self.stage_text = text
            self.message = text
            self.percent = percent

    def observe_status(self, status: Any) -> None:
        """Apply one ``chirp_common.Status`` update from ``radio.status_fn``."""

        cur = getattr(status, "cur", None)
        maximum = getattr(status, "max", None)
        msg = getattr(status, "msg", None)
        if msg is None:
            msg = getattr(status, "message", None)
        try:
            cur_i = int(cur) if cur is not None else None
            max_i = int(maximum) if maximum is not None else None
        except (TypeError, ValueError):
            return
        with self._lock:
            if not self.active:
                return
            self.cur = cur_i
            self.max = max_i
            if max_i is not None and max_i > 0 and cur_i is not None:
                self.percent = max(0, min(100, int(round(100 * cur_i / max_i))))
            else:
                self.percent = None
            cloning = "Cloning from radio…" if self.operation == "download" else "Cloning to radio…"
            self.stage_text = cloning
            self.message = str(msg).strip() or cloning

    def finish(self, message: str) -> None:
        with self._lock:
            self._freeze_elapsed()
            self.active = False
            self.percent = 100
            self.stage_text = "Done"
            self.message = message
            self.error = None

    def fail(self, message: str) -> None:
        with self._lock:
            self._freeze_elapsed()
            self.active = False
            self.stage_text = "Error"
            self.message = message
            self.error = message

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self.active,
                "operation": self.operation,
                "percent": self.percent,
                "cur": self.cur,
                "max": self.max,
                "stage": self.stage_text,
                "message": self.message,
                "elapsed_ms": self._elapsed_locked(),
                "error": self.error,
            }

    def _clear_locked(self) -> None:
        self.active = False
        self.operation = None
        self.percent = None
        self.cur = None
        self.max = None
        self.stage_text = ""
        self.message = ""
        self.error = None
        self._started = None
        self._elapsed_ms = 0

    def _freeze_elapsed(self) -> None:
        self._elapsed_ms = self._elapsed_locked()
        self._started = None

    def _elapsed_locked(self) -> int:
        if self._started is None:
            return self._elapsed_ms
        return max(0, int((time.monotonic() - self._started) * 1000))


radio_progress = RadioProgress()
