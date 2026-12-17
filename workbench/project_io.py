"""用户工程安全导入工具（支持单个 .tex 文件或完整 .zip 模板压缩包）。

不引入任何第三方 Python 依赖，仅用标准库完成：
- 防 Zip-Slip 路径穿越与解压体积/文件数上限保护；
- 单顶层目录自动剥壳；
- 智能探测包含 \\documentclass 与 \\begin{document} 的主入口 .tex 文件。
"""

from __future__ import annotations

import base64
import io
import re
import time
import zipfile
from pathlib import Path

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB 原始上传上限
MAX_UNZIP_BYTES = 35 * 1024 * 1024   # 35 MB 解压总上限
MAX_ZIP_FILES = 250

_DOC_CLASS_RE = re.compile(r"\\documentclass(?:\[[^\]]*\])?\{[^}]+\}")
_BEGIN_DOC_RE = re.compile(r"\\begin\{document\}")
_PREFERRED_ENTRIES = ("main.tex", "paper.tex", "thesis.tex", "manuscript.tex", "document.tex")


class ImportProjectError(ValueError):
    """项目导入校验失败时抛出的中文异常。"""


def slugify_project_id(raw_name: str, prefix: str = "proj") -> str:
    """生成仅含安全字符且唯一的用户项目 ID。"""
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(raw_name or "").strip()).strip("_").lower()
    if not stem:
        stem = prefix
    stem = stem[:28]
    stamp = time.strftime("%H%M%S")
    suffix = f"{int(time.time() * 1000) % 1000:03d}"
    return f"u_{stem}_{stamp}{suffix}"


def decode_base64_payload(content_b64: str) -> bytes:
    """安全解码前端传入的 Base64 文件载荷（兼容 data URI 前缀）。"""
    raw = str(content_b64 or "").strip()
    if not raw:
        raise ImportProjectError("上传文件内容为空。")
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise ImportProjectError("文件 Base64 编码无效，请重新选择文件。") from exc
    if not data:
        raise ImportProjectError("上传文件内容为空。")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ImportProjectError(f"上传文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB 限制。")
    return data


def _safe_rel_parts(member_name: str) -> list[str] | None:
    """校验压缩包内部路径安全性，拦截绝对路径、盘符、.. 逃逸与系统垃圾目录。"""
    normalized = member_name.replace("\\", "/").strip()
    if not normalized or normalized.startswith("/") or normalized.startswith("~"):
        raise ImportProjectError(f"压缩包包含非法绝对路径：{member_name}")
    parts = [p for p in normalized.split("/") if p and p != "."]
    if not parts:
        return None
    if any(p == ".." or ":" in p for p in parts):
        raise ImportProjectError(f"压缩包包含危险越界路径：{member_name}")
    if parts[0] in ("__MACOSX", ".git") or any(p == ".DS_Store" for p in parts):
        return None
    return parts


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    """检测 Unix 符号链接条目，防止解压后指向宿主机任意路径。"""
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def detect_entry_tex(project_dir: Path) -> str:
    """在项目目录中自动定位主入口 .tex 文件（返回相对 POSIX 路径）。"""
    candidates: list[tuple[int, int, str]] = []
    for path in project_dir.rglob("*.tex"):
        if not path.is_file():
            continue
        rel = path.relative_to(project_dir).as_posix()
        parts = rel.split("/")
        if any(p.startswith(".") or p in ("build", "auxfiles", "presets") for p in parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        has_cls = bool(_DOC_CLASS_RE.search(text))
        has_begin = bool(_BEGIN_DOC_RE.search(text))
        name_lower = path.name.lower()
        name_rank = _PREFERRED_ENTRIES.index(name_lower) if name_lower in _PREFERRED_ENTRIES else 50
        # 分数越低优先级越高：同时具备 \documentclass + \begin{document} 的顶层常见入口最优先
        priority = (
            0 if (has_cls and has_begin) else (10 if has_cls else 20),
            len(parts),
            name_rank,
        )
        candidates.append((priority[0] * 100 + priority[1] * 10 + priority[2], len(rel), rel))

    if not candidates:
        raise ImportProjectError("压缩包中未找到任何 .tex 源文件，请确认上传的是有效的 LaTeX 模板或论文。")
    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    return candidates[0][2]


def write_imported_project(target_dir: Path, filename: str, payload: bytes) -> dict[str, object]:
    """将上传的 .tex 或 .zip 写入目标目录，返回入口文件与文件统计。"""
    safe_name = Path(filename or "main.tex").name
    ext = Path(safe_name).suffix.lower()
    target_dir.mkdir(parents=True, exist_ok=True)

    if ext == ".tex":
        entry_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", safe_name) or "main.tex"
        if not entry_name.lower().endswith(".tex"):
            entry_name += ".tex"
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError:
            text = payload.decode("gb18030", errors="replace")
        (target_dir / entry_name).write_text(text, encoding="utf-8")
        return {
            "entry": entry_name,
            "fileCount": 1,
            "kind": "tex",
        }

    if ext != ".zip":
        raise ImportProjectError("仅支持上传 .tex 源文件或 .zip 模板压缩包。")

    try:
        zf = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise ImportProjectError("无法解析 .zip 压缩包，请确认文件完整未损坏。") from exc

    with zf:
        valid_entries: list[tuple[zipfile.ZipInfo, list[str]]] = []
        total_size = 0
        for info in zf.infolist():
            if info.is_dir():
                continue
            if _is_zip_symlink(info):
                raise ImportProjectError(f"压缩包包含符号链接条目，已拒绝：{info.filename}")
            parts = _safe_rel_parts(info.filename)
            if not parts:
                continue
            total_size += info.file_size
            if total_size > MAX_UNZIP_BYTES:
                raise ImportProjectError(f"压缩包解压后超过 {MAX_UNZIP_BYTES // (1024 * 1024)} MB 上限。")
            valid_entries.append((info, parts))
            if len(valid_entries) > MAX_ZIP_FILES:
                raise ImportProjectError(f"压缩包内文件数量超过 {MAX_ZIP_FILES} 个上限。")

        if not valid_entries:
            raise ImportProjectError("压缩包中没有任何可用文件。")

        # 若全部文件共处一个顶层目录（如 my-template/main.tex），自动剥壳一层
        top_names = {parts[0] for _info, parts in valid_entries}
        strip_top = len(top_names) == 1 and all(len(parts) > 1 for _info, parts in valid_entries)

        root_resolved = target_dir.resolve()
        written_count = 0
        for info, parts in valid_entries:
            rel_parts = parts[1:] if strip_top else parts
            dest = (root_resolved / Path(*rel_parts)).resolve()
            if root_resolved not in dest.parents and dest != root_resolved:
                raise ImportProjectError(f"解压路径越出安全目录：{info.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = zf.read(info)
            # 对 .tex / .bib 文件统一规范为 UTF-8（兼容 GBK 中文模板）
            if dest.suffix.lower() in (".tex", ".bib"):
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = data.decode("gb18030", errors="replace")
                dest.write_text(text, encoding="utf-8")
            else:
                dest.write_bytes(data)
            written_count += 1

    entry = detect_entry_tex(target_dir)
    return {
        "entry": entry,
        "fileCount": written_count,
        "kind": "zip",
    }
