"""实时 DSH 原生多轮对话流引擎与外部本地目录监听引擎（零额外依赖）。

核心能力：
1. LiveDshSessionManager：
   - 直接复用本机挂载了 `dsh-latex-studio` 插件的 `dsh --profile headless`，
     通过 `--session-id <id>` 实现真正有上下文记忆的多轮连续对话；
   - 完整保留 DSH 回复正文（不截断）与可折叠思考/工具明细；
   - 严格区分真正的安全门禁拦截（Guard 内容丢失 / Policy 5 类伪修复）与普通工具参数重试，
     绝不误报红色安全拦截；
   - 每当 DSH 改写源码或完成编译复核，实时通过 SSE 广播 `source_sync` 与 `checkpoint`，
     驱动前端左栏源码与中栏 PDF 校样台同步刷新。
2. watch_linked_directory_sse：
   - 实时监听已挂载的本机外部论文目录（联动 DSH Desktop / 终端 CLI）。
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

# 仅当工具输出明确命中以下安全门禁关键字时，才判定为「安全门禁红牌拦截」
_REAL_GATE_KEYWORDS = (
    "resizebox",
    "tiny-font",
    "scriptsize-font",
    "bare-vspace",
    "newpage-abuse",
    "伪修复",
    "受保护",
    "content-loss",
    "内容保全",
    "禁止编辑该段",
    "密钥",
    "secret",
)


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


def _classify_tool_result(tool: str, status: str, result_text: str) -> tuple[bool, bool]:
    """区分 (is_gate_blocked, is_tool_retry)。

    - is_gate_blocked=True：真正触发了 Guard 内容保全或 Policy 反伪修复红线；
    - is_tool_retry=True：普通参数格式校验或临时执行重试（绝不误标成安全门禁红牌）。
    """
    low = result_text.lower()
    if tool == "vto_fix" and any(k in low or k in result_text for k in _REAL_GATE_KEYWORDS):
        if "拒绝" in result_text or "拦截" in result_text or "不会写入" in result_text or "violation" in low:
            return True, False
    if status and status not in ("completed", "ok", "success"):
        return False, True
    if tool == "vto_fix" and ("修复被拒绝" in result_text or "不会写入" in result_text):
        # 例如缺少 find/replace 参数：属于普通工具参数重试，不是安全门禁拦截
        return False, True
    return False, False


def _build_first_turn_prompt(
    entry: str,
    user_message: str,
    defects: list[dict[str, Any]] | None = None,
    audit: dict[str, Any] | None = None,
) -> str:
    """首轮对话注入当前论文工作区上下文；后续续聊直接发送用户原话（由 DSH session 记忆上下文）。"""
    lines: list[str] = [
        f"当前工作区目录为 `.`，主入口 LaTeX 文件为 `{entry}`。你可以直接调用 dsh-latex-studio 插件工具（`latex_build`、`latex_lint`、`bib_tool`、`vto_start`、`vto_inspect`、`vto_fix`、`vto_verify` 等）查看、修改并编译这篇论文。",
    ]

    tpl = (audit or {}).get("template") if isinstance(audit, dict) else None
    if isinstance(tpl, dict) and tpl:
        col = "双栏" if tpl.get("columnType") == "double" else "单栏"
        lines.append(
            f"当前文档类：{tpl.get('documentClass') or tpl.get('id') or 'article'}（{col}，推荐表宽 `{tpl.get('defaultTableWidth', '\\\\linewidth')}`）。"
        )

    if defects:
        brief = "；".join(f"第 {d.get('line')} 行 {d.get('message', '')}" for d in defects[:6])
        lines.append(f"最近一次编译诊断：{brief}。")

    lines.extend(
        [
            "硬性约束：修改论文时严禁新增 \\resizebox、\\tiny、\\scriptsize、裸 \\vspace 或滥用 \\newpage；严禁删除任何已有的 \\cite、\\label、\\ref、\\caption；若修改了源码请务必调用 `latex_build` 或 `vto_verify` 验证零报错与零溢出后再用清晰的简体中文回复用户。",
            "",
            f"用户请求：{user_message.strip()}",
        ]
    )
    return "\n".join(lines)


class _ChatChannel:
    """按项目 sample 维护持久化多轮对话历史、当前 DSH sessionId 与实时 SSE 广播。"""

    def __init__(self, sample: str, chat_file: Path) -> None:
        self.sample = sample
        self.chat_file = chat_file
        self.session_id: str | None = None
        self.messages: list[dict[str, Any]] = []
        self.running = False
        self.stop_requested = False
        self.started_at = 0.0
        self.proc: subprocess.Popen[str] | None = None
        self.active_trace: list[dict[str, Any]] = []
        self.active_text_chunks: list[str] = []
        self.subscribers: set[queue.Queue[dict[str, Any] | None]] = set()
        self.lock = threading.Lock()
        self._load_disk()

    def _load_disk(self) -> None:
        if not self.chat_file.is_file():
            return
        try:
            data = json.loads(self.chat_file.read_text(encoding="utf-8"))
            self.session_id = data.get("sessionId")
            msgs = data.get("messages")
            if isinstance(msgs, list):
                self.messages = msgs
        except Exception:
            pass

    def save_disk(self) -> None:
        try:
            self.chat_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.chat_file.with_suffix(".json.tmp")
            payload = {
                "sample": self.sample,
                "sessionId": self.session_id,
                "messages": self.messages[-60:],
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.chat_file)
        except OSError:
            pass

    def reset(self) -> None:
        with self.lock:
            self.session_id = None
            self.messages = []
            self.active_trace = []
            self.active_text_chunks = []
        self.save_disk()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "sample": self.sample,
                "sessionId": self.session_id,
                "running": self.running,
                "elapsedSec": round(max(0.0, time.time() - self.started_at), 1) if self.running else 0.0,
                "messages": list(self.messages),
                "activeTrace": list(self.active_trace[-50:]),
                "activeText": "".join(self.active_text_chunks),
            }

    def publish(self, event: dict[str, Any]) -> None:
        event.setdefault("ts", round(time.time(), 3))
        if self.started_at:
            event.setdefault("elapsedSec", round(max(0.0, time.time() - self.started_at), 1))
        with self.lock:
            etype = event.get("type")
            if etype in ("thinking", "tool_call", "tool_result", "source_sync", "error"):
                self.active_trace.append(event)
                if len(self.active_trace) > 100:
                    del self.active_trace[:-100]
            elif etype == "text_delta" and event.get("text"):
                self.active_text_chunks.append(str(event["text"]))
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass

    def close_turn_subscribers(self) -> None:
        with self.lock:
            self.running = False
            subs = list(self.subscribers)
        for q in subs:
            try:
                q.put_nowait(None)
            except queue.Full:
                pass


class LiveDshSessionManager:
    """管理全部项目的原生多轮 DSH 对话通道。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._channels: dict[str, _ChatChannel] = {}

    def _get_channel(self, sample: str, runs_dir: Path) -> _ChatChannel:
        with self._lock:
            ch = self._channels.get(sample)
            if ch is None:
                ch = _ChatChannel(sample, runs_dir / sample / "chat.json")
                self._channels[sample] = ch
            return ch

    def history(self, sample: str, runs_dir: Path) -> dict[str, Any]:
        return self._get_channel(sample, runs_dir).snapshot()

    def status(self, sample: str, runs_dir: Path | None = None) -> dict[str, Any]:
        with self._lock:
            ch = self._channels.get(sample)
        if ch is None:
            if runs_dir is not None:
                return self._get_channel(sample, runs_dir).snapshot()
            return {"running": False, "elapsedSec": 0.0, "messages": [], "activeTrace": [], "sessionId": None}
        return ch.snapshot()

    def reset(self, sample: str, runs_dir: Path) -> dict[str, Any]:
        ch = self._get_channel(sample, runs_dir)
        self.stop(sample)
        ch.reset()
        return ch.snapshot()

    def stop(self, sample: str) -> bool:
        with self._lock:
            ch = self._channels.get(sample)
        if ch is None:
            return False
        with ch.lock:
            if not ch.running:
                return False
            ch.stop_requested = True
            proc = ch.proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
        return True

    def send_message(
        self,
        *,
        sample: str,
        runs_dir: Path,
        work_dir: Path,
        entry: str,
        r0_tex: str,
        base_tex: str,
        defects: list[dict[str, Any]],
        audit: dict[str, Any] | None,
        message: str,
        sync_checkpoint: Callable[[str, str, list[dict[str, Any]]], dict[str, Any] | None],
    ) -> dict[str, Any]:
        dsh_info = fixer.probe_dsh_cli()
        if not dsh_info.get("available"):
            raise fixer.FixerError(f"本机 DSH CLI 不可用：{dsh_info.get('reason') or '请确认已安装 DeepSeek Harness'}。")

        user_text = str(message or "").strip()
        if not user_text:
            user_text = "请排查当前论文的所有编译错误与版面溢出问题，规范修复并验证收敛至零报错、零溢出。"

        ch = self._get_channel(sample, runs_dir)
        with ch.lock:
            if ch.running:
                return {"started": False, "alreadyRunning": True, "sample": sample, "chat": ch.snapshot()}
            ch.running = True
            ch.stop_requested = False
            ch.started_at = time.time()
            ch.active_trace = []
            ch.active_text_chunks = []
            resume_sid = ch.session_id
            user_msg = {
                "id": f"u_{int(time.time() * 1000)}",
                "role": "user",
                "content": user_text,
                "ts": round(time.time(), 3),
            }
            ch.messages.append(user_msg)
        ch.save_disk()

        worker = threading.Thread(
            target=self._run_turn_worker,
            kwargs={
                "ch": ch,
                "work_dir": work_dir,
                "entry": entry,
                "r0_tex": r0_tex,
                "base_tex": base_tex,
                "defects": defects,
                "audit": audit,
                "user_text": user_text,
                "resume_sid": resume_sid,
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
            "resumed": bool(resume_sid),
            "chat": ch.snapshot(),
        }

    def subscribe(self, sample: str, runs_dir: Path) -> Iterator[str]:
        """SSE 实时订阅当前对话轮次的流式输出、工具调用、源码同步与页图检查点。"""
        ch = self._get_channel(sample, runs_dir)
        q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=256)
        with ch.lock:
            replay_trace = list(ch.active_trace)
            replay_text = "".join(ch.active_text_chunks)
            still_running = ch.running
            if still_running:
                ch.subscribers.add(q)

        try:
            for item in replay_trace:
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
            if replay_text:
                yield f"data: {json.dumps({'type': 'text_delta', 'text': replay_text}, ensure_ascii=False)}\n\n"
            if not still_running:
                yield f"data: {json.dumps({'type': 'idle', 'chat': ch.snapshot()}, ensure_ascii=False)}\n\n"
                return
            while True:
                try:
                    ev = q.get(timeout=12.0)
                except queue.Empty:
                    yield ": keepalive\n\n"
                    with ch.lock:
                        if not ch.running:
                            break
                    continue
                if ev is None:
                    break
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        finally:
            with ch.lock:
                ch.subscribers.discard(q)

    def _run_turn_worker(
        self,
        *,
        ch: _ChatChannel,
        work_dir: Path,
        entry: str,
        r0_tex: str,
        base_tex: str,
        defects: list[dict[str, Any]],
        audit: dict[str, Any] | None,
        user_text: str,
        resume_sid: str | None,
        dsh_info: dict[str, Any],
        sync_checkpoint: Callable[[str, str, list[dict[str, Any]]], dict[str, Any] | None],
    ) -> None:
        cmd, env, _display = fixer._resolve_dsh_invocation()
        profile = str(dsh_info["profile"])
        entry_path = work_dir / entry

        # 续聊直接发用户原话，首轮注入工作区入口与硬红线上下文
        prompt = (
            user_text
            if resume_sid
            else _build_first_turn_prompt(entry=entry, user_message=user_text, defects=defects, audit=audit)
        )

        ch.publish(
            {
                "type": "turn_start",
                "sample": ch.sample,
                "resumed": bool(resume_sid),
                "sessionId": resume_sid,
            }
        )

        last_tex = base_tex.replace("\r\n", "\n")
        last_checkpoint_tex = last_tex
        call_map: dict[str, str] = {}
        step_no = 0
        final_text = ""
        accumulated_text: list[str] = []
        error_msg = ""
        gate_events_for_round: list[dict[str, Any]] = []
        used_resume = bool(resume_sid)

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
            ch.publish(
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
            new_state = sync_checkpoint(ch.sample, reason, list(gate_events_for_round))
            if new_state is not None:
                last_checkpoint_tex = cur
                gate_events_for_round.clear()
                ch.publish(
                    {
                        "type": "checkpoint",
                        "reason": reason,
                        "round": new_state.get("currentRound", 0),
                        "state": new_state,
                    }
                )
            return new_state

        def _spawn_dsh(sid: str | None, text_prompt: str) -> subprocess.Popen[str]:
            full_cmd = [
                *cmd,
                "--profile",
                profile,
                "--permission-mode",
                "workspace-write",
                "--approval-policy",
                "never",
                "--json",
            ]
            if sid:
                full_cmd.extend(["--session-id", sid])
            full_cmd.append("-")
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
            with ch.lock:
                ch.proc = proc
            assert proc.stdin is not None
            try:
                proc.stdin.write(text_prompt)
                proc.stdin.close()
            except OSError:
                pass
            return proc

        try:
            proc = _spawn_dsh(resume_sid, prompt)

            def _consume_proc(p: subprocess.Popen[str]) -> tuple[int, str]:
                nonlocal step_no, final_text, error_msg
                assert p.stdout is not None and p.stderr is not None
                deadline = time.time() + 300.0
                for raw_line in p.stdout:
                    if ch.stop_requested:
                        break
                    if time.time() > deadline:
                        p.kill()
                        error_msg = "DSH 对话超过 300 秒上限，已自动中止。"
                        break
                    line = raw_line.strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        ev = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    etype = ev.get("type")
                    if etype == "session" and ev.get("sessionId"):
                        with ch.lock:
                            ch.session_id = str(ev["sessionId"])
                        ch.save_disk()
                    elif etype == "status" and ev.get("phase") == "step_start":
                        step_no = int(ev.get("step") or (step_no + 1))
                    elif etype == "thinking":
                        thought = _short_text(ev.get("text", ""), 260)
                        if thought:
                            ch.publish({"type": "thinking", "step": step_no, "text": thought})
                    elif etype == "text":
                        txt = str(ev.get("text") or "")
                        if txt.strip():
                            accumulated_text.append(txt)
                            ch.publish({"type": "text_delta", "step": step_no, "text": txt})
                    elif etype == "tool_call":
                        call_id = str(ev.get("callId") or f"call_{step_no}_{len(call_map)}")
                        tool_name = str(ev.get("tool") or "tool")
                        call_map[call_id] = tool_name
                        summary = _summarize_tool_input(tool_name, ev.get("input"))
                        ch.publish(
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
                        gate_blocked, tool_retry = _classify_tool_result(tool_name, status, res_text)
                        short_res = _short_text(res_text, 220)
                        ch.publish(
                            {
                                "type": "tool_result",
                                "callId": call_id,
                                "step": step_no,
                                "tool": tool_name,
                                "isPluginTool": tool_name in PLUGIN_TOOLS,
                                "status": status,
                                "gateBlocked": gate_blocked,
                                "toolRetry": tool_retry,
                                "summary": short_res,
                            }
                        )
                        if gate_blocked:
                            gate_events_for_round.append(
                                {
                                    "type": "blocked",
                                    "attempt": len(gate_events_for_round) + 1,
                                    "name": f"安全门禁拦截（{tool_name}）",
                                    "source": "dsh_live",
                                    "reasons": [{"kind": "policy", "id": tool_name, "line": None, "message": short_res}],
                                }
                            )

                        _sync_source_if_changed(tool_name)
                        if tool_name in COMPILE_LIKE_TOOLS and _read_disk_tex() != last_checkpoint_tex:
                            _emit_checkpoint(f"DSH · {tool_name}")
                    elif etype == "final":
                        final_text = str(ev.get("text") or "").strip()
                        reason = ev.get("reason") or {}
                        if reason.get("kind") == "error":
                            err_obj = reason.get("error") or {}
                            error_msg = str(err_obj.get("message") or "DSH 执行出错")

                try:
                    rc = p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    rc = -1
                return rc, (p.stderr.read() or "").strip()

            rc, stderr_text = _consume_proc(proc)
            # 若旧 sessionId 已失效，自动无缝降级为新会话重发一次，绝不让用户卡死
            if used_resume and rc != 0 and not final_text and not accumulated_text and not ch.stop_requested:
                with ch.lock:
                    ch.session_id = None
                error_msg = ""
                fresh_prompt = _build_first_turn_prompt(entry=entry, user_message=user_text, defects=defects, audit=audit)
                proc = _spawn_dsh(None, fresh_prompt)
                rc, stderr_text = _consume_proc(proc)

            _sync_source_if_changed("final")
            final_state = None
            if not ch.stop_requested and _read_disk_tex() != last_checkpoint_tex:
                final_state = _emit_checkpoint("DSH 修订完成")

            if not error_msg and rc != 0 and not ch.stop_requested and not final_text and not accumulated_text:
                error_msg = stderr_text[:280] or f"DSH 进程异常退出（code={rc}）"

            full_reply = final_text or "\n\n".join(t.strip() for t in accumulated_text if t.strip())
            if ch.stop_requested and not full_reply:
                full_reply = "已按要求中止本轮回复。"
            elif error_msg and not full_reply:
                full_reply = f"执行遇到错误：{error_msg}"
            elif not full_reply:
                full_reply = "已完成本轮处理。"

            elapsed_sec = round(max(0.0, time.time() - ch.started_at), 1)
            with ch.lock:
                trace_snapshot = list(ch.active_trace)
                assistant_msg = {
                    "id": f"a_{int(time.time() * 1000)}",
                    "role": "assistant",
                    "content": full_reply,
                    "ok": not bool(error_msg) and not ch.stop_requested,
                    "stopped": bool(ch.stop_requested),
                    "error": error_msg or None,
                    "steps": step_no,
                    "elapsedSec": elapsed_sec,
                    "trace": trace_snapshot,
                    "ts": round(time.time(), 3),
                }
                ch.messages.append(assistant_msg)
                ch.active_trace = []
                ch.active_text_chunks = []
            ch.save_disk()

            if error_msg:
                ch.publish({"type": "error", "message": error_msg})
            ch.publish(
                {
                    "type": "session_end",
                    "ok": not bool(error_msg) and not ch.stop_requested,
                    "stopped": bool(ch.stop_requested),
                    "message": assistant_msg,
                    "chat": ch.snapshot(),
                    "state": final_state,
                }
            )
        except Exception as exc:
            err = f"DSH 对话会话异常：{exc}"
            with ch.lock:
                assistant_msg = {
                    "id": f"a_{int(time.time() * 1000)}",
                    "role": "assistant",
                    "content": err,
                    "ok": False,
                    "error": err,
                    "steps": step_no,
                    "elapsedSec": round(max(0.0, time.time() - ch.started_at), 1),
                    "trace": list(ch.active_trace),
                    "ts": round(time.time(), 3),
                }
                ch.messages.append(assistant_msg)
                ch.active_trace = []
                ch.active_text_chunks = []
            ch.save_disk()
            ch.publish({"type": "error", "message": err})
            ch.publish({"type": "session_end", "ok": False, "message": assistant_msg, "chat": ch.snapshot()})
        finally:
            ch.close_turn_subscribers()


def _dir_snapshot_fingerprint(project_dir: Path, entry: str) -> dict[str, Any]:
    """计算外部挂载目录的轻量指纹：入口 .tex、.latex-studio/state.json 与最新 PDF 时间戳。"""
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

        should_sync = artifact_changed or (pending_compile_since is not None and (now - pending_compile_since) >= 1.5)
        if should_sync:
            pending_compile_since = None
            reason = "外部目录同步"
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
