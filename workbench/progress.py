"""工作台长任务实时阶段追踪（线程安全内存态，零第三方依赖）。

供后端在执行 MiKTeX 编译或真实 DSH Agent 动态修复时，向前端实时推送当前阶段与步数。
"""

from __future__ import annotations

import threading
import time
from typing import Any


class ProgressTracker:
    """按项目 sample ID 维护当前正在执行的实时阶段与最近步骤流。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, Any]] = {}

    def start(self, sample: str, stage: str, detail: str = "") -> None:
        now = time.time()
        with self._lock:
            self._data[sample] = {
                "active": True,
                "stage": stage,
                "detail": detail,
                "startedAt": now,
                "updatedAt": now,
                "steps": [{"ts": now, "stage": stage, "detail": detail}],
            }

    def update(self, sample: str, stage: str, detail: str = "") -> None:
        now = time.time()
        with self._lock:
            cur = self._data.get(sample)
            if cur is None:
                cur = {
                    "active": True,
                    "stage": stage,
                    "detail": detail,
                    "startedAt": now,
                    "updatedAt": now,
                    "steps": [],
                }
                self._data[sample] = cur
            cur["active"] = True
            cur["stage"] = stage
            cur["detail"] = detail
            cur["updatedAt"] = now
            steps: list[dict[str, Any]] = cur["steps"]
            if not steps or steps[-1]["stage"] != stage or steps[-1]["detail"] != detail:
                steps.append({"ts": now, "stage": stage, "detail": detail})
                if len(steps) > 24:
                    del steps[:-24]

    def finish(self, sample: str, stage: str = "完成", detail: str = "") -> None:
        now = time.time()
        with self._lock:
            cur = self._data.get(sample)
            if cur is None:
                return
            cur["active"] = False
            cur["stage"] = stage
            cur["detail"] = detail
            cur["updatedAt"] = now

    def snapshot(self, sample: str) -> dict[str, Any]:
        with self._lock:
            cur = self._data.get(sample)
            if cur is None:
                return {"active": False, "stage": "", "detail": "", "elapsedSec": 0.0, "steps": []}
            elapsed = max(0.0, time.time() - float(cur.get("startedAt") or time.time()))
            return {
                "active": bool(cur.get("active")),
                "stage": str(cur.get("stage") or ""),
                "detail": str(cur.get("detail") or ""),
                "elapsedSec": round(elapsed, 1),
                "steps": list(cur.get("steps") or []),
            }


tracker = ProgressTracker()
