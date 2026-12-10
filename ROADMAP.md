# Roadmap — `dsh-latex-studio`

> 本文档是 `dsh-latex-studio` 的公开演进路线图与多协作者并行执行计划。  
> 所有技术约束、历史上下文与接口契约均已在 [`ARCHITECTURE.md`](./ARCHITECTURE.md) 与 [`agent_kb/`](./agent_kb/README.md) 中冻结；协作者可直接认领对应 **Workstream** 并通过 GitHub Issue / PR 推进。

---

## 1. 版本演进总览

| 版本 | 定位 | 状态 | 核心交付 |
| :--- | :--- | :---: | :--- |
| **`v0.4.5`** | DSH 原生编译与 VTO 插件基线 | **Released (Stable)** | 10 工具 + 3 技能 + 17 个 `.volatile()` GUI 配置项 + 149 项自动化单测 + DSH v0.2.2 兼容 |
| **`v0.5.0`** | **Companion Workbench & Deterministic Metrics** | **In Progress (Current Cycle)** | 在保持插件零依赖本体与 100% 向后兼容的前提下，引入 Python FastAPI 伴生服务、5 维确定性 `Program Score`、A5 空洞机检、SyncTeX/Latexdiff 集成与零构建可视化前端工作台 |
| **`v0.6.0+`** | 跨平台与生态扩展 | Planned | Linux / TeX Live 实测与 GitHub Actions CI、多模板自动化回归基准（Benchmark Runner）、跨宿主 MCP/DSH 统一协议适配 |

---

## 2. `v0.5.0` 设计目标与不可退让的工程原则

`v0.5.0` 的核心命题是：**把黑盒运行的 DSH LaTeX 插件，升级为「插件内核 + 确定性量化引擎 + 交互式视觉排版工作台」一体化系统，同时严格控制工程复杂度。**

### 核心原则
1. **插件本体零破坏**：原有 `lib/`、`skills/`、`test/` 149 项单测与 `npm run verify:package` 发包门禁必须持续全绿；新组件隔离在 `bridge/` 与 `workbench/` 中。
2. **忠于 PaperFit 闭环方法学**：绝不退化为单轮“一键盲改”（`VisualST`），前端与后端均围绕多轮 **Sense → Act → Verify** 状态机 $S_t$、18-ID 缺陷台账、内容保全守卫（Guard）与伪修复拦截（Policy）展开。
3. **站在成熟开源组件之上（拒绝重复造轮子）**：
   - 底层编译、日志解析、渲染、Guard/Policy/State：**100% 复用 `lib/core/*`**（通过 ~60 行 `bridge/bridge.mjs` 暴露）；
   - 双栏空洞机检：**复用 PaperFit 官方 MIT `detect_column_void.py`**；
   - 双向定位与学术修订稿：**直接调度本机 MiKTeX 实测已自带的 `synctex.exe` 与 `latexdiff.exe`**；
   - 前端交互与视觉组件：**采用零构建 HTML + Tailwind CSS + ES Modules**，直接组合 `CodeMirror`、`rtfpessoa/diff2html` 与 `sneas/img-comparison-slider`（零打包链冲突，高度适配人类与 AI 协同开发）。
4. **双模式与可离线复现**：支持 **DSH 实时联动模式**（监听 `.latex-studio/` 自动同步 Agent 产出）与 **独立直驱模式**（含无外网依赖的高保真离线回放模式 `mode="demo"`，保证随时可稳定复现完整闭环）。

---

## 3. `v0.5.0` 并行 Workstream 拆解（6 条解耦工作流）

为确保多人通过 GitHub 并行协作时**零文件冲突、零互相阻塞**，本周期拆解为 6 条边界清晰的 Workstream。每条工作流均对应独立目录/文件所有权与可量化 PR 验收标准（DoD）。

### Workstream 概览矩阵

