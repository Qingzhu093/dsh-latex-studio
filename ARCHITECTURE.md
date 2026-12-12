# Architecture — `dsh-latex-studio`

> 本文档面向所有首次接触本仓库的开发者、贡献者与 AI 协作者。无需提前阅读任何源码，通读本文即可完整掌握：**项目要解决的核心问题、方法学依据、当前 `v0.4.5` 插件系统的全量模块与数据流、安全与状态不变量、已知局限，以及 `v0.5` Companion Workbench 的演进架构。**
>
> 若需要论文原文精读、函数级模块规格或冻结的 API JSON 契约，请参阅配套知识库 [`agent_kb/`](./agent_kb/README.md)。

---

## 1. 问题定义与系统定位

### 1.1 我们解决的两个根本痛点

在科研写作与工程文档自动化场景中，仅靠大语言模型生成或修改 `.tex` 源码存在两个结构性盲区：

1. **反馈缺失（编译盲区）**：模型一次输出 `.tex` 后，若缺少可执行编译链路与结构化日志回传，就无法获知具体哪一文件、哪一行报错、是否存在未定义引用或 `Overfull \hbox`，只能盲目猜测并重写。
2. **「编译通过」不等于「达到出版/投稿质量」**：即使 `.tex` 零报错编译成 PDF，渲染后的二维页面仍可能存在**孤行/寡行、双栏列内竖向大空洞、末页大面积留白、浮动体漂移远离正文引用、超宽公式/表格溢出页边距、表格字号凌乱、超出页数预算**等视觉缺陷。这些二维空间问题在纯源码和 `.log` 日志中不可见，且 LaTeX 具有强**非局部级联效应**——修改单张图片的宽度往往会触发后续多页的分页重排。

### 1.2 系统定位：是什么 / 不是什么

- **是什么**：
  - 一个面向 **DeepSeek Harness (DSH)** 生态的原生 LaTeX 编译诊断与 **视觉排版优化（Visual Typesetting Optimization, VTO）** 闭环插件；
  - 一套将「编译 → 日志解析 → 本地页图渲染 → 18 类版面缺陷诊断 → 受限源码修复 → 多重门禁复核 → 跨轮台账与快照回滚」封装为确定性工具链与伴生可视化工作台的工程系统。
- **不是什么**：
  - 不是 TeX 发行版安装包或包管理器（仅探测并调度本地 MiKTeX / TeX 工具链）；
  - 不是无约束的自动改稿器（严禁以删减正文、丢失引用或伪排版手段“凑合过关”）；
  - 不是必须依赖云端服务的重型平台（本地优先，隐私可控，默认不上传用户未发表手稿）。

---

## 2. 方法学依据与不可违反的设计不变量

本项目的视觉排版闭环参考 **PaperFit**（*PaperFit: Vision-in-the-Loop Typesetting Optimization for Scientific Documents*, arXiv:2605.10341, MIT），完整方法学摘要见 [`agent_kb/01_paperfit_methodology.md`](./agent_kb/01_paperfit_methodology.md)。

### 2.1 硬约束的严格优先序

当多个优化目标冲突时，系统严格遵守以下自上而下的优先序，高优先级约束绝不为低优先级妥协：

```text
内容保全 (Content Preservation)
  > 编译与渲染可执行 (Compile & Render)
    > 页数预算合规 (Page Budget)
      > 视觉排版质量 (Visual Quality)
        > 源码编辑最小化 Δ(x, x') (Edit Minimality)
```

### 2.2 五条工程不变量（Engineering Invariants）

| 不变量 | 工程落点 | 为什么不可妥协 |
| :--- | :--- | :--- |
| **1. 核心分层铁律** | `lib/core/*` 永不 `import` 任何 DSH 宿主依赖；`lib/tools/*` 只做参数校验与结果包装，不承载业务逻辑 | 保证全部核心逻辑脱离宿主即可用 `node:test` 独立回归，也使 `v0.5` Python 伴生服务可通过极薄桥接直接复用核心 |
| **2. 零运行时依赖（插件本体）** | `package.json` 零 `dependencies`，浏览器配置页 `lib/client.js` 仅 `require("react")` | 保证 `dsh plugin add` 轻量可靠，不引入原生编译或依赖冲突 |
| **3. 内容保全优先** | 任何写盘操作前冻结受保护对象（`\cite`/`\label`/`\ref`/`\caption`/文件哈希），写后核验失败立即回滚 | 杜绝模型在压页或调版面时静默删除文献引用与图表标签 |
| **4. 拒绝伪修复（差分门禁）** | `policy.js` 拦截本轮**新增**的禁用手法（`\resizebox`、裸 `\vspace`、滥 `\newpage`、`\tiny`/`\scriptsize`） | 区分“真实排版修复（Layout-native）”与“掩盖症状的伪修复”，差分设计避免因历史遗留代码阻塞合法修复 |
| **5. 外部件缺失一律降级不崩溃** | 任何可选/外部工具缺失统一返回 `status: "skipped"` + 可执行 `advice`，绝不抛未捕获异常 | 保证跨机器部署时的可诊断性与优雅退化 |

