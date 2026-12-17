"""LaTeX Studio 可视化工作台后端（FastAPI）。

提供完整实用闭环接口：
- 样例与用户项目：GET /api/samples, GET /api/templates, POST /api/projects/from-template,
  POST /api/projects/import, DELETE /api/projects/{project_id}
- 编译与 VTO 闭环：GET /api/state, POST /api/compile, POST /api/fix, POST /api/edit, POST /api/rollback
- 导出与体检：GET /api/export/{sample}/pdf, GET /api/export/{sample}/tex, GET /api/doctor
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

WORKBENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = WORKBENCH_DIR.parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

import bridge_client  # noqa: E402
import fixer  # noqa: E402
import project_io  # noqa: E402
import scoring  # noqa: E402
import templates_catalog  # noqa: E402
from live_session import live_manager, watch_linked_directory_sse  # noqa: E402
from progress import tracker  # noqa: E402

DEMOS_DIR = REPO_ROOT / "demos"
RUNS_DIR = WORKBENCH_DIR / "runs"
PROJECTS_DIR = RUNS_DIR / "_projects"
WEB_DIR = WORKBENCH_DIR / "web"
FIXTURES_DIR = WORKBENCH_DIR / "fixtures"
TEMPLATES_JSON = REPO_ROOT / "lib" / "data" / "templates.json"

RUNS_DIR.mkdir(parents=True, exist_ok=True)
PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

_DEMO_ORDER = ("wide_table", "chinese_ctex", "ieee_twocol")

app = FastAPI(title="dsh-latex-studio Visual Workbench", version="0.6.0")


@app.middleware("http")
async def _no_cache_dev_assets(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/js/") or path.startswith("/css/"):
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response


class SampleRequest(BaseModel):
    sample: str


class FixRequest(BaseModel):
    sample: str
    mode: str = "dsh"
    instruction: str = ""


class RollbackRequest(BaseModel):
    sample: str
    round: int


class EditRequest(BaseModel):
    sample: str
    tex: str
    label: str = "手动修订"


class TemplateCreateRequest(BaseModel):
    templateId: str
    title: str | None = None
    author: str | None = None
    autoCompile: bool = True


class ImportProjectRequest(BaseModel):
    name: str | None = None
    filename: str
    contentBase64: str
    autoCompile: bool = True


class AttachDirRequest(BaseModel):
    dirPath: str
    entry: str | None = None
    name: str | None = None
    autoCompile: bool = True


class LiveStartRequest(BaseModel):
    sample: str
    instruction: str = ""


class ChatSendRequest(BaseModel):
    sample: str
    message: str


def _validate_sample_id(sample: str) -> None:
    if (
        not sample
        or sample.startswith("_")
        or any(ch in sample for ch in ("/", "\\", ".."))
        or not all(ch.isalnum() or ch in ("_", "-") for ch in sample)
    ):
        raise HTTPException(status_code=400, detail="非法的项目编号。")


def _resolve_sample(sample: str) -> tuple[Path, str]:
    """解析样例或用户导入项目目录，返回 (目录路径, 'demo' | 'project')。"""
    _validate_sample_id(sample)
    demo_dir = DEMOS_DIR / sample
    if demo_dir.is_dir() and (demo_dir / "meta.json").is_file():
        return demo_dir, "demo"
    proj_dir = PROJECTS_DIR / sample
    if proj_dir.is_dir() and (proj_dir / "meta.json").is_file():
        return proj_dir, "project"
    raise HTTPException(status_code=404, detail=f"找不到项目：{sample}")


def _load_meta(sample_dir: Path) -> dict[str, Any]:
    return json.loads((sample_dir / "meta.json").read_text(encoding="utf-8"))


def _has_presets(sample_dir: Path) -> bool:
    return (sample_dir / "presets" / "presets.json").is_file()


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


def _archive_round_artifacts(
    sample: str,
    round_no: int,
    src_pages: list[str],
    src_pdf: str | None = None,
) -> tuple[list[str], str | None]:
    """将渲染页图与编译出的真 PDF 归档到 runs/<sample>/rounds/r<N>/。"""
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

    pdf_url: str | None = None
    if src_pdf:
        pdf_src = Path(src_pdf)
        if pdf_src.is_file():
            shutil.copy2(pdf_src, dest_dir / "paper.pdf")
            pdf_url = f"/files/{sample}/rounds/r{round_no}/paper.pdf"
    return urls, pdf_url


def _safe_audit(work_dir: Path, entry: str) -> dict[str, Any] | None:
    """运行模板规范、静态 Lint 与 BibTeX 对账；失败时温和降级为 None。"""
    try:
        res = bridge_client.audit_project(work_dir, entry=entry)
        return res if res.get("ok") else None
    except Exception:
        return None


def _work_dir_for(sample: str, meta: dict[str, Any]) -> Path:
    """外部实时挂载目录直接操作真实路径；普通样例/导入项目操作隔离工作副本。"""
    linked = meta.get("linkedDir")
    if linked:
        return Path(str(linked)).resolve()
    return _run_dir(sample) / "work"


def _empty_state(sample: str, sample_dir: Path, source: str) -> dict[str, Any]:
    meta = _load_meta(sample_dir)
    entry = meta.get("entry", "main.tex")
    linked_dir = meta.get("linkedDir")
    src_root = Path(linked_dir) if linked_dir else sample_dir
    entry_path = src_root / entry
    source_tex = entry_path.read_text(encoding="utf-8", errors="replace") if entry_path.is_file() else ""
    return {
        "sample": sample,
        "name": meta.get("name", sample),
        "description": meta.get("description", ""),
        "source": "linked" if linked_dir else source,
        "linkedDir": linked_dir,
        "hasPresets": _has_presets(sample_dir),
        "entry": entry,
        "pageBudget": meta.get("pageBudget"),
        "sourceTex": source_tex,
        "currentRound": -1,
        "rounds": [],
    }


def _compile_baseline(sample: str) -> dict[str, Any]:
    """从项目源文件重建工作副本（或直连外部挂载目录）并执行 R0 基线编译、门禁快照与工程审计。"""
    sample_dir, source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    entry = meta.get("entry", "main.tex")
    page_budget = meta.get("pageBudget")
    linked_dir = meta.get("linkedDir")

    tracker.start(sample, "准备编译环境", f"入口 {entry}")
    try:
        run_root = _run_dir(sample)
        if linked_dir:
            work_dir = Path(str(linked_dir)).resolve()
            if not work_dir.is_dir():
                raise HTTPException(status_code=400, detail=f"外部挂载目录已不存在：{work_dir}")
            rounds_dir = run_root / "rounds"
            if rounds_dir.exists():
                shutil.rmtree(rounds_dir, ignore_errors=True)
        else:
            for sub in ("work", "rounds"):
                target_sub = run_root / sub
                if target_sub.exists():
                    shutil.rmtree(target_sub, ignore_errors=True)
            st_file = _state_file(sample)
            if st_file.exists():
                st_file.unlink(missing_ok=True)
            work_dir = run_root / "work"
            shutil.copytree(sample_dir, work_dir, ignore=shutil.ignore_patterns("presets", ".latex-studio"))

        entry_path = work_dir / entry
        if not entry_path.is_file():
            raise HTTPException(status_code=400, detail=f"找不到入口文件：{entry}")
        r0_tex = entry_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")

        tracker.update(sample, "MiKTeX 编译与渲染页图", "正在调用本地引擎与 Poppler")
        try:
            compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=not bool(linked_dir))
            check_res = bridge_client.check_candidate(r0_tex, r0_tex, r0_tex)
        except bridge_client.BridgeError as exc:
            raise HTTPException(status_code=500, detail=f"编译调用失败：{exc}") from exc

        tracker.update(sample, "模板规范与文献审计", "正在运行 Lint 与 BibTeX 对账")
        audit_res = _safe_audit(work_dir, entry)
        if page_budget is None and audit_res:
            tpl_pages = (audit_res.get("template") or {}).get("expectedPages")
            if isinstance(tpl_pages, int) and tpl_pages > 0:
                page_budget = tpl_pages

        guard = check_res.get("guard", {"ok": True, "lost": []})
        policy = check_res.get("policy", {"ok": True, "violations": []})
        score = scoring.compute_score(compile_res, guard, policy, page_budget)
        defects = scoring.extract_defects(compile_res)
        page_urls, pdf_url = _archive_round_artifacts(
            sample,
            0,
            compile_res.get("pages", []),
            compile_res.get("pdfPath"),
        )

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
            "pdfUrl": pdf_url,
            "score": score,
            "guard": guard,
            "policy": policy,
            "audit": audit_res,
            "events": [],
        }
        state = {
            "sample": sample,
            "name": meta.get("name", sample),
            "description": meta.get("description", ""),
            "source": "linked" if linked_dir else source,
            "linkedDir": linked_dir,
            "hasPresets": _has_presets(sample_dir),
            "entry": entry,
            "pageBudget": page_budget,
            "sourceTex": r0_tex,
            "currentRound": 0,
            "rounds": [r0],
        }
        _save_state(sample, state)
        return state
    finally:
        tracker.finish(sample, "R0 已就绪")


def _sync_checkpoint(sample: str, reason: str, extra_events: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """将工作目录（方式 A 实时 DSH 或方式 B 外部目录）当前真实源码与编译结果同步为一个新检查点。"""
    sample_dir, _source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    state = _load_state(sample)
    if state is None or not state.get("rounds"):
        return _compile_baseline(sample)

    rounds: list[dict[str, Any]] = state["rounds"]
    r0_tex = rounds[0]["tex"]
    prev_round = rounds[-1]
    prev_tex = prev_round["tex"]
    entry = state.get("entry", "main.tex")
    page_budget = state.get("pageBudget")
    work_dir = _work_dir_for(sample, meta)
    entry_path = work_dir / entry
    if not entry_path.is_file():
        return None

    cur_tex = entry_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
    check_res = bridge_client.check_candidate(r0_tex, prev_tex, cur_tex)
    guard = check_res.get("guard", {"ok": True, "lost": []})
    policy = check_res.get("policy", {"ok": True, "violations": []})
    audit_res = _safe_audit(work_dir, entry)
    score = scoring.compute_score(compile_res, guard, policy, page_budget)
    defects = scoring.extract_defects(compile_res)

    # 若源码、得分与编译状态均未发生变化，避免生成冗余空检查点
    prev_score = int((prev_round.get("score") or {}).get("total") or 0)
    cur_score = int(score.get("total") or 0)
    if (
        cur_tex == prev_tex
        and cur_score == prev_score
        and bool(compile_res.get("ok")) == bool((prev_round.get("compile") or {}).get("ok"))
        and len(compile_res.get("overfull") or []) == len((prev_round.get("compile") or {}).get("overfull") or [])
    ):
        return None

    next_round_no = len(rounds)
    page_urls, pdf_url = _archive_round_artifacts(
        sample,
        next_round_no,
        compile_res.get("pages", []),
        compile_res.get("pdfPath"),
    )
    diff_text = scoring.make_unified_diff(prev_tex, cur_tex, fromfile=f"R{next_round_no - 1}", tofile=f"R{next_round_no}")

    events: list[dict[str, Any]] = []
    for ev in extra_events or []:
        if ev.get("type") == "blocked":
            events.append(ev)
    events.append(
        {
            "type": "accepted" if (guard.get("ok") and policy.get("ok") and compile_res.get("ok")) else "blocked",
            "attempt": len(events) + 1,
            "name": reason,
            "source": "dsh_live",
            "summary": f"实时同步检查点：得分 {prev_score} → {cur_score}，剩余溢出 {len(compile_res.get('overfull') or [])} 处。",
            "reasons": [] if (guard.get("ok") and policy.get("ok")) else _build_gate_reasons(guard, policy),
        }
    )

    new_round = {
        "round": next_round_no,
        "label": f"R{next_round_no} {reason}",
        "tex": cur_tex,
        "diff": diff_text,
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
        "pdfUrl": pdf_url,
        "score": score,
        "guard": guard,
        "policy": policy,
        "audit": audit_res,
        "events": events,
    }
    rounds.append(new_round)
    state["currentRound"] = next_round_no
    _save_state(sample, state)
    return state


def _build_gate_reasons(guard: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, Any]]:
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
    return reasons


@app.exception_handler(HTTPException)
async def http_exception_handler(_request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": str(exc.detail)})


@app.get("/api/samples")
def api_samples() -> list[dict[str, Any]]:
    demos: list[dict[str, Any]] = []
    if DEMOS_DIR.is_dir():
        for child in DEMOS_DIR.iterdir():
            meta_path = child / "meta.json"
            if child.is_dir() and meta_path.is_file():
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                sid = meta.get("id", child.name)
                demos.append(
                    {
                        "id": sid,
                        "name": meta.get("name", sid),
                        "description": meta.get("description", ""),
                        "pageBudget": meta.get("pageBudget"),
                        "entry": meta.get("entry", "main.tex"),
                        "source": "demo",
                        "hasPresets": _has_presets(child),
                        "templateHint": meta.get("templateHint", ""),
                    }
                )
    demos.sort(
        key=lambda item: (
            _DEMO_ORDER.index(item["id"]) if item["id"] in _DEMO_ORDER else 99,
            item["id"],
        )
    )

    projects: list[dict[str, Any]] = []
    if PROJECTS_DIR.is_dir():
        for child in PROJECTS_DIR.iterdir():
            meta_path = child / "meta.json"
            if child.is_dir() and meta_path.is_file():
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                sid = meta.get("id", child.name)
                projects.append(
                    {
                        "id": sid,
                        "name": meta.get("name", sid),
                        "description": meta.get("description", ""),
                        "pageBudget": meta.get("pageBudget"),
                        "entry": meta.get("entry", "main.tex"),
                        "source": "linked" if meta.get("linkedDir") else "project",
                        "linkedDir": meta.get("linkedDir"),
                        "hasPresets": _has_presets(child),
                        "templateHint": meta.get("templateHint", ""),
                        "createdAt": meta.get("createdAt", 0),
                    }
                )
    projects.sort(key=lambda item: float(item.get("createdAt") or 0), reverse=True)
    return [*demos, *projects]


@app.get("/api/templates")
def api_templates() -> dict[str, Any]:
    kernel_templates: list[dict[str, Any]] = []
    if TEMPLATES_JSON.is_file():
        raw = json.loads(TEMPLATES_JSON.read_text(encoding="utf-8"))
        for tid, spec in (raw.get("templates") or {}).items():
            kernel_templates.append(
                {
                    "id": tid,
                    "name": spec.get("name", tid),
                    "columnType": spec.get("column_type", "single"),
                    "expectedPages": spec.get("expected_pages"),
                    "forbiddenPackages": spec.get("forbidden_packages", []),
                    "defaultTableWidth": spec.get("default_table_width", "\\linewidth"),
                    "notes": spec.get("notes", ""),
                }
            )
    return {
        "starters": templates_catalog.list_starter_templates(),
        "kernelTemplates": kernel_templates,
    }


@app.post("/api/projects/from-template")
def api_create_from_template(req: TemplateCreateRequest) -> dict[str, Any]:
    try:
        spec, files = templates_catalog.build_template_files(
            req.templateId,
            title=req.title,
            author=req.author,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    project_id = project_io.slugify_project_id(spec["kernelId"], prefix="tpl")
    proj_dir = PROJECTS_DIR / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, content in files.items():
        dst = proj_dir / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")

    display_title = (req.title or "").strip()
    proj_name = f"{spec['shortName']} · {display_title[:16]}" if display_title else f"模板 · {spec['shortName']}"
    meta = {
        "id": project_id,
        "name": proj_name,
        "description": spec["summary"],
        "entry": "main.tex",
        "pageBudget": spec.get("pageBudget"),
        "templateHint": spec["kernelId"],
        "createdAt": time.time(),
    }
    (proj_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if req.autoCompile:
        return _compile_baseline(project_id)
    return _empty_state(project_id, proj_dir, "project")


@app.post("/api/projects/import")
def api_import_project(req: ImportProjectRequest) -> dict[str, Any]:
    try:
        payload = project_io.decode_base64_payload(req.contentBase64)
    except project_io.ImportProjectError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    stem_name = (req.name or "").strip() or Path(req.filename or "imported").stem
    project_id = project_io.slugify_project_id(stem_name, prefix="import")
    proj_dir = PROJECTS_DIR / project_id
    try:
        info = project_io.write_imported_project(proj_dir, req.filename, payload)
    except project_io.ImportProjectError as exc:
        shutil.rmtree(proj_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    display_name = (req.name or "").strip() or Path(req.filename).stem
    meta = {
        "id": project_id,
        "name": f"导入 · {display_name[:20]}",
        "description": f"从 {Path(req.filename).name} 导入（{info['fileCount']} 个文件，入口 {info['entry']}）",
        "entry": info["entry"],
        "pageBudget": None,
        "templateHint": info["kind"],
        "createdAt": time.time(),
    }
    (proj_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if req.autoCompile:
        return _compile_baseline(project_id)
    return _empty_state(project_id, proj_dir, "project")


@app.post("/api/projects/attach-dir")
def api_attach_dir(req: AttachDirRequest) -> dict[str, Any]:
    """方式 B：挂载本机任意已有 LaTeX 工程目录（与 DSH Desktop / 外部 CLI 实时联动）。"""
    raw_dir = str(req.dirPath or "").strip().strip('"').strip("'")
    if not raw_dir:
        raise HTTPException(status_code=400, detail="请填写本机工程目录的绝对路径。")
    target_dir = Path(raw_dir).expanduser().resolve()
    if not target_dir.is_dir():
        raise HTTPException(status_code=400, detail=f"找不到指定目录：{target_dir}")
    if target_dir == target_dir.parent:
        raise HTTPException(status_code=400, detail="不允许直接挂载磁盘根目录，请选择具体论文文件夹。")

    entry = (req.entry or "").strip().replace("\\", "/")
    if entry:
        candidate = (target_dir / entry).resolve()
        if target_dir not in candidate.parents or not candidate.is_file():
            raise HTTPException(status_code=400, detail=f"目录中找不到入口文件：{entry}")
    else:
        try:
            entry = project_io.detect_entry_tex(target_dir)
        except project_io.ImportProjectError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    display_name = (req.name or "").strip() or target_dir.name
    project_id = project_io.slugify_project_id(display_name, prefix="watch")
    proj_dir = PROJECTS_DIR / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": project_id,
        "name": f"监听 · {display_name[:18]}",
        "description": f"实时监听本机目录：{target_dir}（入口 {entry}）",
        "entry": entry,
        "linkedDir": str(target_dir),
        "pageBudget": None,
        "templateHint": "linked",
        "createdAt": time.time(),
    }
    (proj_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    if req.autoCompile:
        return _compile_baseline(project_id)
    return _empty_state(project_id, proj_dir, "linked")


@app.delete("/api/projects/{project_id}")
def api_delete_project(project_id: str) -> dict[str, Any]:
    _validate_sample_id(project_id)
    proj_dir = PROJECTS_DIR / project_id
    if not proj_dir.is_dir():
        raise HTTPException(status_code=404, detail="仅支持删除用户新建、导入或挂载监听的项目。")
    live_manager.stop(project_id)
    # 仅移除工作台元数据与运行缓存，绝对不触碰外部 linkedDir 原始论文目录
    shutil.rmtree(proj_dir, ignore_errors=True)
    shutil.rmtree(_run_dir(project_id), ignore_errors=True)
    return {"ok": True, "deleted": project_id}


@app.get("/api/doctor")
def api_doctor() -> dict[str, Any]:
    try:
        res = bridge_client.probe_doctor()
        res["dsh"] = fixer.probe_dsh_cli()
        return res
    except bridge_client.BridgeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/progress/{sample}")
def api_progress(sample: str) -> dict[str, Any]:
    _validate_sample_id(sample)
    return tracker.snapshot(sample)


def _ensure_r0_artifacts(sample: str, sample_dir: Path, state: dict[str, Any]) -> None:
    """自愈检查：若 R0 原稿归档页图在磁盘意外丢失，在隔离临时目录补编译归档，绝不覆盖用户当前 work 目录。"""
    rounds = state.get("rounds") or []
    if not rounds:
        return
    r0 = rounds[0]
    if not (r0.get("pages") or []):
        return
    r0_first = _run_dir(sample) / "rounds" / "r0" / "page-001.png"
    if r0_first.is_file():
        return
    import tempfile

    entry = state.get("entry") or "main.tex"
    src_root = Path(state["linkedDir"]).resolve() if state.get("linkedDir") else sample_dir
    if not src_root.is_dir():
        return
    try:
        with tempfile.TemporaryDirectory(prefix="latex_r0_heal_") as tmp_dir:
            tmp_work = Path(tmp_dir) / "work"
            shutil.copytree(src_root, tmp_work, ignore=shutil.ignore_patterns("presets", ".latex-studio"))
            (tmp_work / entry).write_text(r0.get("tex", ""), encoding="utf-8")
            res = bridge_client.compile_project(tmp_work, entry=entry, clean=True)
            page_urls, pdf_url = _archive_round_artifacts(sample, 0, res.get("pages", []), res.get("pdfPath"))
            if page_urls:
                r0["pages"] = page_urls
            if pdf_url:
                r0["pdfUrl"] = pdf_url
            _save_state(sample, state)
    except Exception:
        pass


@app.get("/api/state")
def api_state(sample: str = Query(default="wide_table")) -> dict[str, Any]:
    sample_dir, source = _resolve_sample(sample)
    saved = _load_state(sample)
    if saved is not None:
        saved.setdefault("source", source)
        saved.setdefault("hasPresets", _has_presets(sample_dir))
        _ensure_r0_artifacts(sample, sample_dir, saved)
        return saved
    return _empty_state(sample, sample_dir, source)


def _compile_current_or_baseline(sample: str) -> dict[str, Any]:
    """VSCode LaTeX Workshop 逻辑：已有工作区时直接重编当前源码并刷新 PDF，首次才初始化基线。"""
    sample_dir, _source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    state = _load_state(sample)
    work_dir = _work_dir_for(sample, meta)
    entry = (state or {}).get("entry") or meta.get("entry", "main.tex")
    if state is None or not state.get("rounds") or not (work_dir / entry).is_file():
        return _compile_baseline(sample)

    # 先尝试把磁盘可能的新变化同步成检查点；若源码未变，则原地重编刷新最新版本的页图与耗时
    synced = _sync_checkpoint(sample, "手动编译刷新")
    if synced is not None:
        return synced

    rounds: list[dict[str, Any]] = state["rounds"]
    last_round = rounds[-1]
    last_idx = len(rounds) - 1
    page_budget = state.get("pageBudget")
    r0_tex = rounds[0]["tex"]
    prev_tex = rounds[-2]["tex"] if len(rounds) >= 2 else r0_tex
    cur_tex = (work_dir / entry).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")

    tracker.start(sample, "MiKTeX 编译与渲染页图", f"入口 {entry}")
    try:
        try:
            compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
            check_res = bridge_client.check_candidate(r0_tex, prev_tex, cur_tex)
        except bridge_client.BridgeError as exc:
            raise HTTPException(status_code=500, detail=f"编译调用失败：{exc}") from exc

        audit_res = _safe_audit(work_dir, entry)
        guard = check_res.get("guard", {"ok": True, "lost": []})
        policy = check_res.get("policy", {"ok": True, "violations": []})
        score = scoring.compute_score(compile_res, guard, policy, page_budget)
        defects = scoring.extract_defects(compile_res)
        page_urls, pdf_url = _archive_round_artifacts(
            sample,
            last_idx,
            compile_res.get("pages", []),
            compile_res.get("pdfPath"),
        )
        # 附加时间戳查询避免浏览器复用旧同名 PNG 缓存
        bust = f"?t={int(time.time() * 1000)}"
        last_round["compile"] = {
            "ok": compile_res.get("ok", False),
            "engine": compile_res.get("engine"),
            "via": compile_res.get("via"),
            "durationMs": compile_res.get("durationMs"),
            "renderBackend": compile_res.get("renderBackend"),
            "pageCount": compile_res.get("pageCount", 0),
            "errors": compile_res.get("errors", []),
            "overfull": compile_res.get("overfull", []),
            "missingCitations": compile_res.get("missingCitations", []),
        }
        last_round["defects"] = defects
        last_round["pages"] = [f"{u}{bust}" for u in page_urls]
        last_round["pdfUrl"] = pdf_url
        last_round["score"] = score
        last_round["guard"] = guard
        last_round["policy"] = policy
        last_round["audit"] = audit_res
        _save_state(sample, state)
        return state
    finally:
        tracker.finish(sample, "编译完成")


@app.post("/api/compile")
def api_compile(req: SampleRequest) -> dict[str, Any]:
    return _compile_current_or_baseline(req.sample)


@app.post("/api/fix")
def api_fix(req: FixRequest) -> dict[str, Any]:
    sample_dir, _source = _resolve_sample(req.sample)
    state = _load_state(req.sample)
    if state is None or not state.get("rounds"):
        raise HTTPException(status_code=400, detail="请先点击「编译原稿」建立 R0 基线，再执行修复。")

    rounds: list[dict[str, Any]] = state["rounds"]
    r0_tex: str = rounds[0]["tex"]
    prev_round = rounds[-1]
    prev_tex: str = prev_round["tex"]
    next_round_no = len(rounds)
    entry = state.get("entry", "main.tex")
    page_budget = state.get("pageBudget")
    work_dir = _work_dir_for(req.sample, _load_meta(sample_dir))
    entry_path = work_dir / entry

    events: list[dict[str, Any]] = []
    last_feedback: str | None = None
    max_attempts = 3
    prev_score_total = int((prev_round.get("score") or {}).get("total") or 0)
    prev_overfull_count = len((prev_round.get("compile") or {}).get("overfull") or [])
    prev_compile_ok = bool((prev_round.get("compile") or {}).get("ok"))
    # 动态模式下在一次「修一轮」内部支持基于真实新编译日志的增量精修（最多 3 次尝试并择优保留最高分）
    working_tex = prev_tex
    working_defects = prev_round.get("defects") or scoring.extract_defects(prev_round["compile"])
    working_audit = prev_round.get("audit")
    best_valid: dict[str, Any] | None = None

    def _overfull_total_pt(c_res: dict[str, Any]) -> float:
        return sum(float(o.get("amountPt") or 0.0) for o in (c_res.get("overfull") or []))

    def _is_better_candidate(cand: dict[str, Any], incumbent: dict[str, Any] | None) -> bool:
        if incumbent is None:
            return True
        c_score = int((cand["score"] or {}).get("total") or 0)
        i_score = int((incumbent["score"] or {}).get("total") or 0)
        if c_score != i_score:
            return c_score > i_score
        return _overfull_total_pt(cand["compile_res"]) < _overfull_total_pt(incumbent["compile_res"])

    mode_label = {"dsh": "DSH 实时修版", "preset": "离线预设回放", "llm": "环境变量模型"}.get(req.mode, req.mode)
    tracker.start(req.sample, f"准备 {mode_label}", f"目标轮次 R{next_round_no}")

    try:
        for attempt in range(1, max_attempts + 1):
            tracker.update(req.sample, f"{mode_label} · 提案 {attempt}/{max_attempts}", "正在生成候选修改")
            try:
                proposal = fixer.propose_fix(
                    sample_dir=sample_dir,
                    round_no=next_round_no,
                    attempt=attempt,
                    tex=working_tex,
                    defects=working_defects,
                    mode=req.mode,
                    feedback=last_feedback,
                    work_dir=work_dir,
                    entry=entry,
                    audit=working_audit,
                    instruction=req.instruction,
                    on_progress=lambda st, dt: tracker.update(req.sample, st, dt),
                )
            except fixer.FixerError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            if proposal is None:
                break

            cand_tex: str = proposal["tex"]
            cand_name: str = proposal["name"]
            cand_diff = scoring.make_unified_diff(prev_tex, cand_tex, fromfile=f"R{next_round_no - 1}", tofile=f"attempt{attempt}")

            tracker.update(req.sample, "执行双道硬门禁校验", "Guard 内容保全 + Policy 反伪修复")
            try:
                check_res = bridge_client.check_candidate(r0_tex, prev_tex, cand_tex)
            except bridge_client.BridgeError as exc:
                raise HTTPException(status_code=500, detail=f"门禁检查失败：{exc}") from exc

            guard = check_res.get("guard", {"ok": True, "lost": []})
            policy = check_res.get("policy", {"ok": True, "violations": []})

            if guard.get("ok") and policy.get("ok"):
                entry_path.write_text(cand_tex, encoding="utf-8")
                tracker.update(req.sample, "门禁通过 · MiKTeX 重编译中", "正在编译并渲染新页图")
                try:
                    compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
                except bridge_client.BridgeError as exc:
                    entry_path.write_text(prev_tex, encoding="utf-8")
                    raise HTTPException(status_code=500, detail=f"重编译失败：{exc}") from exc

                if not compile_res.get("ok"):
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
                            "summary": proposal.get("summary", ""),
                            "steps": proposal.get("steps"),
                            "durationMs": proposal.get("durationMs"),
                            "reasons": reasons,
                            "diff": cand_diff,
                        }
                    )
                    last_feedback = "; ".join(r["message"] for r in reasons)
                    tracker.update(req.sample, "编译报错已回退", f"准备携带报错信息重试（{attempt + 1}/{max_attempts}）")
                    continue

                tracker.update(req.sample, "审计与质量打分", "模板体检、BibTeX 对账与质量评估")
                audit_res = _safe_audit(work_dir, entry)
                score = scoring.compute_score(compile_res, guard, policy, page_budget)
                defects = scoring.extract_defects(compile_res)
                new_score_total = int(score.get("total") or 0)
                new_overfull = compile_res.get("overfull") or []

                cand_bundle = {
                    "tex": cand_tex,
                    "name": cand_name,
                    "proposal": proposal,
                    "compile_res": compile_res,
                    "audit_res": audit_res,
                    "score": score,
                    "defects": defects,
                    "guard": guard,
                    "policy": policy,
                    "attempt": attempt,
                }
                if _is_better_candidate(cand_bundle, best_valid):
                    best_valid = cand_bundle

                # 动态模式退化/残余溢出自检：若出现分数下降或仍有未清零的 Overfull，且还有剩余尝试次数，
                # 则直接把最新真实 MiKTeX 溢出日志反馈给 DSH/LLM 做增量二次精修，不把半成品/退化版提前落盘。
                needs_refine = (
                    req.mode in ("dsh", "llm")
                    and attempt < max_attempts
                    and (
                        (prev_compile_ok and new_score_total < prev_score_total)
                        or (len(new_overfull) > 0 and (prev_overfull_count > 0 or new_score_total < 100))
                    )
                )
                if needs_refine:
                    ov_lines = "; ".join(
                        f"第 {o.get('line')} 行超出 {o.get('amountPt')}pt"
                        for o in new_overfull[:6]
                    )
                    reasons = [
                        {
                            "kind": "quality",
                            "id": "residual-overfull",
                            "line": (new_overfull[0].get("line") if new_overfull else None),
                            "message": f"编译通过但仍残留 {len(new_overfull)} 处溢出（当前得分 {new_score_total}，基线 {prev_score_total}）：{ov_lines}",
                            "hint": "对窄列 tabularx 请配合 \\small、\\setlength{\\tabcolsep}{2pt} 或 3pt 与 >{\\raggedright\\arraybackslash}X，必要时适度精简表头用词或改用 table*。",
                        }
                    ]
                    events.append(
                        {
                            "type": "blocked",
                            "attempt": attempt,
                            "name": f"{cand_name}（触发质量自检重试）",
                            "source": proposal.get("source", req.mode),
                            "summary": proposal.get("summary", ""),
                            "steps": proposal.get("steps"),
                            "durationMs": proposal.get("durationMs"),
                            "reasons": reasons,
                            "diff": cand_diff,
                        }
                    )
                    # 基于当前已合规编译通过的版本继续增量精修，避免从头重复改
                    working_tex = cand_tex
                    working_defects = defects
                    working_audit = audit_res
                    last_feedback = (
                        f"上一版修改编译通过，但 MiKTeX 仍报告 {len(new_overfull)} 处 Overfull（{ov_lines}），"
                        f"得分 {new_score_total}/100。请保留已完成的合理改动，进一步收紧列间距（\\setlength{{\\tabcolsep}}{{2pt}}）、"
                        "加 \\small 与 >{\\raggedright\\arraybackslash}X（或改用 @{} 消除首尾留白、双栏用 table*），将 Overfull 彻底清零至 0。"
                    )
                    tracker.update(
                        req.sample,
                        "质量自检发现残余溢出",
                        f"当前 {new_score_total} 分（余 {len(new_overfull)} 处），回传日志自动精修（{attempt + 1}/{max_attempts}）",
                    )
                    continue

                # 已收敛或非动态模式：立即落盘归档
                best_valid = cand_bundle
                break

            reasons = _build_gate_reasons(guard, policy)
            events.append(
                {
                    "type": "blocked",
                    "attempt": attempt,
                    "name": cand_name,
                    "source": proposal.get("source", req.mode),
                    "summary": proposal.get("summary", ""),
                    "steps": proposal.get("steps"),
                    "durationMs": proposal.get("durationMs"),
                    "reasons": reasons,
                    "diff": cand_diff,
                }
            )
            last_feedback = "; ".join(f"[{r['id']}] {r['message']}" for r in reasons)
            tracker.update(req.sample, "安全门禁已红牌拦截", f"携带拦截反馈自动重试（{attempt + 1}/{max_attempts}）")

        if best_valid is not None:
            cand_tex = best_valid["tex"]
            cand_name = best_valid["name"]
            proposal = best_valid["proposal"]
            compile_res = best_valid["compile_res"]
            audit_res = best_valid["audit_res"]
            score = best_valid["score"]
            defects = best_valid["defects"]
            guard = best_valid["guard"]
            policy = best_valid["policy"]

            # 确保磁盘与归档产物严格对应最佳候选版本
            if entry_path.read_text(encoding="utf-8", errors="replace") != cand_tex:
                entry_path.write_text(cand_tex, encoding="utf-8")
                compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
                audit_res = _safe_audit(work_dir, entry)
                score = scoring.compute_score(compile_res, guard, policy, page_budget)
                defects = scoring.extract_defects(compile_res)

            page_urls, pdf_url = _archive_round_artifacts(
                req.sample,
                next_round_no,
                compile_res.get("pages", []),
                compile_res.get("pdfPath"),
            )
            final_diff = scoring.make_unified_diff(prev_tex, cand_tex, fromfile=f"R{next_round_no - 1}", tofile=f"R{next_round_no}")

            events.append(
                {
                    "type": "accepted",
                    "attempt": best_valid["attempt"],
                    "name": cand_name,
                    "source": proposal.get("source", req.mode),
                    "summary": proposal.get("summary", ""),
                    "steps": proposal.get("steps"),
                    "durationMs": proposal.get("durationMs"),
                    "instruction": req.instruction.strip() or None,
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
                "pdfUrl": pdf_url,
                "score": score,
                "guard": guard,
                "policy": policy,
                "audit": audit_res,
                "events": events,
            }
            rounds.append(new_round)
            state["currentRound"] = next_round_no
            _save_state(req.sample, state)
            return state

        entry_path.write_text(prev_tex, encoding="utf-8")
        prev_events = prev_round.setdefault("events", [])
        prev_events.extend(events)
        prev_events.append(
            {
                "type": "no_candidate",
                "message": "本轮未产生新的合规修改（已无更多预设，或实时修改未变动/均未通过门禁）。",
            }
        )
        _save_state(req.sample, state)
        return state
    finally:
        tracker.finish(req.sample, "完成")


@app.post("/api/edit")
def api_edit(req: EditRequest) -> dict[str, Any]:
    """在线编辑源码并强制过 Guard / Policy 门禁后重编译，推进新轮次或记录红牌拦截。"""
    sample_dir, source = _resolve_sample(req.sample)
    state = _load_state(req.sample)
    new_tex = req.tex.replace("\r\n", "\n")

    if state is None or not state.get("rounds"):
        if source == "project":
            meta = _load_meta(sample_dir)
            entry = meta.get("entry", "main.tex")
            (sample_dir / entry).write_text(new_tex, encoding="utf-8")
            compiled = _compile_baseline(req.sample)
            compiled["editOutcome"] = {"accepted": True, "blocked": False, "message": "已保存源码并完成 R0 基线编译。"}
            return compiled
        raise HTTPException(status_code=400, detail="请先点击「编译原稿」建立 R0 基线，再在线编辑源码。")

    rounds: list[dict[str, Any]] = state["rounds"]
    r0_tex: str = rounds[0]["tex"]
    prev_round = rounds[-1]
    prev_tex: str = prev_round["tex"]
    if new_tex == prev_tex:
        state["editOutcome"] = {"accepted": True, "blocked": False, "unchanged": True, "message": "源码未发生修改。"}
        return state

    next_round_no = len(rounds)
    entry = state.get("entry", "main.tex")
    page_budget = state.get("pageBudget")
    work_dir = _work_dir_for(req.sample, _load_meta(sample_dir))
    entry_path = work_dir / entry
    edit_label = (req.label or "手动修订").strip()[:24] or "手动修订"
    cand_diff = scoring.make_unified_diff(prev_tex, new_tex, fromfile=f"R{next_round_no - 1}", tofile=f"R{next_round_no}")

    try:
        check_res = bridge_client.check_candidate(r0_tex, prev_tex, new_tex)
    except bridge_client.BridgeError as exc:
        raise HTTPException(status_code=500, detail=f"门禁检查失败：{exc}") from exc

    guard = check_res.get("guard", {"ok": True, "lost": []})
    policy = check_res.get("policy", {"ok": True, "violations": []})

    if not guard.get("ok") or not policy.get("ok"):
        reasons = _build_gate_reasons(guard, policy)
        prev_round.setdefault("events", []).append(
            {
                "type": "blocked",
                "attempt": len(prev_round.get("events") or []) + 1,
                "name": f"编辑校验：{edit_label}",
                "source": "manual",
                "reasons": reasons,
                "diff": cand_diff,
            }
        )
        _save_state(req.sample, state)
        state["editOutcome"] = {
            "accepted": False,
            "blocked": True,
            "reasons": reasons,
            "message": f"安全门禁已拦截本次修改（触发 {len(reasons)} 条红线）。",
        }
        return state

    entry_path.write_text(new_tex, encoding="utf-8")
    try:
        compile_res = bridge_client.compile_project(work_dir, entry=entry, clean=False)
    except bridge_client.BridgeError as exc:
        entry_path.write_text(prev_tex, encoding="utf-8")
        raise HTTPException(status_code=500, detail=f"重编译失败：{exc}") from exc

    if not compile_res.get("ok"):
        entry_path.write_text(prev_tex, encoding="utf-8")
        reasons = [
            {"kind": "compile", "id": "compile-error", "line": e.get("line"), "message": e.get("message", "编译失败")}
            for e in (compile_res.get("errors") or [{"line": None, "message": "LaTeX 编译未通过"}])
        ]
        prev_round.setdefault("events", []).append(
            {
                "type": "blocked",
                "attempt": len(prev_round.get("events") or []) + 1,
                "name": f"编辑编译：{edit_label}",
                "source": "manual",
                "reasons": reasons,
                "diff": cand_diff,
            }
        )
        _save_state(req.sample, state)
        state["editOutcome"] = {
            "accepted": False,
            "blocked": True,
            "reasons": reasons,
            "message": "源码编译未通过，已自动回退到上一合法版本。",
        }
        return state

    audit_res = _safe_audit(work_dir, entry)
    score = scoring.compute_score(compile_res, guard, policy, page_budget)
    defects = scoring.extract_defects(compile_res)
    page_urls, pdf_url = _archive_round_artifacts(
        req.sample,
        next_round_no,
        compile_res.get("pages", []),
        compile_res.get("pdfPath"),
    )

    new_round = {
        "round": next_round_no,
        "label": f"R{next_round_no} {edit_label}",
        "tex": new_tex,
        "diff": cand_diff,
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
        "pdfUrl": pdf_url,
        "score": score,
        "guard": guard,
        "policy": policy,
        "audit": audit_res,
        "events": [
            {
                "type": "accepted",
                "attempt": 1,
                "name": f"在线修订：{edit_label}",
                "source": "manual",
            }
        ],
    }
    rounds.append(new_round)
    state["currentRound"] = next_round_no
    _save_state(req.sample, state)
    state["editOutcome"] = {"accepted": True, "blocked": False, "message": f"已通过门禁并生成 R{next_round_no}。"}
    return state


def _start_dsh_turn(sample: str, user_message: str) -> dict[str, Any]:
    sample_dir, _source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    state = _load_state(sample)
    if state is None or not state.get("rounds"):
        state = _compile_baseline(sample)

    rounds = state["rounds"]
    r0_tex = rounds[0]["tex"]
    cur_round = rounds[-1]
    work_dir = _work_dir_for(sample, meta)
    entry = state.get("entry", "main.tex")
    try:
        info = live_manager.send_message(
            sample=sample,
            runs_dir=RUNS_DIR,
            work_dir=work_dir,
            entry=entry,
            r0_tex=r0_tex,
            base_tex=cur_round["tex"],
            defects=cur_round.get("defects") or scoring.extract_defects(cur_round["compile"]),
            audit=cur_round.get("audit"),
            message=user_message,
            sync_checkpoint=_sync_checkpoint,
        )
    except fixer.FixerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**info, "state": state}


@app.post("/api/chat/send")
def api_chat_send(req: ChatSendRequest) -> dict[str, Any]:
    """向本机 DSH 发送一条对话指令（自动延续 --session-id 上下文）。"""
    return _start_dsh_turn(req.sample, req.message)


@app.get("/api/chat/history/{sample}")
def api_chat_history(sample: str) -> dict[str, Any]:
    _resolve_sample(sample)
    return live_manager.history(sample, RUNS_DIR)


@app.post("/api/chat/reset/{sample}")
def api_chat_reset(sample: str) -> dict[str, Any]:
    _resolve_sample(sample)
    return live_manager.reset(sample, RUNS_DIR)


@app.get("/api/chat/stream/{sample}")
def api_chat_stream(sample: str) -> StreamingResponse:
    """SSE 实时推送 DSH 多轮对话流、思考/插件工具调用、源码同步与 PDF 检查点。"""
    _resolve_sample(sample)
    return StreamingResponse(
        live_manager.subscribe(sample, RUNS_DIR),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/chat/stop/{sample}")
def api_chat_stop(sample: str) -> dict[str, Any]:
    _resolve_sample(sample)
    stopped = live_manager.stop(sample)
    return {"ok": True, "stopped": stopped}


@app.post("/api/live/start")
def api_live_start(req: LiveStartRequest) -> dict[str, Any]:
    """兼容接口：等价于发送一条实时排版指令至 DSH 对话通道。"""
    return _start_dsh_turn(req.sample, req.instruction)


@app.get("/api/live/stream/{sample}")
def api_live_stream(sample: str) -> StreamingResponse:
    _resolve_sample(sample)
    return StreamingResponse(
        live_manager.subscribe(sample, RUNS_DIR),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/live/stop/{sample}")
def api_live_stop(sample: str) -> dict[str, Any]:
    _resolve_sample(sample)
    stopped = live_manager.stop(sample)
    return {"ok": True, "stopped": stopped}


@app.get("/api/live/status/{sample}")
def api_live_status(sample: str) -> dict[str, Any]:
    _resolve_sample(sample)
    return live_manager.status(sample, RUNS_DIR)


@app.get("/api/watch/stream/{sample}")
def api_watch_stream(sample: str) -> StreamingResponse:
    """方式 B：SSE 实时监听已挂载的外部本机论文目录（联动 DSH Desktop / 外部 CLI）。"""
    sample_dir, _source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    linked_dir = meta.get("linkedDir")
    if not linked_dir:
        raise HTTPException(status_code=400, detail="当前项目不是外部挂载监听目录。")
    target_dir = Path(str(linked_dir)).resolve()
    if not target_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"外部挂载目录不存在：{target_dir}")

    state = _load_state(sample)
    entry = meta.get("entry", "main.tex")
    entry_path = target_dir / entry
    cur_tex = entry_path.read_text(encoding="utf-8", errors="replace") if entry_path.is_file() else ""
    r0_tex = (state["rounds"][0]["tex"] if state and state.get("rounds") else cur_tex)
    return StreamingResponse(
        watch_linked_directory_sse(
            sample=sample,
            linked_dir=target_dir,
            entry=entry,
            r0_tex=r0_tex,
            initial_tex=cur_tex,
            sync_checkpoint=_sync_checkpoint,
            is_live_running=lambda s: bool(live_manager.status(s).get("running")),
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/watch/sync/{sample}")
def api_watch_sync(sample: str) -> dict[str, Any]:
    """手动立即同步一次外部挂载目录的最新磁盘改动与编译产物。"""
    sample_dir, _source = _resolve_sample(sample)
    meta = _load_meta(sample_dir)
    if not meta.get("linkedDir"):
        raise HTTPException(status_code=400, detail="当前项目不是外部挂载监听目录。")
    updated = _sync_checkpoint(sample, "手动同步外部目录", [])
    return updated or _load_state(sample) or _empty_state(sample, sample_dir, "linked")


@app.post("/api/rollback")
def api_rollback(req: RollbackRequest) -> dict[str, Any]:
    sample_dir, _source = _resolve_sample(req.sample)
    meta = _load_meta(sample_dir)
    state = _load_state(req.sample)
    if state is None or not state.get("rounds"):
        raise HTTPException(status_code=400, detail="当前没有可回滚的编译记录。")

    rounds: list[dict[str, Any]] = state["rounds"]
    if req.round < 0 or req.round >= len(rounds):
        raise HTTPException(status_code=400, detail=f"无效的回滚轮次：R{req.round}")

    target_round = rounds[req.round]
    work_dir = _work_dir_for(req.sample, meta)
    entry_path = work_dir / state.get("entry", "main.tex")
    entry_path.write_text(target_round["tex"], encoding="utf-8")

    for dropped in range(req.round + 1, len(rounds)):
        dropped_dir = _run_dir(req.sample) / "rounds" / f"r{dropped}"
        if dropped_dir.exists():
            shutil.rmtree(dropped_dir, ignore_errors=True)

    state["rounds"] = rounds[: req.round + 1]
    state["currentRound"] = req.round
    _save_state(req.sample, state)
    return state


@app.get("/api/export/{sample}/pdf")
def api_export_pdf(sample: str, round: int | None = Query(default=None)) -> FileResponse:
    _resolve_sample(sample)
    state = _load_state(sample)
    if state is None or not state.get("rounds"):
        raise HTTPException(status_code=404, detail="当前项目尚未编译出 PDF。")
    rounds = state["rounds"]
    idx = len(rounds) - 1 if round is None else round
    if idx < 0 or idx >= len(rounds):
        raise HTTPException(status_code=400, detail=f"无效的轮次编号：R{idx}")
    pdf_path = _run_dir(sample) / "rounds" / f"r{idx}" / "paper.pdf"
    if not pdf_path.is_file():
        raise HTTPException(status_code=404, detail=f"R{idx} 未归档可用 PDF 文件，请重新编译。")
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"{sample}-R{idx}.pdf",
    )


@app.get("/api/export/{sample}/tex")
def api_export_tex(sample: str, round: int | None = Query(default=None)) -> Response:
    sample_dir, source = _resolve_sample(sample)
    state = _load_state(sample) or _empty_state(sample, sample_dir, source)
    rounds = state.get("rounds") or []
    if rounds:
        idx = len(rounds) - 1 if round is None else round
        if idx < 0 or idx >= len(rounds):
            raise HTTPException(status_code=400, detail=f"无效的轮次编号：R{idx}")
        tex_content = rounds[idx]["tex"]
        download_name = f"{sample}-R{idx}.tex"
    else:
        tex_content = state.get("sourceTex", "")
        download_name = f"{sample}-source.tex"
    return Response(
        content=tex_content.encode("utf-8"),
        media_type="application/x-tex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
    )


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
