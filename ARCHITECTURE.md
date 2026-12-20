# Architecture — `dsh-latex-studio`

> 本文档面向所有首次接触本仓库的开发者、小组队友、贡献者与 AI 协作者。无需提前阅读任何源码，通读本文即可完整掌握：**项目要解决的核心问题、方法学依据、DSH 插件内核（`v0.4.5+`，150 项单测）的全量模块与安全不变量，以及已真实落地的 Python 伴生协作工作台（`v0.7.1`）完整架构、数据流与实测验证指标。**
>
> 若需要测试清单、Word 课程文档写作蓝图或 20 分钟 PPT 剧本，请直接参阅 [`TEAM_HANDOFF.md`](./TEAM_HANDOFF.md)；若需要论文原文精读或函数级参考，请参阅 [`agent_kb/`](./agent_kb/README.md)。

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

## 4. 伴生可视化工作台架构（`v0.7.1` 已落地实现）

早期的纯插件形态（`v0.4.5`）虽然已具备完整的 MiKTeX 多趟编译与 VTO 双门禁闭环，但在课堂演示与真实写作中存在「工具调用黑盒运行」的短板——用户无法直观看见 DSH 每一轮对源码的实时改动、编译前后 PDF 页面的像素差异以及 Guard/Policy 安全门禁的拦截过程。

为此，我们在保持 `lib/` 插件本体 **零运行时依赖、150 项单测全绿** 的前提下，构建了 **Python Sidecar / Companion Workbench（伴生可视化工作台，`v0.7.1`）**：

### 4.1 总体系统拓扑

```mermaid
flowchart LR
    subgraph DSH["DeepSeek Harness (DSH) 生态"]
        CLI["本机 dsh CLI (--profile headless)<br/>原生 --session-id 多轮上下文"]
        Desktop["DSH Desktop / 外部终端 CLI"]
    end

    subgraph Plugin["DSH 原生插件内核 (lib/ · 零运行时依赖)"]
        Tools["10 个原生工具 + 3 套技能包"]
        Core["lib/core/* (compile / logparse / render / guard / policy / lint / bib)"]
        Bridge["bridge/bridge.mjs (383 行 CLI 薄桥接)"]
    end

    subgraph PyBackend["Python 伴生服务 (workbench/ · FastAPI)"]
        App["app.py (REST API + SSE + 静态托管 + r0 自愈)"]
        Live["live_session.py (多轮会话通道 + 外部目录实时监听)"]
        IO["project_io.py + templates_catalog.py<br/>(.tex/.zip 安全导入 + 3 套可编译模板)"]
        Logic["scoring.py + fixer.py + progress.py<br/>(确定性评分 + Diff + DSH 探测/离线回放)"]
    end

    subgraph WebUI["零构建瑞士校样台前端 (workbench/web/ · ES Modules)"]
        Left["左栏：源码行号诊断 / Diff / Ctrl+S 编辑"]
        Mid["中栏：实时 PDF 校样 / 原稿卷帘对比 / 版本快照与导出"]
        Right["右栏双标签：DSH 原生多轮对话 | 独立诊断与门禁"]
    end

    CLI <-->|"挂载插件工具调用"| Tools
    Tools --> Core
    Desktop <-->|"直接读写外部论文目录"| Live
    Live <-->|"NDJSON 流 (--json -)"| CLI
    App --> Live
    App --> IO
    App --> Logic
    App -->|"子进程 JSON 协议"| Bridge
    Bridge -->|"零重写复用"| Core
    WebUI <-->|"HTTP JSON + EventSource SSE"| App
```

### 4.2 Python 后端模块与核心数据结构（`workbench/`）

整套 Python 服务仅依赖 `fastapi`、`uvicorn`（与测试用的 `pytest`），全部核心逻辑拆分为职责单一的 8 个模块（总计约 3,300 行含单测）：