---

## 3. 现行系统架构全景（`v0.4.5` 稳定基线）

当前已发布至 GitHub 的 `v0.4.5` 是一个完整的 DSH Bundle 插件，包含 **主机半（Host Half）**、**内核层（Core）**、**规则资产层（Data）**、**技能包（Skills）** 与 **浏览器半（Browser Half）** 五个部分。

### 3.1 分层拓扑

```mermaid
flowchart TB
    subgraph DSHHost["DeepSeek Harness (DSH) 运行时宿主"]
        Agent["LLM / VLM 对话会话"]
        PluginUI["插件管理面板 (Web / Desktop)"]
        Settings["Settings / ConfigForms 服务"]
        SkillSvc["Skills 服务 (可选依赖)"]
    end

    subgraph BrowserHalf["浏览器半 (exports['./client'])"]
        ClientJS["lib/client.js<br/>Lazy-CJS 工厂 · 17 字段配置表单 · 双槽位注册"]
    end

    subgraph HostEntry["插件宿主入口 (exports['.'])"]
        IndexJS["lib/index.js<br/>同步 apply() · Config Schema(.volatile) · selectSchema 兜底"]
        ConfigJS["lib/config.js<br/>DEFAULTS 单一真源 · liveConfig() 实时解包"]
        ToolsDaily["lib/tools/daily.js (A 线: 4 工具)"]
        ToolsVto["lib/tools/vto.js (B 线: 6 工具)"]
        Skills["skills/ (3 套操作守则自注册)"]
    end

    subgraph CoreLayer["零依赖纯 Node ESM 内核 (lib/core/* · 14 模块)"]
        direction LR
        C1["安全与路由<br/>paths / rules / pdfread"]
        C2["编译与静态诊断<br/>env / compile / logparse / lint / bib"]
        C3["视觉闭环与门禁<br/>render / guard / policy / state / report / skillpack"]
    end

    subgraph DataAssets["规则与分类学资产 (lib/data/*.json · 6 份)"]
        Data["vto_taxonomy (18 ID) · layout_rules · templates<br/>content_boundaries · writing_rules · agent_roles"]
    end

    subgraph LocalOS["本地工具链与项目工作区"]
        MiKTeX["MiKTeX (pdflatex/xelatex/lualatex/latexmk/bibtex/biber/pdftoppm/mgs)"]
        WorkDir["<project>/.latex-studio/ (state.json / build / auxfiles / pages / reports / backups)"]
    end

    PluginUI --> ClientJS
    ClientJS <-->|"form.set / unset / mutate"| Settings
    Agent <-->|"defineTool 调用与 ContentBlock 回传"| ToolsDaily
    Agent <-->|"defineTool + Image ContentBlock"| ToolsVto
    IndexJS --> ToolsDaily
    IndexJS --> ToolsVto
    IndexJS --> Skills
    Skills -.->|"ctx.skills.register()"| SkillSvc
    ConfigJS --> IndexJS
    ToolsDaily --> CoreLayer
    ToolsVto --> CoreLayer
    CoreLayer --> DataAssets
    CoreLayer <--> MiKTeX
    CoreLayer <--> WorkDir
```

### 3.2 两条命令体系与端到端数据流

系统将工具能力清晰划分为日常编译线（**A 线**）与视觉排版闭环线（**B 线**），由 `enableDaily` / `enableVto` 两个加载期开关独立控制：

#### A 线：日常编译与学术静态审计（4 工具）
- `latex_doctor` → `latex_build` → `latex_lint` → `bib_tool`
- **交付判据**：`latex_build` 返回 `status === "passed"` 且 `errors` 为空。

#### B 线：VTO 视觉排版闭环（6 工具）

