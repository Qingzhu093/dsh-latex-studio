from difflib import unified_diff


def _overfull_message(box: dict) -> str:
    location = f"第 {box['line']} 行" if box["line"] is not None else "行号未知，"
    if box["amountPt"] is None:
        return f"{location}超出版心"
    return f"{location}超出 {box['amountPt']}pt"


def _citation_message(key: str) -> str:
    return f"未能解析引用「{key}」"


def compute_score(compile_result: dict, guard: dict, policy: dict, page_budget: int | None) -> dict:
    """按工作台规则逐项扣分，返回最低为零的总分及中文扣分明细。"""
    if not compile_result["ok"] or compile_result["errors"]:
        return {"total": 0, "items": [
            {"name": "编译失败", "delta": -100, "detail": "文稿编译失败，本轮得分为零。"}
        ]}

    items = []

    def deduct(name: str, delta: int, detail: str) -> None:
        items.append({"name": name, "delta": delta, "detail": detail})

    for box in compile_result["overfull"][:4]:
        deduct("Overfull 溢出", -10, _overfull_message(box))
    for key in compile_result["missingCitations"][:3]:
        deduct("未解析引用", -10, _citation_message(key))
    for key in guard["lost"]:
        deduct("受保护键丢失", -25, f"文稿中丢失了受保护的键「{key}」")
    for violation in policy["violations"]:
        line = violation["line"]
        location = f"第 {line} 行" if line is not None else "行号未知"
        deduct("排版违规", -15, f"{location}违反规则 {violation['id']}：{violation['message']}")
    if page_budget is not None:
        for page in range(page_budget + 1, compile_result["pageCount"] + 1):
            deduct("超出页数预算", -10, f"第 {page} 页超出了 {page_budget} 页的预算")

    return {"total": max(0, 100 + sum(item["delta"] for item in items)), "items": items}


def extract_defects(compile_result: dict) -> list[dict]:
    """列出全部编译错误、溢出和未解析引用；没有源文件行号时返回 None。"""
    defects = [
        {"kind": "error", "line": error["line"], "message": error["message"]}
        for error in compile_result["errors"]
    ]
    for box in compile_result["overfull"]:
        defects.append({"kind": "overfull", "line": box["line"], "message": _overfull_message(box)})
    for key in compile_result["missingCitations"]:
        defects.append({"kind": "missing-citation", "line": None, "message": _citation_message(key)})
    return defects


def make_unified_diff(old: str, new: str, fromfile: str = "before", tofile: str = "after") -> str:
    """生成统一格式的文本差异，标出末行缺少的换行；相同文本返回空串。"""
    lines = unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                         fromfile=fromfile, tofile=tofile)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines)
