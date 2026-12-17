"""实时 DSH 插件流式会话与外部本地目录监听引擎（零额外依赖）。

实现双路实时同步：
- 方式 A（LiveDshSessionManager）：在目标工程工作目录直接启动挂载了 `dsh-latex-studio`
  插件的本机 `dsh` CLI，逐行消费 `--json` NDJSON 事件流并通过 SSE 实时广播思考、
  插件工具调用、源码改写 Diff、门禁拦截及页图/得分检查点；
- 方式 B（watch_linked_directory）：监听任意已挂载的本机外部论文目录（如正在被
  DSH Desktop 或终端 DSH CLI 编辑的目录），在 `.tex` / `.latex-studio/` / `.pdf`
  更新时实时同步源码、Diff、页图与得分至浏览器校样台。
"""

from __future__ import annotations

import hashlib
import json
import queue
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import bridge_client
import fixer
import scoring

PLUGIN_TOOLS = frozenset(
    {
        "latex_doctor",
        "latex_build",
        "latex_lint",
        "bib_tool",
        "vto_start",
        "vto_inspect",
        "vto_fix",
        "vto_verify",
        "vto_report",
        "vto_rollback",
    }
)
COMPILE_LIKE_TOOLS = frozenset({"latex_build", "vto_verify", "vto_inspect"})
EDIT_LIKE_TOOLS = frozenset({"vto_fix", "vto_rollback", "edit", "write", "write_file", "edit_file", "apply_patch"})


def _short_text(text: str, limit: int = 220) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    return cleaned if len(cleaned) <= limit else cleaned[:limit] + "…"


def _summarize_tool_input(tool: str, inp: Any) -> str:
    if not isinstance(inp, dict):
        return _short_text(str(inp), 100)
    parts: list[str] = []
    for key in ("dir", "entry", "file", "action", "pages", "round", "apply", "template", "command", "file_path"):
        if key in inp and inp[key] not in (None, ""):
            val = inp[key]
            if isinstance(val, str) and len(val) > 48:
                val = val[:45] + "…"
            parts.append(f"{key}={val}")
    if not parts and "edits" in inp and isinstance(inp["edits"], list):
        parts.append(f"edits={len(inp['edits'])} 处")
    return ", ".join(parts[:4])


def _is_blocked_tool_result(tool: str, status: str, result_text: str) -> bool:
    if status and status not in ("completed", "ok", "success"):
        return True
    low = result_text.lower()
    if tool == "vto_fix" and (
        "修复被拒绝" in result_text
        or "不会写入" in result_text
        or "policy" in low and ("违规" in result_text or "violation" in low)
        or "禁止编辑" in result_text
        or "受保护" in result_text and "丢失" in result_text
    ):
        return True
    return False


