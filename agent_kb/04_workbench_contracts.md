# 04 — `v0.5` Companion Workbench 冻结接口契约

> **定位**：本文件是 `v0.5` 伴生可视化工作台（Python FastAPI 服务端 + 零构建 Web 前端 + Node 桥接器）并行开发的**唯一契约真源**。  
> **协作规则**：任何字段改名或语义变更必须先提交 PR 更新本文档并通知相关 Workstream 负责人；所有前端模块均可直接基于 §2.1 的 JSON 示例进行 Mock 并行开发。

---

## 1. Node 桥接器协议：`bridge/bridge.mjs`

### 1.1 调用约定
- 命令形态：`node bridge/bridge.mjs <command> --input-file <tmp.json>`（或从 `stdin` 读入 JSON payload，避免 Windows 命令行长度限制与引号转义问题）。
- 输出约定：**`stdout` 只允许输出单行合法 JSON**（`{ "ok": true, "data": ... }` 或 `{ "ok": false, "error": { "code": "...", "message": "..." } }`）；调试日志一律写 `stderr`。

### 1.2 支持的子命令

| 子命令 | 输入 JSON 关键字段 | 调用的 `lib/core/*` 模块 | 返回 `data` 关键字段 |
| :--- | :--- | :--- | :--- |
| `doctor` | `{ config? }` | `env.probeEnv()` | `latex`, `poppler`, `python`, `node`, `advice[]` |
| `compile` | `{ dir, entry?, engine?, synctex?: true, dpi?: 150, config? }` | `compile.build()` + `render.renderPages()` | `status`, `via`, `passes`, `pages`, `pdfPath`, `logPath`, `errors[]`, `overfull[]`, `missingCitations[]`, `missingRefs[]`, `renderedPages[{index, path, width, height}]` |
| `lint` | `{ dir, entry?, bib?, tex? }` | `lint.lintProject()` + `bib.bibAction('audit')` | `findings[]`, `protected`, `missingInBib[]`, `uncited[]` |
| `guard-policy` | `{ beforeText, afterText, baselineSnapshot? }` | `guard.verifySnapshot()` + `policy.checkPolicy()` | `guard: { ok, protectedLost, counts }`, `policy: { ok, violations[] }` |
| `snapshot` | `{ dir, files }` | `guard.snapshot()` | `protected`, `hashes`, `at` |
| `rollback` | `{ dir, round, workDir? }` | `state.rollback()` | `restored[]`, `manifestEntries` |

---

## 2. FastAPI HTTP API 契约（默认端口 `127.0.0.1:8765`）

静态文件挂载约定：
- `/` → `workbench/web/index.html`
- `/assets/*` → `workbench/web/` 下 CSS/JS
- `/workspace-files/{projectId}/*` → 只读映射目标工程 `.latex-studio/` 下的页图 PNG 与修订 PDF（严格经过路径 containment 校验，禁止 `..` 越界）

### 2.1 核心状态接口：`GET /api/state?project={projectId}`

前端启动、操作完成后以及轻量轮询（默认 2500ms）均读取此接口。后端通过监测 `<project>/.latex-studio/state.json` 与 `pages/` 的 `mtime` 自动感知 DSH 插件侧的外部更新。

