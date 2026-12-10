# 02 — `v0.4.5` 全量代码模块纯文本手册

> **目标**：让任何协作者或 AI Coding Agent **无需逐个打开源码文件**，即可准确获知 `dsh-latex-studio` 当前每一个文件的职责、真实导出函数签名、数据结构与调用约定。  
> **核实基线**：`dsh-latex-studio` v0.4.5（Node ESM，零运行时依赖，149 项自动化测试全部通过）。

---

## 1. 顶层入口与配置层（`lib/`）

### `lib/index.js` — DSH 插件宿主入口
- **职责**：声明 Cordis 插件元信息（`name = 'dsh-latex-studio'`, `inject = ['tools']`）、导出全部 `.volatile()` 化的 `Config` Schema、在同步 `apply(ctx, config)` 中按开关注册工具集与技能包，并向 `settings` 服务声明自定义配置页（`configure({ auto: false })`）。
- **关键导出**：`name`, `inject`, `Config`, `Schema`, `SCHEMA_SOURCE` (`'host' | 'vendored'`), `VOLATILE_CONFIG_SUPPORTED`, `selectSchema(peer)`, `apply(ctx, config)`。
- **关键设计**：
  - `apply()` 必须保持**同步**，避免加载顺序竞态；
  - `selectSchema(peer)` 在加载期检测宿主 `@deepseek-ai/schemastery` 是否支持 `.volatile()`，若遇到旧版 peer 树自动回退至 `lib/vendor/schemastery.mjs`。

### `lib/config.js` — 配置单一真源
- **职责**：维护全部 17 个配置项的 `DEFAULTS` 冻结对象，提供 volatile 引用解包与字段归一化，确保配置契约在 `lib/index.js` Schema 与内核之间完全一致（由 `test/config.test.mjs` 钉死）。
- **关键导出**：`DEFAULTS`, `isVolatileRef(value)`, `configSnapshot(value)`, `markVolatile(schema)`, `normalizeField(key, value)`, `normalizeConfig(raw)`, `liveConfig(raw)`。
- **17 个配置字段分组**：
  - 命令总开关：`enableDaily` (`true`), `enableVto` (`true`) —— **加载期决策，修改需重载插件**
  - 编译链：`latexCommand` (`''`), `enableInstaller` (`true`), `engineArgs` (`''`), `compileTimeoutMs` (`300000`)
  - 页图渲染：`rendererOrder` (`['poppler', 'miktex-ghostscript', 'mineru-page']`), `popplerPath` (`''`), `ghostscriptPath` (`''`), `renderTimeoutMs` (`60000`)
  - PDF 读取与隐私：`uploadScope` (`'external-only'`), `readPdfToolName` (`'read_pdf'`)
  - VTO 编排：`workDir` (`'.latex-studio'`), `pageBudget` (`null`), `attachImagesPerRound` (`1`)
  - 可选静态检查：`enableChktex` (`false`), `chktexPath` (`''`)

### `lib/client.js` — 浏览器半（DSH 插件面板配置页）
- **职责**：单文件手写 lazy-CJS 工厂（`window.__ModuleLoader__.load({ id: "dsh-latex-studio", factory })`），仅 `require("react")`，无构建步骤。渲染 6 张配置卡片与中英双语字典，通过宿主 `configForms` 控制器调用 `form.set` / `form.unset` / `form.mutate` 实时落盘。
- **双槽位注册**：同时注册至 `plugins.bundle.config`（key: `dsh-latex-studio`）与 `plugins.row.config`（key: `dsh-latex-studio#latex-studio`），且主动探测多个候选命名空间以规避旧版宿主“配置表单不可用”告警（v0.4.4 修复）。

---

## 2. 零依赖核心层（`lib/core/*`，14 个纯 Node ESM 模块）

> **铁律**：本目录下所有模块严禁 `import @deepseek-ai/*`，可在任何 Node 22+/24+ 环境或 `bridge/bridge.mjs` 中直接导入调用。

