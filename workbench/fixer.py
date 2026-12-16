"""LaTeX 排版修复提案引擎（WS-3）。

支持两种模式：
- preset（默认，离线稳健）：按 demos/<sample>/presets/presets.json 顺序返回预设修复全文；
- llm（可选，联网）：调用 OpenAI 兼容接口生成受约束的修改后全文。
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class FixerError(RuntimeError):
    """无法生成修复候选时抛出的中文异常。"""


_LLM_SYSTEM_PROMPT = (
    "你是严谨的 LaTeX 学术排版修复助手。请仅输出修改后的完整 .tex 源码，不要附加任何解释或 Markdown 代码围栏。\n"
    "硬性红线：\n"
    "1. 绝对禁止新增 \\resizebox、\\tiny、\\scriptsize、固定尺寸的裸 \\vspace、\\newpage 或 \\clearpage；\n"
    "2. 绝对禁止删除或改写任何 \\cite、\\label、\\ref、\\caption 键名；\n"
    "3. 宽表请改用 tabularx + \\linewidth；超长公式请用 amsmath 的 multline / align 折行。"
)


def _strip_code_fences(text: str) -> str:
    """去除大模型可能顺手包裹的 ```latex ... ``` 围栏。"""
    stripped = text.strip()
    m = re.match(r"^```(?:latex|tex)?\s*\n([\s\S]*?)\n```$", stripped, flags=re.IGNORECASE)
    return m.group(1) if m else stripped


def _propose_preset(sample_dir: Path, round_no: int, attempt: int) -> dict[str, Any] | None:
    presets_dir = Path(sample_dir) / "presets"
    index_path = presets_dir / "presets.json"
    if not index_path.exists():
        raise FixerError(f"找不到预设补丁索引文件：{index_path}")

    try:
        spec = json.loads(index_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FixerError(f"预设补丁索引格式错误：{index_path}") from exc

    candidates = (spec.get("rounds") or {}).get(str(round_no))
    if not isinstance(candidates, list) or attempt < 1 or attempt > len(candidates):
        return None

    item = candidates[attempt - 1]
    rel_file = item.get("file")
    if not rel_file:
        raise FixerError(f"第 {round_no} 轮第 {attempt} 个预设条目缺少 file 字段。")

    tex_path = presets_dir / rel_file
    if not tex_path.exists():
        raise FixerError(f"找不到预设补丁：{tex_path}")

    return {
        "tex": tex_path.read_text(encoding="utf-8"),
        "name": str(item.get("name") or f"尝试 {attempt}"),
        "source": "preset",
    }


def _propose_llm(
    round_no: int,
    attempt: int,
    tex: str,
    defects: list[dict[str, Any]],
    feedback: str | None = None,
) -> dict[str, Any] | None:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise FixerError("未配置环境变量 LLM_API_KEY，请先配置或切换到「预设演示」模式。")

    base_url = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "deepseek-chat").strip()

    defect_lines = "\n".join(
        f"- [{d.get('kind', 'issue')}] 第 {d.get('line')} 行：{d.get('message', '')}"
        for d in defects
    ) or "- 请检查并消除当前排版溢出问题"
    user_prompt = (
        f"当前轮次：R{round_no}（第 {attempt} 次尝试）。\n"
        f"检测到的版面与编译问题：\n{defect_lines}\n"
    )
    if feedback:
        user_prompt += f"\n上一次尝试被安全门禁拦截，原因如下，请改用合规排版手法：\n{feedback}\n"
    user_prompt += f"\n当前完整源码：\n{tex}"

    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": _LLM_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.URLError as exc:
        raise FixerError(f"调用大模型接口失败：{exc}") from exc

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise FixerError("大模型返回结构异常，缺少 choices[0].message.content。") from exc

    cleaned = _strip_code_fences(str(content))
    if not cleaned:
        return None
    return {
        "tex": cleaned,
        "name": f"尝试 {attempt}：LLM（{model}）提案",
        "source": "llm",
    }


def propose_fix(
    sample_dir: Path,
    round_no: int,
    attempt: int,
    tex: str,
    defects: list[dict[str, Any]],
    mode: str = "preset",
    feedback: str | None = None,
) -> dict[str, Any] | None:
    """返回下一份修复候选全文；没有更多候选时返回 None。"""
    if mode == "preset":
        return _propose_preset(sample_dir, round_no, attempt)
    if mode == "llm":
        return _propose_llm(round_no, attempt, tex, defects, feedback=feedback)
    raise FixerError(f"不支持的修复模式：{mode}（仅支持 preset 或 llm）")