| Workstream | 模块主题 | 专属文件边界（严格隔离） | 依赖契约 | 优先级 |
| :--- | :--- | :--- | :--- | :---: |
| **WS-1** | 插件轻增强、Node 桥接与 FastAPI 网关（Maintainer 主干） | `lib/core/compile.js` (仅补 `-synctex=1`)、`lib/client.js` (入口卡片)、`bridge/bridge.mjs`、`workbench/app.py`、`workbench/bridge_client.py`、`workbench/web/js/api.js` | [`04_workbench_contracts.md`](./agent_kb/04_workbench_contracts.md) | P0 |
| **WS-2** | Python 确定性指标与学术 CLI 引擎 | `workbench/metrics_tools.py`、`workbench/detect_column_void.py`、`workbench/tests/test_metrics.py` | [`01_paperfit_methodology.md`](./agent_kb/01_paperfit_methodology.md) + `04` | P0/P1 |
| **WS-3** | 多轮 VTO 闭环编排与离线回放模式 | `workbench/vto_runner.py`、`workbench/demo_presets/`、`workbench/tests/test_vto_runner.py` | `01` + `02` + `04` | P0 |
| **WS-4** | 前端 A：工作台主骨架、轮次时间轴、编辑器与源码 Diff | `workbench/web/index.html`、`css/studio.css`、`js/timeline.js`、`js/editor.js` | `04_workbench_contracts.md` | P0 |
| **WS-5** | 前端 B：视觉画布、卷帘对比、修订 PDF 与门禁/体检面板 | `workbench/web/js/viewer.js`、`js/panel.js`、`js/drawer.js` | `04_workbench_contracts.md` | P0/P1 |
| **WS-6** | 可控缺陷注入器、基准样例集与端到端验收文档 | `workbench/perturb_demo.py`、`demos/cn_mcm_demo/`、`demos/en_ieee_demo/`、端到端验收记录与 Showcase 资产 | `01` + `03` + `04` | P0/P1 |

---

### 各 Workstream 详细规格与 PR 验收标准（DoD）

#### WS-1：插件轻增强、桥接层与 FastAPI 总控（Maintainer）
- **核心交付**：
  1. `bridge/bridge.mjs`：封装 `lib/core/*`（`doctor` / `compile` / `lint` / `guard-policy` / `snapshot` / `rollback`），通过 stdin/临时 JSON 文件传参，stdout 严格输出单行合法 JSON。
  2. `lib/core/compile.js`：向后兼容地支持可选 `synctex: true`（向引擎追加 `-synctex=1`）；默认行为不变，确保原有单测零回归。
  3. `lib/client.js`：在 DSH 配置页顶部新增轻量化「Companion Workbench」状态卡片（探测 `http://127.0.0.1:8765/api/doctor` 在线状态，提供一键打开工作台按钮）。
  4. `workbench/app.py` & `workbench/bridge_client.py` & `workbench/web/js/api.js`：实现 §2 全部路由框架、`.latex-studio/` 文件 mtime 变更监听（支撑 DSH 同框联动），并在 **M1 阶段率先上线完整 Mock 数据路由**以解除 WS-4/WS-5 阻塞。
- **PR Acceptance Criteria**：
  - `npm test` 保持全绿、`npm run verify:package` 返回 `PACKAGE OK`；
  - `python workbench/app.py` 单命令启动并正常托管前端与 `/api/state`；
  - 含空格与中文的项目路径下调用 `bridge.mjs` 无编码与路径报错。

#### WS-2：Python 确定性量化指标与本地学术工具集成
- **核心交付**：
  1. **5 维确定性 `Program Score`（PaperFit §5.1.2）**：实现 `compute_program_score()`，严格产出总分与 `compile` / `contentIntegrity` / `referenceQuality` / `pagePrecision`（含 `difflib` 编辑距离惩罚）/ `semanticSimilarity` 五维明细；将编译日志确定性报错与溢出转化为 `source: "deterministic"` 的 `DefectItem`。
  2. **A5 双栏空洞确定性机检**：集成 PaperFit 官方 MIT `detect_column_void.py`，未安装 `opencv-python-headless` 时自动降级返回 `status: "skipped"` 绝不崩溃。
  3. **SyncTeX 与 Latexdiff 封装**：调用 MiKTeX 内置 `synctex.exe`（相对点击坐标 → PDF pt 坐标 → `{file, line}`）与 `latexdiff.exe`（两轮 `.tex` → 红删蓝增学术修订稿 PDF），工具缺失时返回 `skipped + reason`。
- **PR Acceptance Criteria**：
  - `pytest workbench/tests/test_metrics.py` 全绿；
  - 在中文/英文双样本上，5 维得分、SyncTeX 反查（行号误差 ≤ 2 行）与 Latexdiff 修订 PDF 均可复现。

#### WS-3：多轮 VTO 闭环调度与离线回放模式
- **核心交付**：
  1. **Sense–Act–Verify 多轮闭环（`vto_runner.py`）**：按 PaperFit 严格优先级（`编译错 > D > B > C > A > E`）选择最高危缺陷，调用 OpenAI 兼容多模态 API（BYOK，环境变量读 Key）生成最小化 Layout-native 补丁；强制执行 `guard-policy` 门禁，违规立即拦截写盘、记录 `interceptedEvents` 并带报错反馈自动重试；借鉴 `DocReward` 使用独立评判提示词做修前/修后成对视觉打分，最终由 Gatekeeper 给出 `DONE / CONTINUE / BLOCKED` 裁决。
  2. **高保真离线回放模式（`mode="demo"`）**：针对 `demos/` 内两套基准样例预置经过实测的 Layout-native 补丁序列（含 1 次故意触发 Policy 拦截 `\resizebox` 后改用合规 `tabularx` 的真实演练轨迹）；离线模式下仍执行**真实的本地编译、页图渲染、Guard/Policy 校验与快照回滚**。