| 模块 | 行数 | 关键导出签名 | 核心机制与输入输出要点 |
| :--- | :---: | :--- | :--- |
| **`paths.js`** | 108 | `PathError`, `isAbsoluteLike(raw)`, `resolveWorkspacePath(input, root, label)`, `resolveInside(root, candidate)`, `requireWorkspacePath(input, label)` | **路径词法安全守卫的唯一实现**。拒绝绝对路径、Windows 盘符、UNC 路径与 `..` 越界逃逸，防止工具误读/误删工作区外文件。 |
| **`rules.js`** | 333 | `FORBIDDEN`, `forbiddenRule(id)`, `hashText(text)`, `normalizeSources(texSources)`, `extractProtected(texSources)`, `snapshot(texSources)`, `verifySnapshot(snap, texSources)` | **规则与受保护对象提取单一真源**。统一维护 5 类伪修复禁令与 `\cite`/`\label`/`\ref`/`\caption` 提取逻辑，供 `policy`/`guard`/`lint` 共用。 |
| **`env.js`** | 433 | `ENGINES`, `miktexBinCandidates()`, `resolveTool(name, extraDirs)`, `resolvePerl()`, `latexmkStatus()`, `probeVersion(...)`, `probeEnv(config)`, `_clearResolveCache()` | **工具链探测与环境体检**。依次扫描 `PATH` → `D:\MiKTeX\miktex\bin\x64` → `%LOCALAPPDATA%\Programs\MiKTeX\...` → 注册表，识别引擎、bib 工具、Poppler、Ghostscript、Git 自带 Perl 与 `chktex`，缺失项生成可执行的 `advice[]`。 |
| **`compile.js`** | 553 | `MAX_PASSES` (4), `detectEngine(texSource, dir)`, `splitEngineArgs(text)`, `buildWithLatexmk(opts)`, `build(opts)` | **双路编译驱动**。有 Perl 且未强制单引擎时优先跑 `latexmk`；否则走自研多趟驱动（引擎 → 按需 `bibtex`/`biber`/`makeindex` → 监控 `.aux` 指纹稳定收敛）。输出严格隔离到 `<workDir>/build` 与 `<workDir>/auxfiles`，自动检测中文 `ctex` 切 `xelatex`。 |
| **`logparse.js`** | 265 | `parseLatexLog(text)`, `needsRerun(report)`, `auxFingerprint(text)` | **TeX 日志结构化解析器**。用括号栈追踪多文件嵌套上下文，解析 `-file-line-error` 定位 `errors[{file, line, message}]`，提取 `overfull`/`underfull`（含 pt 溢出量）、`missingCitations`、`missingRefs`、页数及 rerun 信号。 |
| **`lint.js`** | 525 | `extractProtected(texSources)`, `lintProject({ dir, entry, rules, config })` | **静态源码门禁与图文距离分析**。扫描伪修复语法、引用/标签对账、B1 图表与首次引用距离；按 `enableChktex` 以三态（`used`/`skipped`/`unavailable`）集成外部 `chktex`。 |
| **`bib.js`** | 453 | `parseBib(text)`, `bibAction({ action, bibPath, texFiles, write, config })` | **参考文献四动作引擎**（`lint` / `format` / `fill` / `audit`）。优先借 `biber --tool` 校验格式化；`fill` 走 Crossref 仅补缺不覆盖；`audit` 做正反双向对账；解析不完整（`complete: false`）时硬性拒绝写入。 |
| **`render.js`** | 548 | `BACKENDS`, `resolveExecutable(...)`, `runCommand(...)`, `decodeToolOutput(raw)`, `countPdfPages(pdfPath, opts)`, `parsePages(spec, total)`, `readPngSize(file)`, `renderPages(opts)` | **本地页图光栅化降级链**。顺序尝试 `poppler` (`pdftoppm`) → `miktex-ghostscript` (`mgs.exe`) → `mineru-page`。内置 Windows UTF-16/CP936 输出防御解码，并在 `pdfinfo` 失败时回退扫描 PDF 原文 `/Count` 获取总页数。 |
| **`guard.js`** | 173 | `snapshot(texSources)`, `verifySnapshot(snapshotRecord, texSources)`, `SECRET_PATTERNS`, `scanSecrets(text)` | **内容保全与敏感凭据门禁**。比对修复前后受保护键集合与文件 SHA-256，产出 `ok` / `protectedLost` / `drift`；`scanSecrets` 拦截 `sk-`/`ghp_`/`AKIA` 等密钥误写。 |
| **`policy.js`** | 158 | `matchRule(rule, text)`, `diffRule(rule, before, after)`, `checkPolicy(before, after, opts)`, `scanForbidden(text)`, `describeViolations(violations)` | **伪修复差分拦截器**。核心 `checkPolicy(before, after)` 只报告本次修改**净新增**的禁用排版写法，确保合法增量修复不被旧稿历史债阻塞。 |
| **`state.js`** | 481 | `STATE_VERSION` (2), `DEFAULT_MAX_ROUNDS` (5), `SUBDIRS`, `workPaths(workDir)`, `resolveWorkDir(projectDir, name)`, `ensureDirs`, `newState`, `withLedger`, `upsertLedger`, `loadState`, `loadStateSafe`, `saveState`, `nextRound`, `isRoundBudgetExhausted`, `backupFiles`, `readBackupManifest`, `rollback`, `recordRound`, `loadRoundRecord`, `latestRoundRecord` | **跨轮次状态机、台账与事务快照**。管理 `.latex-studio/` 原子写盘、缺陷台账按 `id+page` upsert 与回归识别、写前备份至 `backups/rN/` 及 `manifest.json` 真实文件还原。 |
| **`report.js`** | 227 | `CATEGORIES`, `defectProgress(data)`, `ledgerProgress(ledger, round)`, `renderReportMarkdown(round, data)`, `writeRoundReport(workDir, round, data)` | **轮次诊断报告生成器**。直接从台账数据计算进度表并输出 `reports/round-N.md` 与 `.json`，避免模板占位符漂移。 |
| **`pdfread.js`** | 138 | `UPLOAD_SCOPES`, `PDF_VIEWS`, `LOCAL_VIEWS`, `DEFAULT_SCOPE`, `normalizeScope`, `isLocalView`, `checkPdfRead(config, opts)`, `describeGate(gate)` | **隐私上传闸门**。实现 `external-only` / `always` / `never` 三态控制，确保用户工作区内的未发表手稿未经显式授权绝不外发第三方解析。 |
| **`skillpack.js`** | 160 | `SKILL_NAME_RE`, `parseSkillDocument(text)`, `loadSkillPack(skillsDir)`, `registerSkillPack(service, skills, opts)` | **随包技能加载与自注册器**。解析 `skills/*/SKILL.md` frontmatter 并通过 `ctx.skills.register()` 挂入宿主生命周期。 |