| 模块文件 | 代码规模 | 核心职责与关键算法/数据结构 |
| :--- | :---: | :--- |
| `workbench/app.py` | ~1,265 行 | FastAPI 主服务、REST/SSE 路由、版本检查点归档（`runs/<sample>/rounds/rN/`）、防前端模块缓存中间件（`Cache-Control: no-store`）、`r0` 原稿页图丢失自愈保护 |
| `workbench/live_session.py` | ~765 行 | `_ChatChannel` 与 `LiveDshSessionManager`：维护持久化多轮对话 `chat.json` 与 `--session-id` 续聊（旧 ID 失效自动降级重建）；实时解析 DSH NDJSON 事件流并通过线程安全 `queue.Queue` 广播 SSE；`_classify_tool_result()` 精准区分真实 Guard/Policy 门禁拦截与普通参数重试；另含 `watch_linked_directory_sse()` 实现外部本机目录实时同步 |
| `workbench/fixer.py` | ~436 行 | 探测本机 DSH CLI 实际可执行文件（直接调用 `DeepSeek Harness.exe --expose-internals cli.js` 规避 Windows `cmd.exe` 多行截断与编码坑）；支持断网保底的离线预设补丁回放与环境变量 LLM 扩展 |
| `workbench/templates_catalog.py` | ~283 行 | 内置中文课程/数模论文（`ctexart` + XeLaTeX）、IEEE 双栏会议/期刊（`IEEEtran`）、标准英文报告（`article`）3 套开箱即编译 LaTeX 模板及特殊字符安全转义 |
| `workbench/project_io.py` | ~164 行 | 零额外依赖 Base64 `.tex`/`.zip` 导入引擎：防 Zip-Slip 路径穿越、拒绝符号链接、限制文件大小/数量、单层顶目录自动剥壳、GB18030/UTF-8 编码兼容、`main.tex` 主入口启发式探测 |
| `workbench/bridge_client.py` | ~74 行 | 子进程调用 `node bridge/bridge.mjs` 的类型安全薄封装（支持 `doctor`、`compile`、`check`、`audit` 四条命令） |
| `workbench/progress.py` | ~70 行 | 线程安全阶段进度追踪器（按工程隔离记录实时编译与自检阶段耗时） |
| `workbench/scoring.py` | ~48 行 | 确定性 100 分制质量打分器（编译失败、缺失引用、超页数预算、`Overfull \hbox` 逐项扣分与明细）+ 标准 Unified Diff 生成 |

### 4.3 关键接口契约（HTTP + SSE）

| 接口路径 | 方法 | 用途 |
| :--- | :---: | :--- |
| `/api/doctor` | `GET` | 探测本机 DSH CLI（版本与插件挂载状态）、MiKTeX 引擎、`latexmk` 与 Poppler/Ghostscript |
| `/api/samples` / `/api/state` | `GET` | 获取示例/导入/本地挂载工程清单，以及指定工程的历史版本与诊断状态 |
| `/api/compile` | `POST` | VSCode LaTeX Workshop 逻辑：首次建立 `v0` 基线，已有工作区直接重编当前源码并保留历史对话 |
| `/api/chat/send` / `/api/chat/stream/{sample}` | `POST` / `GET (SSE)` | 发送多轮对话指令并实时流式接收思考、插件工具调用、`source_sync` 源码同步与 `checkpoint` PDF 刷新 |
| `/api/chat/history/{sample}` / `/api/chat/stop/{sample}` / `/api/chat/reset/{sample}` | `GET` / `POST` | 拉取持久化聊天记录、中止生成或开启新上下文会话 |
| `/api/edit` / `/api/rollback` | `POST` | 源码在线编辑（强制过 Guard/Policy 门禁后重编译，支持 `Ctrl+S`）与任意版本回滚 |
| `/api/projects/import` / `/api/projects/from-template` / `/api/projects/attach-dir` | `POST` | 上传 `.tex`/`.zip`、选用内置 LaTeX 模板导入、或直接连接本机论文目录（配合 `/api/watch/stream/{sample}` 双向实时联动） |
| `/api/export/{sample}/pdf` / `/api/export/{sample}/tex` | `GET` | 导出指定版本编译生成的真实 `.pdf` 与 `.tex` 文件 |

### 4.4 零构建前端交互范式（`workbench/web/`）

前端完全采用原生 HTML + CSS + ES Modules（总计约 4,200 行，无需 Node 打包构建，支持 `?v=0.7.1` 版本戳防缓存），遵循「瑞士学术校样台」60-30-10 极简设计规范（暖纸灰 `#F4F2EC` / `#FAF9F5` + 炭墨 `#1A1A1D` + 唯一点缀校对朱红 `#C43D29`，全站零 Emoji 图标）：