def _build_live_plugin_prompt(
    entry: str,
    instruction: str = "",
    defects: list[dict[str, Any]] | None = None,
    audit: dict[str, Any] | None = None,
) -> str:
    """构造让真实 DSH 自主驱动 dsh-latex-studio 插件工具链的实时任务指令。"""
    lines: list[str] = [
        f"你正在通过 dsh-latex-studio 插件实时优化当前工作区中的 LaTeX 论文（当前工程目录就是 `.`，入口文件 `{entry}`）。",
        "请充分利用 dsh-latex-studio 插件提供的原生工具链完成端到端排查与排版修复，不要跳过编译复核。",
        "",
    ]

    tpl = (audit or {}).get("template") if isinstance(audit, dict) else None
    if isinstance(tpl, dict) and tpl:
        col = "双栏" if tpl.get("columnType") == "double" else "单栏"
        lines.append(
            f"【当前模板识别】{tpl.get('name') or tpl.get('id') or '通用'}（{col}），"
            f"推荐表宽 `{tpl.get('defaultTableWidth', '\\\\linewidth')}`。"
        )
        for hit in tpl.get("forbiddenPackageHits") or []:
            lines.append(f"- 需移除的模板冲突宏包：{hit.get('message')}")
        lines.append("")

    if instruction.strip():
        lines.append(f"【用户本轮下达的实时任务指令（最高优先）】\n{instruction.strip()}\n")

    if defects:
        lines.append("【当前 R0 诊断基线（供快速定位）】")
        for d in defects[:10]:
            lines.append(f"- [{d.get('kind', 'issue')}] 第 {d.get('line')} 行：{d.get('message', '')}")
        lines.append("")

    lines.extend(
        [
            "【标准插件闭环执行要求】",
            f"1. 如需建立基线与状态跟踪，可先调用 `vto_start`（dir=`.`, entry=`{entry}`）或 `latex_build`（dir=`.`, entry=`{entry}`）确认当前报错与 Overfull 精确行号；",
            f"2. 修改 `{entry}` 时优先使用 `vto_fix`（dir=`.`, file=`{entry}`, apply=true），绝不新增 \\resizebox、\\tiny、\\scriptsize、裸 \\vspace 或滥用 \\newpage，绝不丢失任何 \\cite、\\label、\\ref、\\caption；",
            "3. 宽表溢出优先改用 `tabularx`（单栏用 \\linewidth，列数 >= 5 时配合 \\small、\\setlength{\\tabcolsep}{2pt}、@{} 与 >{\\raggedright\\arraybackslash}X 彻底杜绝 1–6pt 微溢出；双栏宽表升级为 \\begin{table*}[t] + tabularx{\\textwidth}）；超长公式用 `multline` / `align` 折行；",
            f"4. 每次修改后务必调用 `latex_build` 或 `vto_verify`（dir=`.`, entry=`{entry}`）真实复核，若日志仍残留哪怕 1pt 的 Overfull 或编译报错，请继续调用 `vto_fix` 精修直到 0 报错、0 Overfull；",
            "5. 全部清零收敛后，用 2–3 句简洁中文总结本轮调用了哪些工具、修复了哪些问题以及最终状态即可结束。",
        ]
    )
    return "\n".join(lines)


class _SessionRecord:
    def __init__(self, sample: str, instruction: str) -> None:
        self.sample = sample
        self.instruction = instruction
        self.running = True
        self.stop_requested = False
        self.started_at = time.time()
        self.proc: subprocess.Popen[str] | None = None
        self.trace: list[dict[str, Any]] = []
        self.subscribers: set[queue.Queue[dict[str, Any] | None]] = set()
        self.lock = threading.Lock()

    def publish(self, event: dict[str, Any]) -> None:
        event.setdefault("ts", round(time.time(), 3))
        event.setdefault("elapsedSec", round(max(0.0, time.time() - self.started_at), 1))
        with self.lock:
            if event.get("type") != "checkpoint":
                self.trace.append(event)
                if len(self.trace) > 100:
                    del self.trace[:-100]
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass

    def close_subscribers(self) -> None:
        with self.lock:
            self.running = False
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(None)
            except queue.Full:
                pass


