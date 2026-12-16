"""WS-3 修复引擎单元测试。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

WORKBENCH_DIR = Path(__file__).resolve().parent.parent
if str(WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(WORKBENCH_DIR))

from fixer import FixerError, propose_fix  # noqa: E402


def test_preset_returns_candidates_and_none_when_exhausted(tmp_path: Path) -> None:
    presets_dir = tmp_path / "presets"
    presets_dir.mkdir()
    (presets_dir / "a.tex").write_text("TEX_A", encoding="utf-8")
    (presets_dir / "b.tex").write_text("TEX_B", encoding="utf-8")
    (presets_dir / "presets.json").write_text(
        json.dumps(
            {
                "rounds": {
                    "1": [
                        {"name": "尝试1：resizebox", "file": "a.tex"},
                        {"name": "尝试2：tabularx", "file": "b.tex"},
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    c1 = propose_fix(tmp_path, round_no=1, attempt=1, tex="ORIG", defects=[], mode="preset")
    assert c1 == {"tex": "TEX_A", "name": "尝试1：resizebox", "source": "preset"}

    c2 = propose_fix(tmp_path, round_no=1, attempt=2, tex="ORIG", defects=[], mode="preset")
    assert c2 == {"tex": "TEX_B", "name": "尝试2：tabularx", "source": "preset"}

    assert propose_fix(tmp_path, round_no=1, attempt=3, tex="ORIG", defects=[], mode="preset") is None
    assert propose_fix(tmp_path, round_no=2, attempt=1, tex="ORIG", defects=[], mode="preset") is None


def test_preset_raises_when_file_missing(tmp_path: Path) -> None:
    presets_dir = tmp_path / "presets"
    presets_dir.mkdir()
    (presets_dir / "presets.json").write_text(
        json.dumps({"rounds": {"1": [{"name": "缺失", "file": "nope.tex"}]}}),
        encoding="utf-8",
    )
    with pytest.raises(FixerError, match="找不到预设补丁"):
        propose_fix(tmp_path, round_no=1, attempt=1, tex="ORIG", defects=[], mode="preset")


def test_llm_requires_api_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(FixerError, match="LLM_API_KEY"):
        propose_fix(tmp_path, round_no=1, attempt=1, tex="ORIG", defects=[], mode="llm")