```mermaid
sequenceDiagram
    participant Model as Agent / 调度器
    participant Start as vto_start
    participant Inspect as vto_inspect
    participant Fix as vto_fix
    participant Verify as vto_verify
    participant Report as vto_report / vto_rollback
    participant Disk as .latex-studio/

    Model->>Start: 初始化目标(entry, pageBudget, template)
    Start->>Disk: 冻结受保护键集合与文件 SHA-256 基线至 state.json

    loop Round t = 1..maxRounds
        Model->>Inspect: 渲染页图 + 生成 18-ID 排查清单
        Inspect->>Disk: 输出 pages/page-NNN.png 并读取历史台账
        Inspect-->>Model: 返回页图 ContentBlock + checklist(含阈值/日志信号)

        Model->>Fix: 提案预检 (apply: false)
        Fix-->>Model: 返回 Unified Diff + Policy 预检结果（不写盘）

        Model->>Fix: 正式应用 (apply: true)
        Fix->>Disk: 备份至 backups/rN/ -> 写入 -> Guard/Policy 复检
        alt Guard 或 Policy 校验失败
            Fix->>Disk: 自动事务回滚至 backups/rN/
            Fix-->>Model: 返回违规明细与回滚确认
        end

        Model->>Verify: 触发多门禁全量复核
        Verify->>Disk: 重编译 -> 重渲染 -> 核对内容/页数/策略/台账回归
        Verify-->>Model: 输出 verdict (pass / pass_with_notes / fail) + regressions[]

        alt 出现回归或阻断失败
            Model->>Report: vto_rollback(round) 真执行文件恢复
        else 本轮收敛或记录进展
            Model->>Report: vto_report 持久化缺陷台账与 round-N.{md,json}
        end
    end
```

### 3.3 核心机制剖析（已验证的 7 个工程支柱）

1. **双路编译驱动（`lib/core/compile.js` + `env.js`）**：默认自动探测 Perl 与 `latexmk`（优先走 `latexmk` 享受 `.fls` 依赖追踪）；未探测到 Perl 时无缝回落到内置多趟驱动（最多 4 趟：引擎 → 按需触发 `bibtex`/`biber` → 按需 `makeindex` → 追踪 `.aux` 文件 `\newlabel` 指纹直至收敛）。自动按源码特征推断 `xelatex` / `lualatex` / `pdflatex`。
2. **括号栈与防乱码日志解析（`lib/core/logparse.js`）**：通过括号栈追踪 TeX 多文件 `\input`/`\include` 嵌套上下文，解析 `-file-line-error` 格式、提取 `Overfull/Underfull \hbox` 溢出磅值、缺失引用/交叉引用；兼容 Windows MiKTeX 可能混杂的 UTF-8 / CP936 / UTF-16 输出解码。
3. **本地优先页图降级链（`lib/core/render.js`）**：按 `rendererOrder` 依次尝试：① MiKTeX 内置 Poppler（`pdftoppm` + `pdfinfo`，`pdfinfo` 异常时回退 PDF `/Count` 扫描）→ ② MiKTeX 内置 Ghostscript（`mgs.exe`）→ ③ 宿主注入的 `mineru-page` 桥接 → ④ 降级返回 `skipped` + 安装建议。全程默认零外部上传。
4. **内容保全守卫（`lib/core/guard.js` + `rules.js`）**：在 `vto_start` 时对工程源码提取受保护集合（`\cite` 变体、`\label`、`\ref`、`\caption`、数字与表格结构）并计算文件 SHA-256。每次修复后校验零丢失，并附带 `scanSecrets()` 防密钥泄露扫描。
5. **伪修复差分门禁（`lib/core/policy.js` + `rules.js`）**：对比 `beforeText` 与 `afterText`，仅对**本轮新增**的违禁模式报错，避免历史遗留代码阻塞正常迭代。
6. **原子状态、快照备份与回滚（`lib/core/state.js`）**：统一使用 `.latex-studio/` 工作区（见 §3.4）；写状态采用临时文件 + `rename` 原子替换；写前将原文件备份至 `backups/rN/` 并写 `manifest.json`，支持失败自动回滚与 `vto_rollback` 显式回滚。
7. **跨轮次缺陷台账与回归检测（`state.js` + `report.js` + `vto.js`）**：`state.json` v2 按 `id + page` 唯一键持久维护缺陷生命周期（`open` / `fixed` / `wontfix`）；`vto_verify` 识别“曾标记 `fixed` 又复发”的 `regressions` 并自动降级 `verdict`。

### 3.4 状态目录布局（`.latex-studio/`）

