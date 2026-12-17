"""Python 侧调用 bridge/bridge.mjs 的薄封装。

严格使用列表参数调用 subprocess.run（禁止 shell=True），
以兼容含空格与中文的 Windows 路径，并安全解码 UTF-8 输出。
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BRIDGE_SCRIPT = REPO_ROOT / "bridge" / "bridge.mjs"


class BridgeError(RuntimeError):
    """调用 Node 桥接脚本失败时抛出。"""


def _run_bridge(args: list[str], timeout: int = 180) -> dict[str, Any]:
    """执行 bridge.mjs 并解析其 stdout 最后一行 JSON。"""
    if not BRIDGE_SCRIPT.exists():
        raise BridgeError(f"找不到桥接脚本：{BRIDGE_SCRIPT}")

    proc = subprocess.run(
        ["node", str(BRIDGE_SCRIPT), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
    if not lines:
        stderr_hint = (proc.stderr or "").strip()[:300]
        raise BridgeError(f"桥接脚本未返回 JSON（exit={proc.returncode}）：{stderr_hint}")
    try:
        data = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise BridgeError(f"桥接脚本输出不是合法 JSON：{lines[-1][:200]}") from exc
    if not isinstance(data, dict):
        raise BridgeError("桥接脚本返回结构异常，期望 JSON 对象。")
    return data


def compile_project(project_dir: Path, entry: str = "main.tex", clean: bool = False) -> dict[str, Any]:
    """编译指定工程并渲染逐页 PNG，返回符合契约 04 §1.1 的结果字典。"""
    args = ["compile", "--dir", str(project_dir.resolve()), "--entry", entry]
    if clean:
        args.append("--clean")
    return _run_bridge(args, timeout=240)


def check_candidate(base_tex: str, before_tex: str, after_tex: str) -> dict[str, Any]:
    """运行内容保全（Guard）与伪修复拦截（Policy）检查。"""
    with tempfile.TemporaryDirectory(prefix="dsh-latex-check-") as tmp:
        tmp_dir = Path(tmp)
        base_file = tmp_dir / "base.tex"
        before_file = tmp_dir / "before.tex"
        after_file = tmp_dir / "after.tex"
        base_file.write_text(base_tex, encoding="utf-8")
        before_file.write_text(before_tex, encoding="utf-8")
        after_file.write_text(after_tex, encoding="utf-8")
        return _run_bridge(
            [
                "check",
                "--base",
                str(base_file),
                "--before",
                str(before_file),
                "--after",
                str(after_file),
            ],
            timeout=60,
        )


def probe_doctor() -> dict[str, Any]:
    """探测本机 MiKTeX、latexmk、Poppler 与内置模板状态。"""
    return _run_bridge(["doctor"], timeout=30)


def audit_project(project_dir: Path, entry: str = "main.tex") -> dict[str, Any]:
    """识别文档模板规范、执行静态 Lint 与 BibTeX 参考文献对账。"""
    return _run_bridge(
        ["audit", "--dir", str(project_dir.resolve()), "--entry", entry],
        timeout=60,
    )
