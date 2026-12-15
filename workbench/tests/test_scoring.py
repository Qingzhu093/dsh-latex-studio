import sys
from copy import deepcopy
from pathlib import Path

import pytest

# pytest 的命令行入口会将测试目录加入搜索路径；模块位于仓库根目录下。
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from workbench.scoring import compute_score, extract_defects, make_unified_diff


@pytest.fixture
def compiled():
    return {"ok": True, "pageCount": 2, "errors": [], "overfull": [], "missingCitations": []}


def score(compiled, *, lost=(), violations=(), budget=2):
    return compute_score(compiled, {"ok": not lost, "lost": list(lost)},
                         {"ok": not violations, "violations": list(violations)}, budget)


def test_clean(compiled):
    assert score(compiled) == {"total": 100, "items": []}
    assert extract_defects(compiled) == []


@pytest.mark.parametrize("ok, errors", [(False, []), (True, [{"line": 9, "message": "错误"}])])
def test_compile_failure_short_circuits(compiled, ok, errors):
    compiled.update(ok=ok, errors=errors, missingCitations=["unresolved"])
    result = score(compiled, lost=["cite:lost"], budget=0)
    assert result["total"] == 0
    item, = result["items"]
    assert (item["name"], item["delta"]) == ("编译失败", -100)
    assert "编译" in item["detail"]


def test_demo_overfull(compiled):
    compiled["overfull"] = [{"line": 31, "amountPt": 42.1}, {"line": 48, "amountPt": 18.4}]
    assert score(compiled) == {"total": 80, "items": [
        {"name": "Overfull 溢出", "delta": -10, "detail": "第 31 行超出 42.1pt"},
        {"name": "Overfull 溢出", "delta": -10, "detail": "第 48 行超出 18.4pt"},
    ]}


@pytest.mark.parametrize("field, entries, cap", [
    ("overfull", [{"line": i, "amountPt": 3} for i in range(1, 7)], 4),
    ("missingCitations", ["a", "b", "c", "d", "e"], 3),
])
def test_caps_apply_only_to_score(compiled, field, entries, cap):
    compiled[field] = entries
    result = score(compiled)
    assert result["total"] == 100 - cap * 10
    assert [item["delta"] for item in result["items"]] == [-10] * cap
    assert len(extract_defects(compiled)) == len(entries)


def test_lost_key(compiled):
    result = score(compiled, lost=["cite:paper"])
    assert result["total"] == 75
    item, = result["items"]
    assert item["delta"] == -25 and "cite:paper" in item["detail"]


def test_policy_violations(compiled):
    violations = [{"id": "resizebox", "line": 34, "message": "使用了暴力缩放", "hint": "改用 tabularx"},
                  {"id": "tiny-font", "line": 50, "message": "字号过小", "hint": "调整表格布局"}]
    result = score(compiled, violations=violations)
    assert result["total"] == 70
    assert [item["delta"] for item in result["items"]] == [-15, -15]
    for item, violation in zip(result["items"], violations, strict=True):
        assert violation["message"] in item["detail"]
        assert str(violation["line"]) in item["detail"]


@pytest.mark.parametrize("budget, total, excess_pages", [(None, 100, 0), (3, 100, 0),
                                                         (1, 90, 1), (0, 80, 2)])
def test_page_budget(compiled, budget, total, excess_pages):
    result = score(compiled, budget=budget)
    assert result["total"] == total
    assert [item["delta"] for item in result["items"]] == [-10] * excess_pages


def test_zero_floor_and_input_preservation(compiled):
    compiled["overfull"] = [{"line": 31, "amountPt": 42.1}]
    guard = {"ok": False, "lost": ["cite:a", "cite:b", "label:c"]}
    policy = {"ok": False, "violations": [{"id": "tiny-font", "line": 50, "message": "字号过小"}]}
    original = deepcopy((compiled, guard, policy))
    result = compute_score(compiled, guard, policy, 1)
    assert result["total"] == 0
    assert sum(item["delta"] for item in result["items"]) == -110
    extract_defects(compiled)
    assert (compiled, guard, policy) == original


def test_defect_contract(compiled):
    compiled.update(errors=[{"line": 9, "message": "Undefined control sequence"}],
                    overfull=[{"line": 31, "amountPt": 42.1}, {"line": None, "amountPt": 2}],
                    missingCitations=["knuth"], missingRefs=["fig:ignored"])
    assert extract_defects(compiled) == [
        {"kind": "error", "line": 9, "message": "Undefined control sequence"},
        {"kind": "overfull", "line": 31, "message": "第 31 行超出 42.1pt"},
        {"kind": "overfull", "line": None, "message": "行号未知，超出 2pt"},
        {"kind": "missing-citation", "line": None, "message": "未能解析引用「knuth」"},
    ]


def test_diff():
    assert make_unified_diff("甲\n乙\n", "甲\n丙\n", "R0.tex", "R1.tex") == (
        "--- R0.tex\n+++ R1.tex\n@@ -1,2 +1,2 @@\n 甲\n-乙\n+丙\n"
    )
    assert make_unified_diff("相同", "相同") == ""


def test_diff_missing_final_newline():
    assert make_unified_diff("甲", "甲\n") == (
        "--- before\n+++ after\n@@ -1 +1 @@\n-甲\n\\ No newline at end of file\n+甲\n"
    )