---

## 3. DSH 工具接入层（`lib/tools/`）与参数基准

- `lib/tools/daily.js`：注册 `latex_doctor`、`latex_build`、`latex_lint`、`bib_tool`。
- `lib/tools/vto.js`：注册 `vto_start`、`vto_inspect`、`vto_fix`、`vto_verify`、`vto_report`、`vto_rollback`。

**统一参数与安全约定（由 `test/params.test.mjs` 强制约束）**：
- `dir`、`bib`、`tex`、`latex_doctor.pdfPath`：相对**会话工作区根**；
- `entry`、`file`、`pdf`：相对 **`dir` 指定的工程根**；
- 所有具有写入、删除或外部上传副作用的布尔参数（`apply`、`write`、`clean`、`force`、`parse`、`consent`、`verifyPdfRead`）默认值一律为 **`false`**。

---

## 4. 数据资产（`lib/data/*.json`）与技能包（`skills/`）

- **6 份 JSON 数据资产**（溯源至 PaperFit MIT 规范，记录在 `docs/upstream/paperfit/MANIFEST.json`）：
  - `vto_taxonomy.json`：18 个缺陷的完整定义、严重度、视觉特征与修复指引；
  - `layout_rules.json`：A1/A2/A4/A5/B1/B2/B3 等数值阈值；
  - `templates.json`：主流学术模板的栏式、页数预算与宏约束（如 ICLR/IEEE/CVPR 等）；
  - `content_boundaries.json`：各章节字数与边界提示规则；
  - `writing_rules.json`：有界语义润色的词数修改上限与禁改章节；
  - `agent_roles.json`：PaperFit 上游多角色职责元数据。
- **3 套自注册技能守则（`skills/`）**：
  - `latex-daily/SKILL.md`：日常编译排错流程与首次一次性全套环境配置指南；
  - `latex-vto-loop/SKILL.md`：VTO 多轮循环状态机、台账与门禁操作守则；
  - `latex-fix-catalog/SKILL.md`：18 类缺陷的检测信号、允许手法、禁用伪修复与验收指标目录。