```text
<project-dir>/
├── main.tex
├── refs.bib
└── .latex-studio/                  # 可通过 config.workDir 配置，受路径容器守卫约束
    ├── state.json                  # v2 状态机：基线哈希、受保护键集合、轮次记录、缺陷台账
    ├── build/                      # 编译输出产物 (main.pdf 等)
    ├── auxfiles/                   # 编译器中间文件 (.aux/.log/.bbl/.fls) —— 严禁命名 aux（Windows 保留名）
    ├── pages/                      # 本地渲染出的逐页 PNG 图像 (page-001.png ...)
    ├── reports/                    # 每轮诊断报告 (round-N.md / round-N.json / round-N.record.json)
    └── backups/
        └── r<N>/                   # 第 N 轮写盘前原稿副本 + manifest.json (记录 existed/hash/bytes)
```

### 3.5 DSH 宿主接入：浏览器配置页与技能自注册

- **浏览器配置页（`lib/client.js`）**：采用 DSH 客户端模块系统要求的单文件 lazy-CJS 工厂格式（`window.__ModuleLoader__.load({id, factory})`），仅 `require("react")`，同时注册到 `plugins.bundle.config` 和 `plugins.row.config` 两个 UI 槽位。全部 17 个配置项均标注 `.volatile()`，修改直接通过宿主 `configForms` 控制器走 CAS 写入 profile patch，即时生效（无需“保存”按钮）。
- **Schemastery 兼容兜底（`lib/index.js` + `lib/vendor/`）**：启动时由 `selectSchema()` 检测宿主 `@deepseek-ai/schemastery` 是否支持 `.volatile()`，若遇到旧版 peer 树则透明切换至随包携带的 `lib/vendor/schemastery.mjs` + `cosmokit.mjs`（借助 `Symbol.for("cosmokit.volatile.write")` 跨副本互通）。
- **技能包自注册（`lib/core/skillpack.js`）**：由于 DSH 默认技能发现根目录不扫描 npm 插件包内 `skills/`，插件在 `apply()` 内主动通过可选服务 `ctx.skills.register()` 将 `latex-daily`、`latex-vto-loop`、`latex-fix-catalog` 三套守则随生命周期注册与卸载。

---

## 4. 现行架构的诚实边界与演进动机

结合内部维护记录与独立代码审阅（详见仓库审阅记录与 `docs/DEVELOPMENT.md`），当前 `v0.4.5` 存在四个明确的结构性短板，也直接决定了下一阶段 `v0.5` 的架构演进方向：

1. **交互可观测性不足（“黑盒运行”）**：当前前端仅提供 17 字段配置表单，缺乏面向人类用户的可视化工作台——开发者与论文作者无法直观查看多轮编译日志、页图变化、缺陷台账收敛轨迹、源码 Diff 补丁与门禁拦截过程。
2. **台账的确定性边界偏弱**：在单会话模式下，缺陷台账（`defects[]`）主要由同一被考核模型自行声明，缺乏独立于模型之外的程序化量化指标（如 PaperFit 论文 §5.1.2 定义的 5 维确定性 `Program Score`）。
3. **双栏视觉空洞机检缺位**：原 `0.2.0` 的纯 JS 图像检测因算法脆弱且误判页码于 `0.3.0` 移除；而 PaperFit 官方已提供成熟的 Python/OpenCV 实现（`detect_column_void.py`），在纯 Node 环境下无法直接复用。
4. **源码与渲染页缺少双向精准定位与学术修订视图**：本地 MiKTeX 已原生具备 `synctex.exe` 与 `latexdiff.exe`，但目前编译链尚未开启 `-synctex=1`，也未暴露页面 ↔ 源码双向跳转与红删蓝增修订 PDF 能力。

---

## 5. 演进架构：`v0.5` Companion Workbench（伴生可视化工作台）

> **范围说明（务必先读）**：本节描述的是**长期方向**。`v0.5.0` 实际只交付其中的最小可演示版本（MVP）：网页 + FastAPI + 两个命令的桥接脚本 + 预设补丁回放，**不包含**下文提到的 SyncTeX、latexdiff、A5 空洞机检、5 维评分、DSH 文件监听联动。准确的范围与任务分工以 [ROADMAP.md](./ROADMAP.md) 和 [agent_kb/05_task_cards.md](./agent_kb/05_task_cards.md) 为准，接口以 [agent_kb/04_workbench_contracts.md](./agent_kb/04_workbench_contracts.md) 为准。

为了在不破坏 `dsh-latex-studio` 零依赖插件本体的前提下补齐上述四个短板，`v0.5` 引入 **Sidecar / Companion Workbench（伴生工作台）** 架构：

