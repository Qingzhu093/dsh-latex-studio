# dsh-latex-studio

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Node: ^22.19.0 || >=24.0.0](https://img.shields.io/badge/Node-%3E%3D22.19.0%20%7C%7C%20%3E%3D24.0.0-blue.svg)](https://nodejs.org/)
[![DSH: >=0.2.0-rc.2 (tested on v0.2.2)](https://img.shields.io/badge/DSH-%3E%3D0.2.0--rc.2%20(v0.2.2%20ready)-purple.svg)](https://github.com/Qingzhu093/dsh-latex-studio)
[![Platform: Windows + MiKTeX](https://img.shields.io/badge/Platform-Windows%20%2B%20MiKTeX-green.svg)](https://miktex.org/)

**dsh-latex-studio** 是面向 **DeepSeek Harness (DSH)** 生态的 MiKTeX 原生 LaTeX 编译诊断与 **视觉排版优化（Visual Typesetting Optimization, VTO）** 闭环插件。

通过 **10 个原生工具**、**3 套自注册操作技能** 与 **图形化配置面板**，它把「本地多趟编译 → 结构化错误行号解析 → 逐页渲染看图 → 18 类版面缺陷诊断 → 受限源码修复 → 多重门禁复核与快照回滚」做成了可复现的工程闭环；同时正在向 **`v0.5.0` Companion Workbench** 演进，提供基于 Python 与零构建 Web UI 的可视化伴生排版工作台。

> **快速文档导航**：
> [架构全景 `ARCHITECTURE.md`](./ARCHITECTURE.md) ·
> [演进路线图 `ROADMAP.md`](./ROADMAP.md) ·
> [共享知识库 `agent_kb/`](./agent_kb/README.md) ·
> [协作指南 `CONTRIBUTING.md`](./CONTRIBUTING.md) ·
> [变更日志 `CHANGELOG.md`](./CHANGELOG.md)

---

## 1. 为什么需要这个项目？

在长文写作与学术论文排版中，仅靠大语言模型直接读写 `.tex` 源码存在两个核心盲区：

1. **反馈缺失（编译盲区）**：模型一次性生成 `.tex` 后缺乏编译回路，面对动辄上千行的 TeX 控制台日志也难以精确定位 `file:line` 报错、缺失引用或 `Overfull \hbox`。
2. **「编译通过」≠「达到投稿/出版质量」**：孤行寡行、浮动体远离首次引用、双栏页内竖向大空洞、末页大面积留白、超宽公式/表格溢出页边距、超出页数预算等二维视觉缺陷，在纯源码与 `.log` 日志中完全不可见；且 LaTeX 具有强非局部级联效应，单轮开环修改极易引发分页连锁崩坏。

**dsh-latex-studio 的设计解法**：
- **精准日志诊断**：针对 MiKTeX / TeX 引擎的括号栈多文件解析器，输出结构化 `file:line` 错误与溢出信号。
- **视觉排版闭环（VTO，方法学参考 PaperFit `arXiv:2605.10341`）**：本地将 PDF 逐页光栅化为 PNG 送入视觉通道，结合 18 类缺陷分类学与数值阈值开展多轮 Sense–Act–Verify 迭代。
- **双道硬门禁（Guard & Policy）**：`guard` 冻结并核验 `\cite`/`\label`/`\ref`/`\caption` 内容键集合，防止静默删改；`policy` 差分拦截本轮新增的 `\resizebox`、裸 `\vspace`、滥 `\newpage`、`\tiny`/`\scriptsize` 等伪修复。
- **跨轮台账与原子回滚**：状态与备份隔离在工程内的 `.latex-studio/`（使用 `auxfiles/` 规避 Windows 保留字），识别“宣称已修又复发”的回归，并支持一键真实回滚。

---

## 2. 核心特性与架构演进

### 当前稳定基线（`v0.4.5` · DSH 原生插件）
- 🖥️ **MiKTeX 原生、零运行时依赖**：编译引擎、参考文献工具与 Poppler/Ghostscript 本地页图后端全部复用本地 MiKTeX，插件本体零外部运行时依赖。
- 🔄 **智能双路编译驱动**：有 Perl 时优先使用 `latexmk` 享受 `.fls` 依赖追踪；缺失时自动回落内置多趟驱动（按需穿插 `bibtex`/`biber`/`makeindex` 直至 `.aux` 指纹收敛）。
- 🛡️ **内容保全与原子写盘**：`vto_fix` 默认 `apply:false` 仅给 Diff 预览；真写前先备份至 `backups/rN/`，写后立刻过 Guard/Policy 校验，失败自动回滚。
- 📋 **跨轮次缺陷台账**：持久化在 `.latex-studio/state.json`，验证门禁自动识别回归项并降级 verdict。
- 🔒 **本地优先与隐私闸门（`uploadScope`）**：页图渲染默认全本地完成，`uploadScope` 默认为 `external-only`，严防未发表手稿未经授权外发。
- ⚙️ **完整图形化配置页**：内置 `lib/client.js` 浏览器半，在 DSH 插件管理面板实时编辑 17 个 `.volatile()` 字段并热保存。

### 正在推进的下一里程碑（`v0.5.0` · Companion Workbench）
在不破坏 `v0.4.5` 零依赖插件本体与全部 149 项单测的前提下，项目正在通过 GitHub 多人协作推进 `v0.5.0` 演进（详见 [`ARCHITECTURE.md`](./ARCHITECTURE.md) 与 [`ROADMAP.md`](./ROADMAP.md)）：
- **DSH 伴生可视化工作台**：通过薄桥接 `bridge/bridge.mjs` 复用现有 `lib/core/*`，新增 Python FastAPI 伴生服务与零构建 Web UI，共享 `.latex-studio/` 实现 **DSH 对话实时联动 + 独立交互操作（含离线回放）** 双模式；
- **确定性量化与学术工具融合**：引入 PaperFit 5 维确定性 `Program Score`、接回官方 Python A5 双栏空洞检测脚本，并集成 MiKTeX 内置 `synctex.exe`（页图点击 ↔ 源码双向跳行）与 `latexdiff.exe`（红删蓝增学术修订稿 PDF）；
- **高可观测前端交互**：一屏呈现多轮 VTO 时间轴、CodeMirror 源码编辑、`diff2html` 并排补丁审阅与 `img-comparison-slider` 修复前后卷帘对比。

---

## 3. 两套命令体系与实战

安装插件后，**3 套操作守则技能**（`latex-daily`、`latex-vto-loop`、`latex-fix-catalog`）会自动注册到 DSH 会话中。通常只需用自然语言提出需求，AI 即可按规范编排工具链。

### 3.1 怎么用（两个真实场景）

#### 场景 A：日常编译、错误排查与文档交付

当您需要编译一篇 LaTeX 文章并修正编译报错与参考文献时：

```text
用户：帮我把 paper/ 目录下的论文编译通过，参考文献也要对。

模型：latex_doctor({})                       ← 先体检，缺件会直接告诉你装什么
      latex_build({dir:"paper"})             ← 看 status / errors[{file,line}] / overfull
      …按 errors 的行号改 tex，再 latex_build…
      latex_lint({dir:"paper"})              ← 抓伪修复与引用/标签对账
      bib_tool({action:"audit", bib:"paper/refs.bib", tex:["paper/main.tex"]})
      latex_build({dir:"paper"})             ← 门禁：必须 status="passed" 才算交付
```

**判定标准**：`latex_build` 返回 `passed` 且 `errors` 为空。没有编译通过不算写完。

#### 场景 B：学术论文版面优化与压页（VTO 全流程）

当您的论文超过页数预算，需要进行视觉版面调优：

```text
用户：这篇双栏论文要压到 9 页，别删内容。

模型：vto_start({dir:"paper", pageBudget:9})     ← 冻结内容基线 + 记录当前页数
      vto_inspect({dir:"paper", pages:"all"})    ← 出页图 + 机检候选 + 带阈值的 checklist
      …逐页看图，按 checklist 的 id 记录缺陷（每项带 visual_indicators 与数值阈值）…
      vto_report({dir:"paper", defects:[{id:"A5", page:3, severity:"major", evidence:"左栏空洞 34%"}]})  ← 写入台账
      vto_fix({dir:"paper", file:"main.tex", find:"…", replace:"…"})        ← apply 默认 false：只看 diff
      vto_fix({…, apply:true})                   ← 备份 → 写 → guard 校验 → 失败自动回滚
      vto_verify({dir:"paper"})                  ← 五项门禁 + verdict + regressions + rollbackTo
      vto_report({dir:"paper", verdict:"pass", changes:[…]})
```

**判定标准**：`vto_verify` 的 `verdict` 为 `pass`/`pass_with_notes`，且 `checks.contentIntegrity` 严格通过（`\cite`/`\label`/`\ref`/`\caption` 一个都没丢）。任何一轮 `contentIntegrity` 失败都先回滚，不要继续叠改动。

---

### 3.2 完整工具矩阵（10 个原生工具）

#### 基础编译与静态诊断模块（Daily Tools）

| 工具名 | 核心职责 | 常用输入参数 | 关键输出 |
|---|---|---|---|
| `latex_doctor` | 环境体检 | `refresh`, `verifyPdfRead`, `pdfPath` | 引擎版本、Poppler/GS 后端状态、修复命令建议 `advice[]`、渲染探针 `renderProbe` |
| `latex_build` | 全自动多趟编译 | `dir` (必填), `entry`, `engine` (auto/pdflatex/xelatex/lualatex), `clean` | `status` (passed/failed/skipped), `via` (latexmk/builtin), `pages`, `pdfPath`, `errors[{file,line,message}]`, `overfull[]` |
| `latex_lint` | 源码静态规则门禁 | `dir` (必填), `entry`, `rules[]` | 伪修复告警（拦截 `\resizebox`、裸 `\vspace`、滥用 `\newpage` 等）、引用/标签对账、chktex 检查结果 |
| `bib_tool` | 参考文献全面治理 | `action` (lint/format/fill/audit，必填), `bib` (必填), `tex[]`, `write` | 结构问题清单、未引用项 `uncited[]`、正文缺引项 `missingInBib[]`；**解析不完整时强制拒绝写入** |

#### 视觉排版与版面优化闭环（VTO Loop Tools）

| 工具名 | 核心职责 | 常用输入参数 | 关键输出 |
|---|---|---|---|
| `vto_start` | 初始化排版优化轮次 | `dir`, `entry`, `pageBudget`, `template`, `columnType` | 冻结当前引用与文本哈希基线，创建 `.latex-studio/state.json` |
| `vto_inspect` | 视觉检测与页图渲染 | `dir`, `pdf`, `pages` (如 `"all"` 或 `"1-3"`), `dpi`, `focus`, `parse` | 输出页面图片 ContentBlock、18 类排版缺陷核对清单（含视觉特征与数值阈值）、台账状态 |
| `vto_fix` | 受限安全源码修复 | `dir`, `file`, `find`, `replace`, `apply` (默认 false), `round`, `force` | 变更 Diff、策略校验违规项、内容保全验证、原子备份路径；写入失败或违规自动回滚 |
| `vto_verify` | 多重门禁综合复核 | `dir`, `entry`, `pdf`, `pages`, `pageBudget`, `round` | 重新编译复检，输出 `verdict` (pass/fail/pass_with_notes)、门禁项明细、**回归项 `regressions[]`**、回滚建议 `rollbackTo` |
| `vto_report` | 沉淀轮次排版报告 | `dir`, `round`, `verdict`, `changes[]`, `defects[]`, `notes` | 生成可读 Markdown 报告与结构化 JSON 报告，持久化更新缺陷台账 |
| `vto_rollback` | 真实执行轮次文件回滚 | `dir`, `round`, `workDir` | 按该轮备份清单真实还原受损文件，返回 `restored[]` 恢复清单 |

> 📌 **参数基准规则**：`dir`、`bib`、`tex`、`latex_doctor.pdfPath` 相对 **DSH 会话工作区**；`entry`、`file`、`pdf` 相对 **`dir` 指定的工程目录**；绝对路径、盘符、UNC 与 `..` 越界一律拦截。

---

## 4. 快速安装与环境配置

### 4.1 环境要求

| 依赖项 | 必需性 | 说明 | 快速安装命令（Windows PowerShell） |
|---|---|---|---|
| **MiKTeX** | **必需** | 提供编译引擎、bib 工具、Poppler/Ghostscript 渲染组件以及 `synctex`/`latexdiff` | `winget install MiKTeX.MiKTeX` |
| **Strawberry Perl** | 推荐 | 激活 `latexmk` 依赖追踪与加速（缺失时自动回落内置多趟驱动） | `winget install StrawberryPerl.StrawberryPerl` |
| **chktex** | 可选 | LaTeX 源码语法风格静态检查 | `mpm --install=chktex` |
| **Python 3.11+** | `v0.5` 可选 | 仅在启用 Companion Workbench 伴生可视化工作台时需要 | `winget install Python.Python.3.12` |

### 4.2 首次一键配置与插件安装

```powershell
# 1. 一键配置 MiKTeX + Strawberry Perl + chktex + AutoInstall（可选）
powershell -ExecutionPolicy Bypass -File tools\setup-latex-stack.ps1

# 2. 打包并安装注册至本机 DSH desktop profile（完成后请重启 DSH）
node tools/install.mjs

# 3. 运行健康自检（期望 verdict: HEALTHY）
node tools/doctor.mjs
```

也可直接在 DSH 对话框中发送：*“我刚装好 dsh-latex-studio 插件，请帮我检查并一次性配置好所需的全部环境。”*，Agent 会自动通过 `latex_doctor` 引导完成全套配置。

---

## 5. 配置参数说明

全部 17 个配置项均标注 `.volatile()`，支持在 DSH 侧边栏 **插件 → dsh-latex-studio → 配置** 中实时修改并热保存：

| 配置项 | 默认值 | 作用与使用建议 |
|---|---|---|
| `enableDaily` | `true` | 是否加载日常编译线 4 个工具。修改后需重载插件生效。 |
| `enableVto` | `true` | 是否加载 VTO 版面闭环 6 个工具。修改后需重载插件生效。 |
| `uploadScope` | `'external-only'` | 隐私闸门：`external-only`（默认，绝不外发工作区内稿件）、`always`、`never`。 |
| `rendererOrder` | `['poppler', 'miktex-ghostscript', 'mineru-page']` | 页图渲染后端尝试顺序，按列表依次降级，本地优先。 |
| `popplerPath` | `''` | 自定义 `pdftoppm.exe` 路径，留空自动探测。 |
| `ghostscriptPath` | `''` | 自定义 Ghostscript（`mgs.exe`）路径，留空自动探测。 |
| `readPdfToolName` | `'read_pdf'` | 宿主注入的结构化 PDF 读取工具名。 |
| `latexCommand` | `''` | 编译驱动：留空自动判定（有 Perl 优先 `latexmk`，否则内置多趟）；也可显式指定引擎。 |
| `enableInstaller` | `true` | MiKTeX 下自动启用 `--enable-installer`，缺失宏包按需安装。 |
| `engineArgs` | `''` | 额外透传给 TeX 编译引擎的命令行参数。 |
| `compileTimeoutMs` | `300000` | 单次编译超时（毫秒，默认 5 分钟）。 |
| `renderTimeoutMs` | `60000` | 单次页图渲染超时（毫秒，默认 1 分钟）。 |
| `workDir` | `'.latex-studio'` | 工程内状态与中间产物目录（内部使用 `auxfiles/` 避开 Windows 保留名）。 |
| `pageBudget` | `null` | 目标页数预算；设置后 VTO 门禁严格核验总页数。 |
| `attachImagesPerRound` | `1` | 每轮诊断默认内联回传到对话窗口的页图张数（`0` 表示仅文本清单）。 |
| `enableChktex` | `false` | 是否在 `latex_lint` 中启用外部 `chktex` 检查。 |
| `chktexPath` | `''` | 自定义 `chktex.exe` 路径，留空按 `PATH` 查找。 |

---

## 6. 仓库目录与文档体系

```text
dsh-latex-studio/
├── README.md                   # 项目门面、快速上手与工具/配置速查
├── ARCHITECTURE.md             # 完整系统架构书（v0.4.5 现状全解 + v0.5 演进架构）
├── ROADMAP.md                  # 版本演进路线图与多协作者并行 Workstream 规划
├── CONTRIBUTING.md             # GitHub 协作规范、AI 辅助开发规约与本地门禁
├── CHANGELOG.md                # 版本变更记录
├── agent_kb/                   # 面向无上下文贡献者与 AI Coding Agent 的纯文本知识库
│   ├── README.md               #   知识库索引与按角色上下文加载清单
│   ├── 01_paperfit_methodology.md   # PaperFit 论文方法学、18-ID 全表与双轨评分体系
│   ├── 02_core_modules_reference.md # v0.4.5 全部模块与真实导出函数纯文本手册
│   ├── 03_environment_and_gotchas.md# 本机工具链实测事实与 Windows/DSH 踩坑录
│   └── 04_workbench_contracts.md    # v0.5 Companion Workbench 冻结接口契约
├── .github/                    # GitHub Issue / PR 协作模板
├── docs/                       # 内核维护者文档（INTERFACES / DEVELOPMENT / ACCEPTANCE / upstream）
├── lib/                        # 插件核心代码（零运行时依赖）
│   ├── index.js                #   DSH 宿主入口与 Schema 注册
│   ├── client.js               #   DSH 插件面板配置页（lazy-CJS 工厂）
│   ├── config.js               #   DEFAULTS 与 volatile 解包单一真源
│   ├── core/                   #   14 个纯 Node ESM 内核模块（零 DSH 依赖）
│   ├── tools/                  #   DSH 工具接入层（daily.js / vto.js）
│   ├── data/                   #   6 份 PaperFit 规则与模板 JSON 资产
│   └── vendor/                 #   旧宿主 Schemastery pre-volatile 兼容兜底
├── skills/                     # 随包自注册的 3 套操作技能（latex-daily / vto-loop / fix-catalog）
├── test/                       # 12 个测试集、149 项自动化单测（node:test）
├── tools/                      # doctor / install / build-preview / verify-package / setup 脚本
├── locale/                     # 中英双语展示元数据
├── cordis.patch.yml            # DSH 插件 Patch 声明（不携带 config 默认值）
└── THIRD_PARTY_NOTICES.md      # 第三方开源许可与归属声明
```

---

## 7. 质量保证、测试与参与贡献

```powershell
# 运行全量单测（聚合入口，要求 0 failed, 0 skipped）
npm test

# 按关键字运行子集测试
node test/run-all.mjs vto
node test/run-all.mjs docs

# 运行环境与部署自检
node tools/doctor.mjs

# 运行发布前封装自证（打包白名单、解包 apply 注册与 client 工厂校验）
npm run verify:package
```

欢迎通过 GitHub Issue 与 Pull Request 参与共建，尤其是 `v0.5.0` Companion Workbench 的各条并行 Workstream。提交前请阅读 [`CONTRIBUTING.md`](./CONTRIBUTING.md) 并按 [`agent_kb/`](./agent_kb/README.md) 对齐接口契约。

---

## 8. 常见问题排查（FAQ）

### Q1: 提示找不到 TeX 引擎或编译被 skipped？
请确认已安装 MiKTeX，且引擎所在目录（如 `D:\MiKTeX\miktex\bin\x64`）可用；运行 `node tools/doctor.mjs` 可直接看到探测路径与安装建议。

### Q2: 为什么 `latex_build` 回落到了内置多趟驱动？
`latexmk` 依赖 Perl 解释器。若系统未安装 Perl（且未探测到 Git 自带 Perl），插件会自动使用自研多趟驱动（监控 `.aux` 指纹收敛），功能等价。

### Q3: 为什么 `vto_inspect` 默认每轮只回传 1 张页图？
为避免高分辨率图片迅速耗尽上下文窗口；可通过配置 `attachImagesPerRound` 调整，或按返回建议定向检查指定页码。

### Q4: 更新插件代码后如何让 DSH 生效？
重新执行 `node tools/install.mjs` 后，**完全退出并重启 DSH 桌面端**。

---

## 9. 开源许可证与致谢

- 本项目采用 [MIT License](./LICENSE) 开源。
- 视觉排版优化（VTO）分类体系、数值阈值与闭环方法学参考论文 **PaperFit**（`arXiv:2605.10341`，UCAS / Shanghai AI Lab / SJTU，MIT 许可）。
- 详细第三方规范与代码归属见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。

[![](https://img.shields.io/badge/powered_by-dsh-4D6BFE?style=flat-square&logo=deepseek&logoColor=white)](https://github.com/deepseek-ai/deepseek-harness)
