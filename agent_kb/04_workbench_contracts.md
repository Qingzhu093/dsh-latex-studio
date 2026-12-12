# 04 — `v0.5` 工作台接口契约（MVP 精简版）

> 前后端并行开发的**唯一约定**。字段改名或新增，先改这里并通知相关负责人。
> 原先的"完整版"契约（SyncTeX、latexdiff、5 维评分、DSH 监听等）已随任务裁剪移出范围，见 [05_task_cards.md §6](./05_task_cards.md)。

---

## 1. Node 桥接脚本 `bridge/bridge.mjs`（只有两个命令）

**铁律**：stdout 只打印**一行**合法 JSON；调试信息写 stderr。路径一律传绝对路径。

### 1.1 `compile`

```text
node bridge/bridge.mjs compile --dir <绝对路径> --entry main.tex
```

输出：

```json
{
  "ok": true,
  "pageCount": 2,
  "pages": ["D:\\...\\.latex-studio\\pages\\page-001.png", "D:\\...\\page-002.png"],
  "errors": [],
  "overfull": [{ "line": 31, "amountPt": 42.1 }],
  "missingCitations": []
}
```

内部调用：`lib/core/compile.js` 的 `build()`，`lib/core/render.js` 的 `renderPages()`。字段挑选自它们已有的返回值（见 `docs/INTERFACES.md` §2、§3、§8），桥接只做"挑选与改名"，不新增逻辑。编译失败时 `ok` 为 `false`，`errors` 里有 `{line, message}`。

### 1.2 `check`

```text
node bridge/bridge.mjs check --base <R0.tex> --before <上一轮.tex> --after <候选.tex>
```

输出：

```json
{
  "guard":  { "ok": true,  "lost": [] },
  "policy": { "ok": false, "violations": [
    { "id": "resizebox", "line": 34, "message": "使用了 \\resizebox 暴力缩放……", "hint": "改用 tabularx……" }
  ]}
}
```

内部调用：`guard.js` 的 `snapshot(base)` 与 `verifySnapshot(...)`（`lost` 来自 `protectedLost`）；`policy.js` 的 `checkPolicy(before, after)`。

> 真实存在的 Policy 规则 id 只有五个：`resizebox`、`bare-vspace`、`newpage-abuse`、`tiny-font`、`scriptsize-font`。

---

## 2. HTTP 接口（FastAPI，默认 `127.0.0.1:8765`）

| 方法 路径 | 请求 | 返回 | 说明 |
| :--- | :--- | :--- | :--- |
| `GET /api/samples` | — | `[{id, name, description}]` | 列出 `demos/*/meta.json` |
| `GET /api/state?sample=ID` | — | 状态（见下） | 没编译过则 `rounds` 为空 |
| `POST /api/compile` | `{sample}` | 状态 | 重置并编译原稿，得到 R0 |
| `POST /api/fix` | `{sample, mode}`，`mode` 为 `"preset"` 或 `"llm"` | 状态 | 修一轮；可能新增一轮，也可能只新增事件 |
| `POST /api/rollback` | `{sample, round}` | 状态 | 恢复到某一轮并丢弃其后的轮次 |

静态文件：`/` → `workbench/web/`；`/fixtures/mock_state.json`；`/files/<sample>/rounds/r<N>/page-001.png`。

出错时统一返回 HTTP 200 以外的状态码，并带 `{"error": "中文提示"}`；前端直接把它显示给用户。

### 状态对象

```json
{
  "sample": "wide_table",
  "pageBudget": 2,
  "currentRound": 2,
  "rounds": [
    {
      "round": 0,
      "label": "R0 原稿",
      "tex": "\\documentclass{article}...",
      "diff": "",
      "compile": {
        "ok": true,
        "pageCount": 2,
        "errors": [],
        "overfull": [{ "line": 31, "amountPt": 42.1 }, { "line": 48, "amountPt": 18.4 }],
        "missingCitations": []
      },
      "pages": ["/files/wide_table/rounds/r0/page-001.png", "/files/wide_table/rounds/r0/page-002.png"],
      "score": {
        "total": 80,
        "items": [
          { "name": "Overfull 溢出", "delta": -10, "detail": "第 31 行超出 42.1pt" },
          { "name": "Overfull 溢出", "delta": -10, "detail": "第 48 行超出 18.4pt" }
        ]
      },
      "guard":  { "ok": true, "lost": [] },
      "policy": { "ok": true, "violations": [] },
      "events": []
    },
    {
      "round": 1,
      "label": "R1 改用 tabularx",
      "tex": "...",
      "diff": "--- before\n+++ after\n@@ ...",
      "compile": { "ok": true, "pageCount": 2, "errors": [], "overfull": [{ "line": 48, "amountPt": 18.4 }], "missingCitations": [] },
      "pages": ["/files/wide_table/rounds/r1/page-001.png"],
      "score": { "total": 90, "items": [{ "name": "Overfull 溢出", "delta": -10, "detail": "第 48 行超出 18.4pt" }] },
      "guard":  { "ok": true, "lost": [] },
      "policy": { "ok": true, "violations": [] },
      "events": [
        { "type": "blocked", "attempt": 1, "name": "尝试1：用 resizebox 压缩表格",
          "reasons": [{ "kind": "policy", "id": "resizebox", "line": 34, "message": "使用了 \\resizebox 暴力缩放……" }] },
        { "type": "accepted", "attempt": 2, "name": "尝试2：改用 tabularx" }
      ]
    }
  ]
}
```

约定：

- `rounds[i].round === i`；`R0` 的 `diff` 为空字符串。
- `events` 属于**产生该轮的那次"修一轮"**；`blocked.reasons[].kind` 为 `"policy"` 或 `"guard"`。
- 若"修一轮"全部尝试都失败，**不新增轮次**，而是把一条 `{"type":"no_candidate"}` 事件放进**当前最后一轮**的 `events`（追加在末尾）。

---

## 3. 前端模块约定

- 每个面板文件导出 `render(container, state, roundIndex)`，由 `main.js` 在"数据更新 / 切换轮次"时调用。
- 加 URL 参数 `?mock=1` 时，`api.js` 的 `getState` 读取 `/fixtures/mock_state.json`。
- 只使用原生 ES module；样式用 Tailwind CDN；第三方组件仅 `diff2html` 与 `img-comparison-slider`。