- **插件本体（`lib/`）保持轻量纯净**：仅做两处无侵入微增强——① `compile.js` 支持可选 `-synctex=1`；② `lib/client.js` 顶部新增轻量化「Workbench 在线状态与跳转入口」卡片。原有 10 个工具、3 个技能、17 个配置项与 149 项单测完全保持向后兼容，npm 发布白名单不受污染。
- **桥接层（`bridge/bridge.mjs`）**：约 60 行薄 CLI 包装器，直接调用 `lib/core/*` 并向 stdout 输出单行标准 JSON，避免用 Python 重复造轮子。
- **Python 伴生服务层（`workbench/`，FastAPI）**：
  - 共享监听 `<project>/.latex-studio/`，实现 **双模式运行**：
    - **DSH 联动模式**：当用户在 DSH 会话中驱动 Agent 调用插件工具时，伴生服务实时感知 `.latex-studio/` 文件变更并同步投影到 Web 工作台；
    - **独立直驱模式**：用户可直接在 Web 界面触发编译、多轮 Sense–Act–Verify 闭环、补丁审阅、回滚与离线回放（Demo Mode）。
  - 补齐 Python 生态优势模块：PaperFit 5 维确定性 `Program Score`、复用官方 MIT `detect_column_void.py`（A5 空洞检测）、封装本机 `synctex.exe`（PDF 点击 ↔ 源码精确跳行，借鉴 `LaTeX2Layout`）与 `latexdiff.exe`（学术审稿级修订 PDF）、以及可控缺陷注入器（借鉴 PaperFit-Bench Table 2）。
- **零构建可视化前端（`workbench/web/`）**：
  - 采用 **HTML + Tailwind CSS + 原生 ES Modules**，融合 GitHub 成熟 MIT 组件（`CodeMirror` 编辑器、`rtfpessoa/diff2html` 源码红绿并排审阅、`sneas/img-comparison-slider` 修复前后页图卷帘对比），借鉴 `papilot` / `byotex-ai` 交互范式，在一屏内完整可视化 PaperFit 的跨轮状态机 $S_t = (x_t, \ell_t, P_t, I_t, D_t, H_t, a_t)$。

```mermaid
flowchart LR
    subgraph DSH["DSH 宿主"]
        Agent["DSH Agent (10 Tools)"]
        CfgUI["lib/client.js (+Workbench入口)"]
    end

    subgraph Core["dsh-latex-studio 核心 (Node ESM)"]
        LibCore["lib/core/* (零重写复用)"]
        Bridge["bridge/bridge.mjs"]
        WorkDir[".latex-studio/ 共享工作区"]
    end

    subgraph PySidecar["Python Companion Service (workbench/)"]
        FastAPI["app.py (REST + 静态托管 + 状态监听)"]
        Metrics["metrics_tools.py (Program Score / A5 / SyncTeX / Latexdiff)"]
        Runner["vto_runner.py (多轮闭环 + 独立视觉评分 + 离线回放)"]
    end

    subgraph WebUI["零构建伴生前端 (workbench/web/)"]
        UI["顶栏时间轴 + CodeMirror/diff2html + 页图/卷帘/修订PDF + 门禁台账 + Doctor抽屉"]
    end

    Agent --> LibCore
    LibCore <--> WorkDir
    CfgUI -.->|"状态探测与快捷入口"| FastAPI
    FastAPI <-->|"实时同步"| WorkDir
    FastAPI --> Metrics
    FastAPI --> Runner
    Runner --> Bridge
    Bridge --> LibCore
    WebUI <-->|"冻结 JSON HTTP 契约"| FastAPI
```

---

## 6. 文档导航

| 文档 | 面向读者 | 核心内容 |
| :--- | :--- | :--- |
| [README.md](./README.md) | 所有用户与初访者 | 项目简介、快速安装、环境一键配置、使用示例、10 工具与 17 配置项速查 |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 架构理解者与新协作者 | **本文档**：全局问题定义、设计不变量、v0.4.5 现状全解与 v0.5 演进蓝图 |
| [ROADMAP.md](./ROADMAP.md) | 项目维护者与贡献者 | 版本演进里程碑、v0.5 6 条并行 Workstream 认领与验收标准 |
| [CONTRIBUTING.md](./CONTRIBUTING.md) | GitHub 协作者 | 分支模型、Commit/PR 规范、AI 辅助开发上下文加载规约、本地门禁命令 |
| [agent_kb/](./agent_kb/README.md) | 新贡献者 & AI Coding Agent | 论文精读、全量模块纯文本手册、环境踩坑实录与冻结接口契约 |
| [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md) | 插件内核维护者 | 原有 v0.4.x 详细开发记录、维护配方、历史决策与已知债列表 |