- **宽屏三栏（`>= 1480px`）**：左栏源码工作区（源码/Diff/编辑） + 中栏实时 PDF 校样台主角（底部单行页码、版本下拉、对比原稿卷帘、导出 PDF） + 右栏双标签（`DSH 对话` | `诊断与门禁`）；
- **紧凑笔记本屏（`< 1480px`）**：自动收敛为 62% 中栏 PDF 主角 + 38% 右侧三标签（`DSH 对话` | `诊断与门禁` | `源码`），顶栏保持 54px 单行不折行。

---

## 5. 已完成的实机验证与工程数据基准

以下均为本机实盘运行记录（Windows + MiKTeX + `dsh 0.2.2-rc.5` + Python 3.14），可直接作为项目文档与 PPT 的客观实验数据：

1. **插件内核回归测试**：`npm test` **150 / 150 全绿**（含修复 `lib/tools/vto.js` `sectionAt()` 未识别 `\end{abstract}` 与中文/通用章节标题的回归测试），`npm run verify:package` 通过，已在 `desktop` 与 `headless` 双 profile 实盘部署生效。
2. **Python 单元测试与 44 项真实 HTTP 压测**：`workbench/tests/` 全量通过；44 项端到端 HTTP 压测 **44 / 44 PASS**（覆盖中英双语 + IEEE 双栏样例、3 套模板转义、5 类 Policy + 4 类 Guard + 语法错误自动回退、复杂多文件 `.sty`+`\input`+PNG+`.bib` ZIP 包、GB18030 编码及 8 类安全恶意载荷）。
3. **两轮真实本机 DSH 多轮连续对话实测**：
   - 第 1 轮排查修复 `wide_table` 超宽表格与超长公式：DSH 自主调用 `read → edit → latex_build → latex_lint`，首次编译发现残余溢出后主动读 `.log` 二次精修，实时推送 4 次源码同步与 2 次 PDF 检查点，质量分从 **`80 → 100`**，安全红牌误报 **`0`** 次；
   - 再次点击「编译 PDF」完整保留 `100` 分源码与聊天记录；
   - 第 2 轮复用同一 `sessionId` 续聊修改第 1 节标题并追问上一轮改法：DSH 准确复述上一轮修改明细并实时同步源码与 PDF（保持 `100` 分）。
4. **外部本地目录联动实测**：通过 `/api/projects/attach-dir` + SSE `/api/watch/stream/{sample}` 挂载独立目录，外部 `dsh` CLI 执行改稿编译后工作台自动捕获 `.latex-studio/state.json`、`source_sync` 与 `100` 分检查点，且取消挂载绝不删除外部原文件。
5. **双视口真实浏览器验收（`1520×920` & `1180×840`）**：宽屏三栏、工具流展开、原稿卷帘对比、LaTeX 模板导入、环境检测弹窗与紧凑屏三标签切换全部通过；控制台 **`0 error`**，网络 **`0` 个 `4xx/5xx`**。

---

## 6. 文档导航

| 文档 | 面向读者 | 核心内容 |
| :--- | :--- | :--- |
| [README.md](./README.md) | 所有用户与初访者 | 项目简介、高清实拍预览、一键环境初始化、10 工具与 17 配置项速查 |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 架构理解者与文书作者 | **本文档**：全局问题定义、设计不变量、插件内核全解与 `v0.7.1` 伴生工作台完整架构及实测数据 |
| [TEAM_HANDOFF.md](./TEAM_HANDOFF.md) | 小组队友（必读） | 测试验收清单、Word 课程文档与 Excel 分工表写作蓝图、20 分钟 PPT 逐页剧本与实拍图索引 |
| [ROADMAP.md](./ROADMAP.md) | 项目维护者与贡献者 | 已达成的 `v0.4.5`–`v0.7.1` 里程碑回溯与课程交付收尾计划 |
| [CONTRIBUTING.md](./CONTRIBUTING.md) | GitHub 协作者 | 分支模型、Commit/PR 规范、本地门禁命令 |
| [agent_kb/](./agent_kb/README.md) | 深入研究者 | PaperFit 论文精读、全量模块纯文本手册与 Windows/DSH 踩坑实录 |
| [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md) | 插件内核维护者 | 早期 v0.4.x 详细开发记录与维护配方 |
