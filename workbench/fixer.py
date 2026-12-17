"""LaTeX 排版修复提案引擎。

支持三种模式：
- dsh（动态，默认优先推荐）：直接调用本机 DeepSeek Harness (dsh) CLI，
  在隔离沙箱中结合真实编译溢出与门禁反馈动态修改任意导入的 .tex 论文；
- preset（离线保底）：按 demos/<sample>/presets/presets.json 顺序回放预设补丁；
- llm（备用）：通过环境变量 LLM_API_KEY 调用 OpenAI 兼容接口。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ProgressCallback = Callable[[str, str], None]

_DSH_CACHE: dict[str, Any] | None = None


class FixerError(RuntimeError):
    """无法生成修复候选时抛出的中文异常。"""


_LLM_SYSTEM_PROMPT = (
    "你是严谨的 LaTeX 学术排版修复助手。请仅输出修改后的完整 .tex 源码，不要附加任何解释或 Markdown 代码围栏。\n"
    "硬性红线：\n"
    "1. 绝对禁止新增 \\resizebox、\\tiny、\\scriptsize、固定尺寸的裸 \\vspace、\\newpage 或 \\clearpage；\n"
    "2. 绝对禁止删除或改写任何 \\cite、\\label、\\ref、\\caption 键名；\n"
    "3. 宽表请改用 tabularx + \\linewidth（双栏宽表用 table* + \\textwidth）；超长公式请用 amsmath 的 multline / align 折行。"
)


def _strip_code_fences(text: str) -> str:
    """去除大模型可能顺手包裹的 ```latex ... ``` 围栏。"""
    stripped = text.strip()
    m = re.match(r"^```(?:latex|tex)?\s*\n([\s\S]*?)\n```$", stripped, flags=re.IGNORECASE)
    return m.group(1) if m else stripped


def _extract_full_latex(text: str) -> str | None:
    """若模型仅在回复文本中输出完整 LaTeX 文档而未写盘，尝试安全提取。"""
    cleaned = _strip_code_fences(text)
    m = re.search(r"(\\documentclass[\s\S]*?\\end\{document\})", cleaned)
    return m.group(1).strip() + "\n" if m else None


def _resolve_dsh_invocation() -> tuple[list[str], dict[str, str], str | None]:
    """解析本机 DSH CLI 的直接可执行命令，优先直启 Electron Node 模式避免 cmd.exe 转义问题。"""
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")

    candidates: list[Path] = []
    for name in ("dsh.cmd", "dsh"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    default_cmd = Path(r"D:\DshDesktop\resources\runtime\cli\bin\dsh.cmd")
    if default_cmd.is_file():
        candidates.append(default_cmd)

    for cand in candidates:
        resolved = cand.resolve()
        # 检查是否为 DshDesktop 打包布局：...\resources\runtime\cli\bin\dsh.cmd
        if resolved.name.lower() == "dsh.cmd":
            bin_dir = resolved.parent
            exe = (bin_dir / ".." / ".." / ".." / ".." / "DeepSeek Harness.exe").resolve()
            cli_js = (
                bin_dir
                / ".."
                / ".."
                / ".."
                / "app.asar"
                / "dsh"
                / "node_modules"
                / "@deepseek-ai"
                / "dsh-desktop-host"
                / "lib"
                / "cli.js"
            ).resolve()
            if exe.is_file() and cli_js.is_file():
                env["ELECTRON_RUN_AS_NODE"] = "1"
                return [str(exe), "--expose-internals", str(cli_js)], env, str(resolved)
            return ["cmd.exe", "/c", str(resolved)], env, str(resolved)
        return [str(resolved)], env, str(resolved)

    return [], env, None


def probe_dsh_cli(force_refresh: bool = False) -> dict[str, Any]:
    """探测本机 DSH CLI 与 headless profile 是否可用于实时动态修复。"""
    global _DSH_CACHE
    if _DSH_CACHE is not None and not force_refresh:
        return dict(_DSH_CACHE)

    cmd, env, display_path = _resolve_dsh_invocation()
    profile = os.environ.get("DSH_FIX_PROFILE", "headless").strip() or "headless"
    profile_dir = Path.home() / ".dsh" / "profiles" / profile

    if not cmd:
        info = {
            "available": False,
            "path": None,
            "version": None,
            "profile": profile,
            "profileReady": profile_dir.is_dir(),
            "reason": "未在本机 PATH 或默认目录检测到 dsh CLI。",
        }
        _DSH_CACHE = info
        return dict(info)

    version: str | None = None
    ok = False
    reason = ""
    try:
        proc = subprocess.run(
            [*cmd, "--version"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=12,
        )
        ver_text = (proc.stdout or "").strip()
        if proc.returncode == 0 and ver_text:
            version = ver_text.splitlines()[-1].strip()
            ok = True
        else:
            reason = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip()[:200]
    except Exception as exc:
        reason = str(exc)

    plugin_dir = profile_dir / "node_modules" / "dsh-latex-studio"
    info = {
        "available": ok and profile_dir.is_dir(),
        "path": display_path,
        "version": version,
        "profile": profile,
        "profileReady": profile_dir.is_dir(),
        "pluginMounted": plugin_dir.is_dir(),
        "reason": "" if (ok and profile_dir.is_dir()) else (reason or f"缺少 DSH profile：{profile}"),
    }
    _DSH_CACHE = info
    return dict(info)


def _build_dsh_prompt(
    entry: str,
    round_no: int,
    attempt: int,
    defects: list[dict[str, Any]],
    audit: dict[str, Any] | None = None,
    instruction: str = "",
    feedback: str | None = None,
) -> str:
    lines: list[str] = [
        f"你是 dsh-latex-studio 的实时 LaTeX 排版修复专家（当前执行第 R{round_no} 轮、第 {attempt} 次提案）。",
        f"请直接读取并原地修改当前工作区中的入口源文件 `{entry}`，完成最小必要的规范排版修改。",
        "",
    ]

    tpl = (audit or {}).get("template") if isinstance(audit, dict) else None
    if isinstance(tpl, dict) and tpl:
        col = "双栏" if tpl.get("columnType") == "double" else "单栏"
        lines.append(
            f"【文档模板规范】{tpl.get('name') or tpl.get('id') or '通用'}（{col}），"
            f"推荐表宽 `{tpl.get('defaultTableWidth', '\\\\linewidth')}`，推荐图宽 `{tpl.get('defaultFigureWidth', '\\\\linewidth')}`。"
        )
        for hit in tpl.get("forbiddenPackageHits") or []:
            lines.append(f"- 模板宏包冲突：{hit.get('message')}")
        lines.append("")

    if instruction.strip():
        lines.append(f"【用户本轮指定修改意图（最高优先）】\n{instruction.strip()}\n")

    defect_lines = [
        f"- [{d.get('kind', 'issue')}] 第 {d.get('line')} 行：{d.get('message', '')}"
        for d in (defects or [])
    ]
    bib = (audit or {}).get("bib") if isinstance(audit, dict) else None
    if isinstance(bib, dict):
        for miss in bib.get("missingInBib") or []:
            defect_lines.append(f"- [bib] 正文引用键 `{miss}` 在 .bib 中未定义")
    if defect_lines:
        lines.append("【当前 MiKTeX 真实编译与审计诊断】")
        lines.extend(defect_lines)
        lines.append("")
    elif not instruction.strip():
        lines.append("【当前诊断】当前文档暂无编译错误或明显溢出，请仅在确有必要处做轻微规范排版润色。\n")

    if feedback:
        lines.append("【重要：上一次尝试已被系统安全门禁拦截，请彻底修正以下问题后重新修改】")
        lines.append(feedback)
        lines.append("")

    lines.extend(
        [
            "【必须严格遵守的硬性红线（修改后将由插件内核强制检验）】",
            "1. 绝对禁止新增 \\resizebox、\\tiny、\\scriptsize、固定尺寸的裸 \\vspace、\\newpage 或 \\clearpage；",
            "2. 绝对禁止删除、重命名或破坏任何已有的 \\cite{...}、\\label{...}、\\ref{...}、\\caption{...} 键名与正文学术数据；",
            "3. 宽表溢出优先改用 tabularx（单栏用 \\linewidth，双栏宽表升级为 \\begin{table*}[t] + tabularx{\\textwidth}），"
            "并确保导言区引入 \\usepackage{tabularx}；若表格列数较多（>=5 列），务必配合 \\small、\\setlength{\\tabcolsep}{3pt}（或 2pt）"
            "以及 >{\\raggedright\\arraybackslash}X 防止窄列出现 1-6pt 微小 Overfull；超长公式改用 amsmath 的 multline / align 折行；",
            "4. 直接修改并保存工作区中的 `" + entry + "` 文件即可，无需在沙箱内执行 pdflatex/xelatex 编译（工作台会在门禁复核后统一编译）；不要创建多余临时文件；",
            "5. 修改保存完毕后，请仅输出 1–2 句简洁中文，说明你改了哪几处以及原因。",
        ]
    )
    return "\n".join(lines)


def _propose_dsh(
    work_dir: Path | None,
    entry: str,
    round_no: int,
    attempt: int,
    tex: str,
    defects: list[dict[str, Any]],
    audit: dict[str, Any] | None = None,
    instruction: str = "",
    feedback: str | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any] | None:
    dsh_info = probe_dsh_cli()
    if not dsh_info.get("available"):
        raise FixerError(f"本机 DSH CLI 不可用：{dsh_info.get('reason') or '请确认已安装 DeepSeek Harness'}。")

    cmd, env, _display = _resolve_dsh_invocation()
    profile = str(dsh_info["profile"])
    prompt = _build_dsh_prompt(
        entry=entry,
        round_no=round_no,
        attempt=attempt,
        defects=defects,
        audit=audit,
        instruction=instruction,
        feedback=feedback,
    )

    if on_progress:
        on_progress("启动本机 DSH Agent", f"第 {attempt} 次提案（profile={profile}）")

    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="dsh-wb-sandbox-") as tmp:
        sandbox = Path(tmp)
        if work_dir and Path(work_dir).is_dir():
            shutil.copytree(
                work_dir,
                sandbox,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("presets", ".latex-studio", "__pycache__"),
            )
        entry_path = sandbox / entry
        entry_path.parent.mkdir(parents=True, exist_ok=True)
        entry_path.write_text(tex, encoding="utf-8")

        full_cmd = [
            *cmd,
            "--profile",
            profile,
            "--permission-mode",
            "workspace-write",
            "--approval-policy",
            "never",
            "--json",
            "-",
        ]
        try:
            proc = subprocess.Popen(
                full_cmd,
                cwd=str(sandbox),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        except OSError as exc:
            raise FixerError(f"无法启动本机 DSH CLI：{exc}") from exc

        assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
        try:
            proc.stdin.write(prompt)
            proc.stdin.close()
        except OSError:
            pass

        step_no = 0
        final_text = ""
        error_msg = ""
        deadline = t0 + 180.0

        try:
            for raw_line in proc.stdout:
                if time.time() > deadline:
                    proc.kill()
                    raise FixerError("本机 DSH 实时修复超时（超过 180 秒），请重试或缩小修改范围。")
                line = raw_line.strip()
                if not line or not line.startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                etype = ev.get("type")
                if etype == "status" and ev.get("phase") == "step_start":
                    step_no = int(ev.get("step") or (step_no + 1))
                    if on_progress:
                        on_progress("DSH 正在分析与修版", f"第 {attempt} 次提案 · Step {step_no}")
                elif etype == "tool_call":
                    tool_name = str(ev.get("tool") or "tool")
                    if on_progress:
                        on_progress("DSH 正在读写工程", f"调用 {tool_name}（Step {max(1, step_no)}）")
                elif etype == "final":
                    final_text = str(ev.get("text") or "").strip()
                    reason = ev.get("reason") or {}
                    if reason.get("kind") == "error":
                        err_obj = reason.get("error") or {}
                        error_msg = str(err_obj.get("message") or "DSH 执行出错")
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise FixerError("本机 DSH 进程未及时退出，已中止本次尝试。")

        stderr_tail = (proc.stderr.read() or "").strip()
        if error_msg:
            raise FixerError(f"DSH 实时修复失败：{error_msg}")
        if proc.returncode != 0 and not entry_path.is_file():
            raise FixerError(f"DSH 进程异常退出（code={proc.returncode}）：{stderr_tail[:240]}")

        edited_tex = entry_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        orig_norm = tex.replace("\r\n", "\n")
        if edited_tex == orig_norm:
            fallback = _extract_full_latex(final_text)
            if fallback and fallback != orig_norm:
                edited_tex = fallback
            else:
                if proc.returncode != 0:
                    raise FixerError(f"DSH 未生成有效修改（exit={proc.returncode}）：{stderr_tail[:240]}")
                return None

    elapsed_ms = int((time.time() - t0) * 1000)
    summary = re.sub(r"\s+", " ", final_text).strip()[:220] if final_text else "已完成源码排版修订。"
    return {
        "tex": edited_tex,
        "name": f"DSH 实时修版（尝试 {attempt}）",
        "source": "dsh",
        "summary": summary,
        "steps": max(1, step_no),
        "durationMs": elapsed_ms,
    }


def _propose_preset(sample_dir: Path, round_no: int, attempt: int) -> dict[str, Any] | None:
    presets_dir = Path(sample_dir) / "presets"
    index_path = presets_dir / "presets.json"
    if not index_path.exists():
        raise FixerError(f"找不到预设补丁索引文件：{index_path}（自定义工程请使用「DSH 实时修复」模式）。")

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
    instruction: str = "",
    feedback: str | None = None,
) -> dict[str, Any] | None:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise FixerError("未配置环境变量 LLM_API_KEY；推荐直接切换「DSH 实时修复」复用本机 DSH 模型。")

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
    if instruction.strip():
        user_prompt += f"\n用户本轮指定修改意图：\n{instruction.strip()}\n"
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
    mode: str = "dsh",
    feedback: str | None = None,
    *,
    work_dir: Path | None = None,
    entry: str = "main.tex",
    audit: dict[str, Any] | None = None,
    instruction: str = "",
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any] | None:
    """返回下一份修复候选全文；没有更多候选时返回 None。"""
    if mode == "dsh":
        return _propose_dsh(
            work_dir=work_dir,
            entry=entry,
            round_no=round_no,
            attempt=attempt,
            tex=tex,
            defects=defects,
            audit=audit,
            instruction=instruction,
            feedback=feedback,
            on_progress=on_progress,
        )
    if mode == "preset":
        return _propose_preset(sample_dir, round_no, attempt)
    if mode == "llm":
        return _propose_llm(round_no, attempt, tex, defects, instruction=instruction, feedback=feedback)
    raise FixerError(f"不支持的修复模式：{mode}（仅支持 dsh、preset 或 llm）")
