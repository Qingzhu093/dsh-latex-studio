"""project_io 与 templates_catalog 单元测试。"""

from __future__ import annotations

import base64
import io
import sys
import tempfile
import zipfile
from pathlib import Path

WORKBENCH_DIR = Path(__file__).resolve().parent.parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

import project_io  # noqa: E402
import templates_catalog  # noqa: E402


def test_starter_templates_build() -> None:
    starters = templates_catalog.list_starter_templates()
    ids = {s["id"] for s in starters}
    assert {"ctexart_cn", "ieee_twocol", "article_en"}.issubset(ids)

    spec, files = templates_catalog.build_template_files("ctexart_cn", title="测试_标题&100%", author="甲_乙")
    assert spec["kernelId"] == "ctexart"
    assert "main.tex" in files and "refs.bib" in files
    assert r"测试\_标题\&100\%" in files["main.tex"]
    assert r"\documentclass[11pt,a4paper]{ctexart}" in files["main.tex"]


def test_import_single_tex_gbk() -> None:
    src = "\\documentclass{ctexart}\n\\begin{document}\n中文GBK测试\n\\end{document}\n".encode("gb18030")
    with tempfile.TemporaryDirectory() as tmp:
        info = project_io.write_imported_project(Path(tmp), "demo_cn.tex", src)
        assert info["entry"] == "demo_cn.tex"
        assert info["fileCount"] == 1
        assert "中文GBK测试" in (Path(tmp) / "demo_cn.tex").read_text(encoding="utf-8")


def test_import_zip_strip_root_and_detect_entry() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("pkg-root/sections/intro.tex", "\\section{Intro}\n")
        zf.writestr("pkg-root/paper.tex", "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}\n")
        zf.writestr("pkg-root/refs.bib", "@article{k,title={T},year={2025}}\n")
    with tempfile.TemporaryDirectory() as tmp:
        info = project_io.write_imported_project(Path(tmp), "pkg.zip", buf.getvalue())
        assert info["entry"] == "paper.tex"
        assert info["fileCount"] == 3
        assert (Path(tmp) / "sections" / "intro.tex").is_file()


def test_import_zip_rejects_zip_slip() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.tex", "bad")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            project_io.write_imported_project(Path(tmp), "evil.zip", buf.getvalue())
            raise AssertionError("应拒绝越界压缩包")
        except project_io.ImportProjectError:
            pass


def test_decode_base64_data_uri() -> None:
    raw = b"hello tex"
    uri = "data:application/x-tex;base64," + base64.b64encode(raw).decode("ascii")
    assert project_io.decode_base64_payload(uri) == raw


if __name__ == "__main__":
    test_starter_templates_build()
    test_import_single_tex_gbk()
    test_import_zip_strip_root_and_detect_entry()
    test_import_zip_rejects_zip_slip()
    test_decode_base64_data_uri()
    print("test_project_io: 5/5 passed")