```json
{
  "projectId": "en_ieee_demo",
  "projectName": "IEEE Double-Column Sample",
  "entry": "main.tex",
  "dshSync": {
    "connected": true,
    "lastExternalUpdate": "2026-12-10T11:20:00Z",
    "source": "dsh-plugin"
  },
  "texContent": "\\documentclass[conference]{IEEEtran}\n...",
  "currentRound": 2,
  "rounds": [
    {
      "round": 0,
      "label": "R0 Initial",
      "timestamp": "2026-12-10T11:15:00Z",
      "verdict": "CONTINUE",
      "compilePassed": true,
      "engine": "pdflatex",
      "via": "builtin",
      "pageCount": 4,
      "pageBudget": 3,
      "pages": [
        {
          "index": 1,
          "url": "/workspace-files/en_ieee_demo/.latex-studio/pages/r0/page-001.png",
          "width": 1275,
          "height": 1650
        }
      ],
      "errors": [],
      "overfull": [
        { "file": "main.tex", "line": 42, "amountPt": 18.4, "text": "Overfull \\hbox (18.4pt too wide)" }
      ],
      "programScore": {
        "total": 2.65,
        "dimensions": {
          "compile": 1.0,
          "contentIntegrity": 1.0,
          "referenceQuality": 0.6,
          "pagePrecision": 0.25,
          "semanticSimilarity": 1.0
        },
        "editDistanceRatio": 0.0
      },
      "vlmScore": {
        "score": 2.1,
        "mode": "pairwise",
        "rationale": "长公式越界且右栏存在明显竖向空洞"
      },
      "guard": {
        "ok": true,
        "protectedCounts": { "cites": 8, "labels": 5, "refs": 6, "captions": 3 },
        "lost": []
      },
      "policy": {
        "ok": false,
        "interceptedEvents": [
          {
            "id": "FORBIDDEN_RESIZEBOX",
            "line": 58,
            "message": "拦截到新增伪修复：表格禁止套用 \\resizebox",
            "actionTaken": "rejected_and_retried"
          }
        ],
        "violations": [
          { "id": "FORBIDDEN_RESIZEBOX", "line": 58, "message": "表格使用 \\resizebox 压缩字号" }
        ]
      },
      "defects": [
        {
          "id": "D2",
          "category": "D",
          "page": 2,
          "severity": "major",
          "status": "open",
          "source": "deterministic",
          "line": 42,
          "metric": "overfull=18.4pt",
          "summary": "长公式未断行导致右侧溢出",
          "suggestion": "拆分为 amsmath 的 multline/align 环境"
        },
        {
          "id": "A5",
          "category": "A",
          "page": 3,
          "severity": "major",
          "status": "open",
          "source": "deterministic",
          "line": null,
          "metric": "void_ratio=0.342 > 0.30",
          "summary": "右栏出现 34.2% 竖向空白空洞",
          "suggestion": "移除强固定 [H] 或不当 \\newpage，改用 [htbp]"
        }
      ],
      "unifiedDiff": "--- a/main.tex\n+++ b/main.tex\n@@ -40,3 +40,6 @@\n...",
      "latexdiffPdfUrl": null
    }
  ]
}
```

### 2.2 全部操作接口清单

| 方法与路径 | 请求 JSON | 响应关键字段 | 职责归属 |
| :--- | :--- | :--- | :--- |
| `GET /api/projects` | — | `{ projects: [{ id, name, path, hasState }], activeProjectId }` | WS-1 |
| `POST /api/projects/upload` | `multipart/form-data` (`.tex` / `.bib` / `.zip`) | `{ ok, projectId, entry }` | WS-1 |
| `POST /api/compile` | `{ projectId, texContent?, entry?, pageBudget? }` | 最新 `RoundSnapshot` | WS-1 + WS-2 |
| `POST /api/vto/step` | `{ projectId, mode: "live" \| "demo", targetDefectId?: string }` | `{ ok, roundSnapshot, interceptedEvents[] }` | WS-3 |
| `POST /api/rollback` | `{ projectId, round: number }` | `{ ok, restored[], state }` | WS-1 |
| `POST /api/synctex` | `{ projectId, page: number, xRatio: number, yRatio: number }` | `{ ok, file, line, column, status?: "skipped" }` | WS-2 |
| `POST /api/latexdiff` | `{ projectId, fromRound: number, toRound: number }` | `{ ok, pdfUrl, status?: "skipped", reason? }` | WS-2 |
| `POST /api/perturb` | `{ projectId, defects: ("C1"\|"D2"\|"A2"\|"A5"\|"B1")[] }` | `{ ok, manifest, roundSnapshot }` | WS-6 |
| `GET /api/doctor` | — | `{ healthy, envReport, tools: { synctex, latexdiff, opencv }, pluginConfig }` | WS-1 + WS-2 |

---

## 3. 零构建前端模块契约（`workbench/web/`）

### 3.1 技术栈与 CDN 约定
- 样式：**Tailwind CSS**（支持 `data-theme="light" | "dark"` 双主题变量）
- 编辑器：**CodeMirror**（LaTeX 语法高亮、行号、高亮行标记）
- 源码对比：**`rtfpessoa/diff2html`**（直接消费 `round.unifiedDiff`）
- 视觉卷帘：**`sneas/img-comparison-slider`**（原生 Web Component，对比任意两轮 `page.url`）
- 模块组织：原生 `<script type="module">`，无构建工具链，零 `npm build`。

### 3.2 前端模块间事件总线（`js/api.js` 导出）
为保证 WS-4（左栏与时间轴）与 WS-5（中栏、右栏与抽屉）完全解耦，模块间仅通过以下极简全局事件/方法通信：

- `StudioStore.getState()` / `StudioStore.subscribe(fn)`：全局唯一响应式状态树（保存 `projectId`、`selectedRound`、`compareRound`、`state`）。
- `StudioBus.emit('editor:jump', { line, reason })`：由 `viewer.js`（SyncTeX 点击页图）或 `panel.js`（点击带行号的缺陷卡片）触发，由 `editor.js` 监听并滚动高亮对应源码行。
- `StudioBus.emit('round:select', { round })`：由 `timeline.js` 触发，全局同步切换源码、Diff、页图、得分与台账。
- `StudioBus.emit('state:refresh')`：任意写操作完成后触发，重新拉取 `/api/state`。