- **PR Acceptance Criteria**：
  - 联网模式至少在 1 篇样例上跑通 2 轮闭环收敛；
  - 断网环境下切 `mode="demo"` 可稳定跑通 `R0 → R1 → R2 (DONE)` 且可观测到真实门禁拦截事件。

#### WS-4：前端 A — 主骨架、轮次时间轴、编辑器与源码 Diff
- **核心交付**：
  1. 零构建三栏工作台骨架（`index.html` + `studio.css`，Tailwind CSS，支持学术亮色 / 暗色主题一键切换），顶栏集成 **DSH 联动指示灯**、项目切换/上传入口、「⚡ 注入缺陷」快捷触发与 **VTO 多轮时间轴（`timeline.js`）**。
  2. 左栏源码工作区（`editor.js`）：集成 **CodeMirror** LaTeX 语法高亮、底部可折叠编译报错/Overfull 列表（点击即跳转闪烁）、响应全局 `StudioBus` 的 `editor:jump` 事件（承接 SyncTeX 页图点击）。
  3. 源码审阅切换标签：接入 **`rtfpessoa/diff2html`** 渲染每轮 `unifiedDiff`（GitHub 级并排/行内红绿对比）。
- **PR Acceptance Criteria**：
  - 在 1440×900 与 1920×1080 分辨率下布局严谨、无滚动条错乱；
  - 切换顶部任意轮次节点时，左/中/右三栏状态保持完全一致；
  - `diff2html` 与报错/SyncTeX 跳转零控制台错误。

#### WS-5：前端 B — 视觉画布、卷帘对比、修订 PDF、门禁面板与 DSH 抽屉
- **核心交付**：
  1. 中栏视觉画布（`viewer.js`），提供三种专业视图：
     - **单页预览**：高清渲染页图 + 底部缩略图条 + 点击图片任意位置换算 `(xRatio, yRatio)` 调 `/api/synctex` 并触发 `editor:jump`；
     - **卷帘对比**：接入 **`sneas/img-comparison-slider`**，支持选择任意两轮（默认 R0 ↔ 当前轮）拖动滑块对比版面变化；
     - **修订 PDF**：调用 `/api/latexdiff` 并内嵌预览红删蓝增学术修订稿。
  2. 右栏诊断与门禁控制台（`panel.js`）：运行下一轮 VTO / 回滚 / `live|demo` 切换按钮 + 5 维 `Program Score` 动态进度条 + Guard 受保护对象计数锁 + Policy 拦截告警徽章 + 18-ID 缺陷卡片流（明确区分 `deterministic` 与 `vlm` 来源标签）。
  3. 右上角滑出抽屉（`drawer.js`）：展示 `/api/doctor` 环境体检绿灯仪表盘与 DSH 插件 17 项配置摘要。
- **PR Acceptance Criteria**：
  - 卷帘拖动、页图点击跳转、修订 PDF 渲染均丝滑流畅；
  - 触发 Policy 拦截或 Guard 告警时，视觉反馈清晰、可追溯具体行号与规则 ID。

#### WS-6：可控缺陷注入器、基准样例与端到端验收
- **核心交付**：
  1. **基准样例集（`demos/`）**：两套结构完整、单次编译+渲染 < 6 秒的干净论文工程——`cn_mcm_demo`（中文 `ctex` 含图表与 `.bib`）与 `en_ieee_demo`（英文 IEEE 双栏含表格、公式、多图与 `.bib`）。
  2. **可控扰动注入器（`workbench/perturb_demo.py`）**：参考 PaperFit Table 2，实现 4 类高辨识度扰动注入（`C1` 表格套 `\resizebox`、`D2` 长公式单行溢出、`A2/A5` 强制 `[H]`/`\newpage` 制造列空洞与末页留白、`B1` 浮动体推至独立尾页）并生成 `disturbance_manifest.json`。
  3. **端到端验收报告与 Showcase 素材**：覆盖中文/空格路径、离线/在线双模式、DSH 同框联动的全流程回归验收记录，以及完整的产品演示脚本与高清录屏备份。
- **PR Acceptance Criteria**：
  - 4 类扰动注入后均能保持可编译（或按预期触发明确错误），且被系统准确检出并在 2 轮内修复为视觉显著改善的终稿。

---

## 4. 迭代里程碑（Milestones）

