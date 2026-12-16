"""LaTeX Studio 可视化工作台后端（FastAPI，WS-1）。

提供 5 个核心操作接口（samples / state / compile / fix / rollback）以及 1 个只读环境体检接口（doctor），
并托管 workbench/web 零构建前端静态页面。
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

WORKBENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORKBENCH_DIR.parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

import bridge_client  # noqa: E402
import fixer  # noqa: E402
import scoring  # noqa: E402

DEMOS_DIR = REPO_ROOT / "demos"
RUNS_DIR = WORKBENCH_DIR / "runs"
WEB_DIR = WORKBENCH_DIR / "web"
FIXTURES_DIR = WORKBENCH_DIR / "fixtures"

RUNS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="dsh-latex-studio Visual Workbench", version="0.5.0")


class SampleRequest(BaseModel):
    sample: str


class FixRequest(BaseModel):
    sample: str
    mode: str = "preset"


class RollbackRequest(BaseModel):
    sample: str
    round: int


def _safe_sample_dir(sample: str) -> Path:
    """校验样例 ID 仅包含安全字符且存在于 demos/ 中。"""
    if not sample or any(ch in sample for ch in ("/", "\\", "..")) or not all(
        ch.isalnum() or ch in ("_", "-") for ch in sample
    ):
        raise HTTPException(status_code=400, detail="非法的样例编号。")
    target = DEMOS_DIR / sample
    if not target.is_dir() or not (target / "meta.json").is_file():
        raise HTTPException(status_code=404, detail=f"找不到样例：{sample}")
    return target


def _load_meta(sample_dir: Path) -> dict[str, Any]:
    return json.loads((sample_dir / "meta.json").read_text(encoding="utf-8"))


def _run_dir(sample: str) -> Path:
    return RUNS_DIR / sample


def _state_file(sample: str) -> Path:
    return _run_dir(sample) / "state.json"


def _save_state(sample: str, state: dict[str, Any]) -> None:
    path = _state_file(sample)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _load_state(sample: str) -> dict[str, Any] | None:
    path = _state_file(sample)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _copy_round_pages(sample: str, round_no: int, src_pages: list[str]) -> list[str]:
    """将渲染出的 PNG 归档到 runs/<sample>/rounds/r<N>/ 并返回静态访问 URL。"""
    dest_dir = _run_dir(sample) / "rounds" / f"r{round_no}"
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    urls: list[str] = []
    for idx, src in enumerate(src_pages, start=1):
        src_path = Path(src)
        if not src_path.is_file():
            continue
        dst_name = f"page-{idx:03d}.png"
        shutil.copy2(src_path, dest_dir / dst_name)
        urls.append(f"/files/{sample}/rounds/r{round_no}/{dst_name}")
    return urls


def _empty_state(sample: str, sample_dir: Path) -> dict[str, Any]:
    meta = _load_meta(sample_dir)
    entry = meta.get("entry", "main.tex")
    entry_path = sample_dir / entry
    source_tex = entry_path.read_text(encoding="utf-8") if entry_path.is_file() else ""
    return {
        "sample": sample,
        "name": meta.get("name", sample),
        "description": meta.get("description", ""),
        "entry": entry,
        "pageBudget": meta.get("pageBudget"),
        "sourceTex": source_tex,
        "currentRound": -1,
        "rounds": [],
    }


@app.exception_handler(HTTPException)
async def http_exception_handler(_request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.get("/api/samples")
def api_samples() -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    if not DEMOS_DIR.is_dir():
        return samples
    for child in sorted(DEMOS_DIR.iterdir(), key=lambda p: p.name):
        meta_path = child / "meta.json"
        if child.is_dir() and meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            samples.append(
                {
                    "id": meta.get("id", child.name),
                    "name": meta.get("name", child.name),
                    "description": meta.get("description", ""),
                    "pageBudget": meta.get("pageBudget"),
                }
            )
    return samples


@app.get("/api/doctor")
def api_doctor() -> dict[str, Any]:
    try:
        return bridge_client.probe_doctor()
    except bridge_client.BridgeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/state")
def api_state(sample: str = Query(default="wide_table")) -> dict[str, Any]:
    sample_dir = _safe_sample_dir(sample)
    saved = _load_state(sample)
    if saved is not None:
        return saved
    return _empty_state(sample, sample_dir)


@app.post("/api/compile")
def api_compile(req: SampleRequest) -> dict[str, Any]:
    sample_dir = _safe_sample_dir(req.sample)
    meta = _load_meta(sample_dir)
    entry = meta.get("entry", "main.tex")
    page_budget = meta.get("pageBudget")

    run_root = _run_dir(req.sample)
    if run_root.exists():
        shutil.rmtree(run_root)
    work_dir = run_root / "work"
    shutil.copytree(sample_dir, work_dir, ignore=shutil.ignore_patterns("presets", ".latex-studio"))

    entry_path = work_dir / entry
    r0_tex = entry_path.read_text(encoding="utf-8")

    try:
        compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=True)
        check_res = bridge_client.check_candidate(r0_tex, r0_tex, r0_tex)
    except bridge_client.BridgeError as exc:
        raise HTTPException(status_code=500, detail=f"编译调用失败：{exc}") from exc

    guard = check_res.get("guard", {"ok": True, "lost": []})
    policy = check_res.get("policy", {"ok": True, "violations": []})
    score = scoring.compute_score(compile_res, guard, policy, page_budget)
    defects = scoring.extract_defects(compile_res)
    page_urls = _copy_round_pages(req.sample, 0, compile_res.get("pages", []))

    r0 = {
        "round": 0,
        "label": "R0 原稿",
        "tex": r0_tex,
        "diff": "",
        "compile": {
            "ok": compile_res.get("ok", False),
            "engine": compile_res.get("engine"),
            "via": compile_res.get("via"),
            "durationMs": compile_res.get("durationMs"),
            "renderBackend": compile_res.get("renderBackend"),
            "pageCount": compile_res.get("pageCount", 0),
            "errors": compile_res.get("errors", []),
            "overfull": compile_res.get("overfull", []),
            "missingCitations": compile_res.get("missingCitations", []),
        },
        "defects": defects,
        "pages": page_urls,
        "score": score,
        "guard": guard,
        "policy": policy,
        "events": [],
    }
    state = {
        "sample": req.sample,
        "name": meta.get("name", req.sample),
        "description": meta.get("description", ""),
        "entry": entry,
        "pageBudget": page_budget,
        "sourceTex": r0_tex,
        "currentRound": 0,
        "rounds": [r0],
    }
    _save_state(req.sample, state)
    return state


@app.post("/api/fix")
def api_fix(req: FixRequest) -> dict[str, Any]:
    sample_dir = _safe_sample_dir(req.sample)
    state = _load_state(req.sample)
    if state is None or not state.get("rounds"):
        raise HTTPException(status_code=400, detail="请先点击「编译」建立 R0 基线，再执行修复。")

    rounds: list[dict[str, Any]] = state["rounds"]
    r0_tex: str = rounds[0]["tex"]
    prev_round = rounds[-1]
    prev_tex: str = prev_round["tex"]
    next_round_no = len(rounds)
    entry = state.get("entry", "main.tex")
    page_budget = state.get("pageBudget")
    work_dir = _run_dir(req.sample) / "work"
    entry_path = work_dir / entry

    events: list[dict[str, Any]] = []
    last_feedback: str | None = None
    max_attempts = 3

    for attempt in range(1, max_attempts + 1):
        try:
            proposal = fixer.propose_fix(
                sample_dir=sample_dir,
                round_no=next_round_no,
                attempt=attempt,
                tex=prev_tex,
                defects=prev_round.get("defects") or scoring.extract_defects(prev_round["compile"]),
                mode=req.mode,
                feedback=last_feedback,
            )
        except fixer.FixerError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if proposal is None:
            break

        cand_tex: str = proposal["tex"]
        cand_name: str = proposal["name"]
        cand_diff = scoring.make_unified_diff(prev_tex, cand_tex, fromfile=f"R{next_round_no - 1}", tofile=f"attempt{attempt}")

        try:
            check_res = bridge_client.check_candidate(r0_tex, prev_tex, cand_tex)
        except bridge_client.BridgeError as exc:
            raise HTTPException(status_code=500, detail=f"门禁检查失败：{exc}") from exc

        guard = check_res.get("guard", {"ok": True, "lost": []})
        policy = check_res.get("policy", {"ok": True, "violations": []})

        if guard.get("ok") and policy.get("ok"):
            # 安全检查通过：写盘、编译、渲染、打分
            entry_path.write_text(cand_tex, encoding="utf-8")
            try:
                compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
            except bridge_client.BridgeError as exc:
                entry_path.write_text(prev_tex, encoding="utf-8")
                raise HTTPException(status_code=500, detail=f"重编译失败：{exc}") from exc

            if not compile_res.get("ok"):
                # 候选编译失败：恢复上一轮源码并视为本次尝试拦截，继续下一次尝试
                entry_path.write_text(prev_tex, encoding="utf-8")
                reasons = [
                    {"kind": "compile", "id": "compile-error", "line": e.get("line"), "message": e.get("message", "编译失败")}
                    for e in (compile_res.get("errors") or [{"line": None, "message": "编译未通过"}])
                ]
                events.append(
                    {
                        "type": "blocked",
                        "attempt": attempt,
                        "name": cand_name,
                        "source": proposal.get("source", req.mode),
                        "reasons": reasons,
                        "diff": cand_diff,
                    }
                )
                last_feedback = "; ".join(r["message"] for r in reasons)
                continue

            score = scoring.compute_score(compile_res, guard, policy, page_budget)
            defects = scoring.extract_defects(compile_res)
            page_urls = _copy_round_pages(req.sample, next_round_no, compile_res.get("pages", []))
            final_diff = scoring.make_unified_diff(prev_tex, cand_tex, fromfile=f"R{next_round_no - 1}", tofile=f"R{next_round_no}")

            events.append(
                {
                    "type": "accepted",
                    "attempt": attempt,
                    "name": cand_name,
                    "source": proposal.get("source", req.mode),
                }
            )
            short_title = cand_name.split("：", 1)[-1] if "：" in cand_name else cand_name
            new_round = {
                "round": next_round_no,
                "label": f"R{next_round_no} {short_title}",
                "tex": cand_tex,
                "diff": final_diff,
                "compile": {
                    "ok": compile_res.get("ok", False),
                    "engine": compile_res.get("engine"),
                    "via": compile_res.get("via"),
                    "durationMs": compile_res.get("durationMs"),
                    "renderBackend": compile_res.get("renderBackend"),
                    "pageCount": compile_res.get("pageCount", 0),
                    "errors": compile_res.get("errors", []),
                    "overfull": compile_res.get("overfull", []),
                    "missingCitations": compile_res.get("missingCitations", []),
                },
                "defects": defects,
                "pages": page_urls,
                "score": score,
                "guard": guard,
                "policy": policy,
                "events": events,
            }
            rounds.append(new_round)
            state["currentRound"] = next_round_no
            _save_state(req.sample, state)
            return state

        # Guard 或 Policy 拦截
        reasons: list[dict[str, Any]] = []
        for lost_key in guard.get("lost", []):
            reasons.append(
                {
                    "kind": "guard",
                    "id": "content-loss",
                    "line": None,
                    "message": f"丢失受保护内容键：{lost_key}",
                }
            )
        for v in policy.get("violations", []):
            reasons.append(
                {
                    "kind": "policy",
                    "id": v.get("id", "policy"),
                    "line": v.get("line"),
                    "message": v.get("message", "违反排版策略"),
                    "hint": v.get("hint", ""),
                }
            )
        events.append(
            {
                "type": "blocked",
                "attempt": attempt,
                "name": cand_name,
                "source": proposal.get("source", req.mode),
                "reasons": reasons,
                "diff": cand_diff,
            }
        )
        last_feedback = "; ".join(f"[{r['id']}] {r['message']}" for r in reasons)

    # 没有任何候选通过：保留在当前轮次，并追加事件
    prev_events = prev_round.setdefault("events", [])
    prev_events.extend(events)
    prev_events.append(
        {
            "type": "no_candidate",
            "message": "已无更多预设修复轮次（或全部候选均未通过门禁检查）。",
        }
    )
    _save_state(req.sample, state)
    return state


@app.post("/api/rollback")
def api_rollback(req: RollbackRequest) -> dict[str, Any]:
    _safe_sample_dir(req.sample)
    state = _load_state(req.sample)
    if state is None or not state.get("rounds"):
        raise HTTPException(status_code=400, detail="当前没有可回滚的编译记录。")

    rounds: list[dict[str, Any]] = state["rounds"]
    if req.round < 0 or req.round >= len(rounds):
        raise HTTPException(status_code=400, detail=f"无效的回滚轮次：R{req.round}")

    target_round = rounds[req.round]
    work_dir = _run_dir(req.sample) / "work"
    entry_path = work_dir / state.get("entry", "main.tex")
    entry_path.write_text(target_round["tex"], encoding="utf-8")

    # 清理被裁掉轮次的页图目录
    for dropped in range(req.round + 1, len(rounds)):
        dropped_dir = _run_dir(req.sample) / "rounds" / f"r{dropped}"
        if dropped_dir.exists():
            shutil.rmtree(dropped_dir, ignore_errors=True)

    state["rounds"] = rounds[: req.round + 1]
    state["currentRound"] = req.round
    _save_state(req.sample, state)
    return state


# 静态资源挂载（置于 API 路由之后）
app.mount("/files", StaticFiles(directory=str(RUNS_DIR)), name="files")
app.mount("/fixtures", StaticFiles(directory=str(FIXTURES_DIR)), name="fixtures")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = WEB_DIR / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="前端页面 workbench/web/index.html 尚未就绪。")
    return FileResponse(str(index_path))


app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765)