class LiveDshSessionManager:
    """管理所有正在运行的实时 DSH 流式会话（每个 sample 同时至多 1 个活跃会话）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, _SessionRecord] = {}

    def status(self, sample: str) -> dict[str, Any]:
        with self._lock:
            rec = self._sessions.get(sample)
        if rec is None:
            return {"running": False, "elapsedSec": 0.0, "trace": []}
        with rec.lock:
            return {
                "running": rec.running,
                "elapsedSec": round(max(0.0, time.time() - rec.started_at), 1),
                "instruction": rec.instruction,
                "trace": list(rec.trace[-40:]),
            }

    def stop(self, sample: str) -> bool:
        with self._lock:
            rec = self._sessions.get(sample)
        if rec is None:
            return False
        with rec.lock:
            rec.stop_requested = True
            proc = rec.proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        rec.publish({"type": "assistant_text", "text": "已收到停止请求，正在中止 DSH 会话…"})
        return True

    def start(
        self,
        *,
        sample: str,
        work_dir: Path,
        entry: str,
        r0_tex: str,
        base_tex: str,
        defects: list[dict[str, Any]],
        audit: dict[str, Any] | None,
        instruction: str,
        sync_checkpoint: Callable[[str, str, list[dict[str, Any]]], dict[str, Any] | None],
    ) -> dict[str, Any]:
        dsh_info = fixer.probe_dsh_cli()
        if not dsh_info.get("available"):
            raise fixer.FixerError(f"本机 DSH CLI 不可用：{dsh_info.get('reason') or '请确认已安装 DeepSeek Harness'}。")

        with self._lock:
            existing = self._sessions.get(sample)
            if existing is not None and existing.running:
                return {"started": False, "alreadyRunning": True, "sample": sample}
            rec = _SessionRecord(sample, instruction)
            self._sessions[sample] = rec

        worker = threading.Thread(
            target=self._run_worker,
            kwargs={
                "rec": rec,
                "work_dir": work_dir,
                "entry": entry,
                "r0_tex": r0_tex,
                "base_tex": base_tex,
                "defects": defects,
                "audit": audit,
                "instruction": instruction,
                "dsh_info": dsh_info,
                "sync_checkpoint": sync_checkpoint,
            },
            daemon=True,
        )
        worker.start()
        return {
            "started": True,
            "alreadyRunning": False,
            "sample": sample,
            "profile": dsh_info.get("profile"),
            "pluginMounted": bool(dsh_info.get("pluginMounted")),
        }

    def subscribe(self, sample: str) -> Iterator[str]:
        """生成 SSE（text/event-stream）实时事件帧。"""
        with self._lock:
            rec = self._sessions.get(sample)
        if rec is None:
            yield f"data: {json.dumps({'type': 'idle', 'sample': sample}, ensure_ascii=False)}\n\n"
            return

        q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=256)
        with rec.lock:
            replay = list(rec.trace)
            still_running = rec.running
            if still_running:
                rec.subscribers.add(q)

        try:
            for item in replay:
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
            if not still_running:
                return
            while True:
                try:
                    ev = q.get(timeout=12.0)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    with rec.lock:
                        if not rec.running:
                            break
                    continue
                if ev is None:
                    break
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        finally:
            with rec.lock:
                rec.subscribers.discard(q)

    def _run_worker(
        self,
        *,
        rec: _SessionRecord,
        work_dir: Path,
        entry: str,
        r0_tex: str,
        base_tex: str,
        defects: list[dict[str, Any]],
        audit: dict[str, Any] | None,
        instruction: str,
        dsh_info: dict[str, Any],
        sync_checkpoint: Callable[[str, str, list[dict[str, Any]]], dict[str, Any] | None],
    ) -> None:
        cmd, env, _display = fixer._resolve_dsh_invocation()
        profile = str(dsh_info["profile"])
        entry_path = work_dir / entry
        prompt = _build_live_plugin_prompt(
            entry=entry,
            instruction=instruction,
            defects=defects,
            audit=audit,
        )

        rec.publish(
            {
                "type": "session_start",
                "sample": rec.sample,
                "profile": profile,
                "pluginMounted": bool(dsh_info.get("pluginMounted")),
                "instruction": instruction.strip(),
            }
        )

        last_tex = base_tex.replace("\r\n", "\n")
        last_checkpoint_tex = last_tex
        call_map: dict[str, str] = {}
        step_no = 0
        final_text = ""
        error_msg = ""
        live_events_for_round: list[dict[str, Any]] = []

        def _read_disk_tex() -> str:
            if not entry_path.is_file():
                return last_tex
            return entry_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")

        def _sync_source_if_changed(tool_name: str) -> bool:
            nonlocal last_tex
            cur = _read_disk_tex()
            if cur == last_tex:
                return False
            diff = scoring.make_unified_diff(last_tex, cur, fromfile="before", tofile=tool_name)
            guard_info: dict[str, Any] = {"ok": True, "lost": []}
            policy_info: dict[str, Any] = {"ok": True, "violations": []}
            try:
                chk = bridge_client.check_candidate(r0_tex, last_tex, cur)
                guard_info = chk.get("guard", guard_info)
                policy_info = chk.get("policy", policy_info)
            except Exception:
                pass
            last_tex = cur
            rec.publish(
                {
                    "type": "source_sync",
                    "tool": tool_name,
                    "tex": cur,
                    "diff": diff,
                    "guard": guard_info,
                    "policy": policy_info,
                }
            )
            return True

        def _emit_checkpoint(reason: str) -> dict[str, Any] | None:
            nonlocal last_checkpoint_tex
            cur = _read_disk_tex()
            new_state = sync_checkpoint(rec.sample, reason, list(live_events_for_round))
            if new_state is not None:
                last_checkpoint_tex = cur
                live_events_for_round.clear()
                rec.publish(
                    {
                        "type": "checkpoint",
                        "reason": reason,
                        "round": new_state.get("currentRound", 0),
                        "state": new_state,
                    }
                )
            return new_state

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
                cwd=str(work_dir),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            with rec.lock:
                rec.proc = proc

            assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
            try:
                proc.stdin.write(prompt)
                proc.stdin.close()
            except OSError:
                pass

            deadline = time.time() + 300.0
            for raw_line in proc.stdout:
                if rec.stop_requested:
                    break
                if time.time() > deadline:
                    proc.kill()
                    error_msg = "DSH 实时会话超过 300 秒上限，已自动停止。"
                    break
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
                    rec.publish({"type": "step", "step": step_no})
                elif etype == "thinking":
                    thought = _short_text(ev.get("text", ""), 200)
                    if thought:
                        rec.publish({"type": "thinking", "step": step_no, "text": thought})
                elif etype == "text":
                    txt = _short_text(ev.get("text", ""), 260)
                    if txt:
                        rec.publish({"type": "assistant_text", "step": step_no, "text": txt})
                elif etype == "tool_call":
                    call_id = str(ev.get("callId") or f"call_{step_no}_{len(call_map)}")
                    tool_name = str(ev.get("tool") or "tool")
                    call_map[call_id] = tool_name
                    summary = _summarize_tool_input(tool_name, ev.get("input"))
                    rec.publish(
                        {
                            "type": "tool_call",
                            "callId": call_id,
                            "step": step_no,
                            "tool": tool_name,
                            "isPluginTool": tool_name in PLUGIN_TOOLS,
                            "summary": summary,
                        }
                    )
                elif etype == "tool_result":
                    call_id = str(ev.get("callId") or "")
                    tool_name = call_map.get(call_id, str(ev.get("tool") or "tool"))
                    status = str(ev.get("status") or "completed")
                    raw_res = ev.get("result")
                    res_text = raw_res if isinstance(raw_res, str) else json.dumps(raw_res, ensure_ascii=False)
                    blocked = _is_blocked_tool_result(tool_name, status, res_text)
                    short_res = _short_text(res_text, 200)
                    rec.publish(
                        {
                            "type": "tool_result",
                            "callId": call_id,
                            "step": step_no,
                            "tool": tool_name,
                            "isPluginTool": tool_name in PLUGIN_TOOLS,
                            "status": status,
                            "blocked": blocked,
                            "summary": short_res,
                        }
                    )
                    if blocked:
                        live_events_for_round.append(
                            {
                                "type": "blocked",
                                "attempt": len(live_events_for_round) + 1,
                                "name": f"DSH 调用 {tool_name} 被拦截",
                                "source": "dsh_live",
                                "reasons": [{"kind": "policy", "id": tool_name, "line": None, "message": short_res}],
                            }
                        )

                    # 1. 源码变动立即实时同步到前端左侧编辑器
                    changed = _sync_source_if_changed(tool_name)
                    # 2. 插件完成一次编译/复核且相对上一检查点有新源码变动时，立即归档并推送新检查点刷新页图与分数！
                    if tool_name in COMPILE_LIKE_TOOLS and _read_disk_tex() != last_checkpoint_tex:
                        _emit_checkpoint(f"DSH · {tool_name}")
                    elif changed and tool_name in EDIT_LIKE_TOOLS:
                        live_events_for_round.append(
                            {
                                "type": "tool_edit",
                                "tool": tool_name,
                                "step": step_no,
                            }
                        )
                elif etype == "final":
                    final_text = str(ev.get("text") or "").strip()
                    reason = ev.get("reason") or {}
                    if reason.get("kind") == "error":
                        err_obj = reason.get("error") or {}
                        error_msg = str(err_obj.get("message") or "DSH 执行出错")

            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()

            # 结束前同步最终源码与检查点，确保磁盘状态与前端校样台 100% 一致
            _sync_source_if_changed("final")
            final_state = None
            if not rec.stop_requested and _read_disk_tex() != last_checkpoint_tex:
                final_state = _emit_checkpoint("DSH 实时闭环收敛")

            if error_msg:
                rec.publish({"type": "error", "message": error_msg})
                rec.publish({"type": "session_end", "ok": False, "summary": error_msg, "state": final_state})
            elif rec.stop_requested:
                rec.publish({"type": "session_end", "ok": False, "stopped": True, "summary": "已按用户要求中止 DSH 实时闭环。", "state": final_state})
            else:
                rec.publish(
                    {
                        "type": "session_end",
                        "ok": True,
                        "steps": step_no,
                        "summary": _short_text(final_text or "DSH 实时排版闭环已完成。", 280),
                        "state": final_state,
                    }
                )
        except Exception as exc:
            rec.publish({"type": "error", "message": f"DSH 实时会话异常：{exc}"})
            rec.publish({"type": "session_end", "ok": False, "summary": str(exc)})
        finally:
            rec.close_subscribers()


def _dir_snapshot_fingerprint(project_dir: Path, entry: str) -> dict[str, Any]:
    """计算外部挂载目录的轻量指纹：入口 .tex、.latex-studio/state.json 与最新 PDF/页图时间戳。"""
    entry_path = project_dir / entry
    tex_hash = ""
    tex_mtime = 0
    if entry_path.is_file():
        try:
            raw = entry_path.read_bytes()
            tex_hash = hashlib.sha256(raw).hexdigest()
            tex_mtime = entry_path.stat().st_mtime_ns
        except OSError:
            pass

    studio_dir = project_dir / ".latex-studio"
    state_mtime = 0
    studio_meta: dict[str, Any] | None = None
    state_json = studio_dir / "state.json"
    if state_json.is_file():
        try:
            state_mtime = state_json.stat().st_mtime_ns
            raw_state = json.loads(state_json.read_text(encoding="utf-8", errors="replace"))
            ledger = raw_state.get("ledger") or []
            open_defects = sum(1 for item in ledger if isinstance(item, dict) and item.get("status") != "fixed")
            studio_meta = {
                "round": raw_state.get("round"),
                "template": raw_state.get("template"),
                "ledgerTotal": len(ledger),
                "ledgerOpen": open_defects,
            }
        except Exception:
            pass

    pdf_mtime = 0
    for pdf_cand in (studio_dir / "build", project_dir):
        if pdf_cand.is_dir():
            for p in pdf_cand.glob("*.pdf"):
                try:
                    pdf_mtime = max(pdf_mtime, p.stat().st_mtime_ns)
                except OSError:
                    pass

    return {
        "texHash": tex_hash,
        "texMtime": tex_mtime,
        "stateMtime": state_mtime,
        "pdfMtime": pdf_mtime,
        "studioMeta": studio_meta,
    }


def watch_linked_directory_sse(
    *,
    sample: str,
    linked_dir: Path,
    entry: str,
    r0_tex: str,
    initial_tex: str,
    sync_checkpoint: Callable[[str, str, list[dict[str, Any]]], dict[str, Any] | None],
    is_live_running: Callable[[str], bool],
) -> Iterator[str]:
    """方式 B：SSE 实时监听外部本地工程目录（联动 DSH Desktop 或外部终端 CLI）。"""
    last_fp = _dir_snapshot_fingerprint(linked_dir, entry)
    last_tex = initial_tex.replace("\r\n", "\n")
    pending_compile_since: float | None = None

    yield f"data: {json.dumps({'type': 'watch_ready', 'sample': sample, 'dir': str(linked_dir), 'entry': entry, 'studioMeta': last_fp.get('studioMeta')}, ensure_ascii=False)}\n\n"

    last_ping = time.time()
    while True:
        time.sleep(1.0)
        now = time.time()

        # 若当前正由方式 A 的实时 DSH 驱动，则避免重复并发触发同步
        if is_live_running(sample):
            if now - last_ping >= 12.0:
                last_ping = now
                yield ": keepalive\n\n"
            continue

        cur_fp = _dir_snapshot_fingerprint(linked_dir, entry)
        entry_path = linked_dir / entry
        tex_changed = bool(cur_fp["texHash"] and cur_fp["texHash"] != last_fp["texHash"])
        artifact_changed = (
            cur_fp["pdfMtime"] != last_fp["pdfMtime"]
            or cur_fp["stateMtime"] != last_fp["stateMtime"]
        )

        if tex_changed and entry_path.is_file():
            try:
                cur_tex = entry_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
            except OSError:
                cur_tex = last_tex
            if cur_tex != last_tex:
                diff = scoring.make_unified_diff(last_tex, cur_tex, fromfile="prev", tofile="external_dsh")
                guard_info: dict[str, Any] = {"ok": True, "lost": []}
                policy_info: dict[str, Any] = {"ok": True, "violations": []}
                try:
                    chk = bridge_client.check_candidate(r0_tex, last_tex, cur_tex)
                    guard_info = chk.get("guard", guard_info)
                    policy_info = chk.get("policy", policy_info)
                except Exception:
                    pass
                last_tex = cur_tex
                pending_compile_since = now
                ev = {
                    "type": "source_sync",
                    "tool": "external_watch",
                    "tex": cur_tex,
                    "diff": diff,
                    "guard": guard_info,
                    "policy": policy_info,
                    "studioMeta": cur_fp.get("studioMeta"),
                    "ts": round(now, 3),
                }
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

        if cur_fp["studioMeta"] != last_fp.get("studioMeta") and cur_fp["studioMeta"] is not None:
            meta_ev = {"type": "watch_meta", "studioMeta": cur_fp["studioMeta"], "ts": round(now, 3)}
            yield f"data: {json.dumps(meta_ev, ensure_ascii=False)}\n\n"

        last_fp = cur_fp

        # 当外部 DSH 产出新 PDF/台账，或 .tex 修改稳定超过 1.5s 时，自动同步新检查点刷新页图与分数！
        should_sync = artifact_changed or (pending_compile_since is not None and (now - pending_compile_since) >= 1.5)
        if should_sync:
            pending_compile_since = None
            reason = "外部 DSH 同步更新"
            try:
                new_state = sync_checkpoint(sample, reason, [])
            except Exception as exc:
                err_ev = {"type": "error", "message": f"外部目录同步编译失败：{exc}", "ts": round(time.time(), 3)}
                yield f"data: {json.dumps(err_ev, ensure_ascii=False)}\n\n"
                continue
            if new_state is not None:
                cp_ev = {
                    "type": "checkpoint",
                    "reason": reason,
                    "round": new_state.get("currentRound", 0),
                    "state": new_state,
                    "studioMeta": cur_fp.get("studioMeta"),
                    "ts": round(time.time(), 3),
                }
                yield f"data: {json.dumps(cp_ev, ensure_ascii=False)}\n\n"
            last_ping = time.time()
            continue

        if now - last_ping >= 12.0:
            last_ping = now
            yield ": keepalive\n\n"


live_manager = LiveDshSessionManager()