```mermaid
flowchart LR
    M1["M1: 契约与骨架<br/>bridge.mjs + FastAPI Mock<br/>基准论文就绪"]
    M2["M2: 核心并行实现<br/>Python 评分/VTO 闭环<br/>零构建前端全界面"]
    M3["M3: 真后端与 DSH 联调<br/>全流程打通 + SyncTeX/Latexdiff<br/>DSH 插件面板同框联动"]
    M4["M4: 稳定性与发布验收<br/>离线回放压测 + 149 原单测全绿<br/>Showcase 验收与打 Tag"]

    M1 --> M2 --> M3 --> M4
```

| 里程碑 | 建议节奏 | 核心目标 | 退出验收标准（Exit Gate） |
| :--- | :---: | :--- | :--- |
| **M1 — 契约冻结与骨架就绪** | Day 1–2 | WS-1 合并 `bridge.mjs` 与 FastAPI Mock 路由；WS-6 合并 2 套干净基准样例 | `python workbench/app.py` 返回合规 Mock JSON；基准论文 5 秒内编译成功 |
| **M2 — 模块并行实现** | Day 3–5 | WS-2 / WS-3 完成 Python 引擎并过单测；WS-4 / WS-5 基于 Mock 完成完整 UI | 前端全视图可交互演示；Python 后端模块独立单测全绿 |
| **M3 — 端到端集成与 DSH 联动** | Day 6–8 | 移除 Mock 全面联调；打通 `lib/client.js` 入口与 `.latex-studio/` 实时监听 | 跑通「注入缺陷 → R0 编译 → R1/R2 闭环（含门禁拦截）→ SyncTeX 跳转 → 卷帘对比 → 修订 PDF → 回滚」 |
| **M4 — 稳定性、兜底与发布** | Day 9–10 | 断网离线模式全流程压测；确认原有插件回归与发包门禁；准备发布说明与 Showcase 录屏 | `npm test` 149/149 全绿；`npm run verify:package` 通过；断网回放 0 报错 |

---

## 5. 优先级分级与降级保护策略

若研发周期受限，严格按 **P0 → P1 → P2** 顺序收敛，确保核心闭环与可观测性不受损：

- **P0（必须交付，核心闭环底线）**：三栏零构建工作台 + `bridge.mjs` 真实编译与页图渲染 + 多轮 VTO 闭环（含离线 Demo 模式）+ Guard/Policy 门禁可视化 + 5 维 `Program Score` + `img-comparison-slider` 卷帘对比 + 回滚。
- **P1（强烈建议，显著拉开差异化）**：`synctex.exe` 点击页图精准跳源码 + `diff2html` 并排源码审阅 + `perturb_demo.py` 一键扰动注入 + DSH 插件配置页入口与 `.latex-studio/` 同框联动。
- **P2（锦上添花，环境缺失时优雅降级）**：`latexdiff.exe` 红删蓝增修订 PDF + PaperFit 官方 `detect_column_void.py`（OpenCV A5 空洞机检）。

---

## 6. 端到端 Showcase 验收场景

在 `v0.5.0` 发布前，所有核心流程必须能在以下标准场景中一气呵成跑通：

1. **插件入口与状态体检**：在 DSH 插件管理面板查看 `dsh-latex-studio` 配置并点击打开伴生工作台；拉出右上角抽屉验证 `latex_doctor` 全绿状态。
2. **可控扰动建立基线**：加载 `en_ieee_demo`，一键注入 `C1`（表格 `\resizebox`）、`D2`（长公式溢出）、`A5`（双栏空洞）与 `B1`（浮动体漂移），验证编译虽通过但 5 维 `Program Score` 显著下降。
3. **多轮闭环与红线门禁**：推进 VTO 闭环（支持 DSH 会话同步或工作台直驱），验证 Policy 门禁现场拦停一次伪修复尝试、Guard 守住全部 `\cite`/`\label`/`\ref`/`\caption`、两轮内消除阻断缺陷并由 Gatekeeper 签发 `DONE`。
4. **双向定位与多维对比**：点击页图触发 SyncTeX 精准定位左侧 CodeMirror 源码行；在时间轴切换 R0/R1/R2 并查看 `diff2html` 最小补丁；拖动 `img-comparison-slider` 卷帘直观验证排版质变；生成 `latexdiff` 学术修订稿 PDF 并验证 `vto_rollback` 一键回滚可用。

---

## 7. 远期规划（`v0.6.0+`）

- **跨平台验证与 CI**：补齐 GitHub Actions 工作流与 Linux / TeX Live 端到端编译渲染验证；
- **自动化对照评测（A/B Benchmark Runner）**：内置一键对比“纯编译/单轮修复 vs 多轮 VTO 闭环”的批量评测脚本与统计报告；
- **协议标准化**：在保留 DSH Cordis 插件形态的同时，为 `workbench/` 暴露标准 MCP Server 端点，兼容更多 AI 研发宿主。
