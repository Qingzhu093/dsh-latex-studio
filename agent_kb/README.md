# `agent_kb` — 贡献者与 AI 协作者共享知识库

本目录存放 `dsh-latex-studio` 的**高密度纯文本知识库**，同时服务于两类读者：
1. **无上下文的新协作者**：无需翻阅数千行源码或 47 页英文论文，即可快速建立完整的领域与工程认知；
2. **AI Coding Agent（如 DeepSeek Harness / Antigravity / Claude Code / Cursor）**：作为精准、低噪声的上下文挂载文档，确保 AI 生成代码时严格遵守架构分层、命名规范、环境坑点与冻结接口契约。

---

## 知识库索引

| 文件 | 主题 | 核心内容 |
| :--- | :--- | :--- |
| [01_paperfit_methodology.md](./01_paperfit_methodology.md) | **学术方法学与前沿参考** | PaperFit (`arXiv:2605.10341`) 全文核心精炼：VTO 数学定义、5 条硬约束优先序、18 类缺陷全表、三层修复动作、六基线实验数据、Program/VLM 双轨评分与 Error Analysis；以及 DocReward / LaTeX2Layout / `papilot` / `byotex-ai` 借鉴点 |
| [02_core_modules_reference.md](./02_core_modules_reference.md) | **现有代码全量模块手册 (`v0.4.5`)** | 逐模块说明 `lib/index.js`、`lib/config.js`、`lib/client.js`、14 个 `lib/core/*.js`（含真实导出函数签名与内部机制）、10 个 DSH 工具、6 份数据资产与 3 套自注册技能 |
| [03_environment_and_gotchas.md](./03_environment_and_gotchas.md) | **运行环境事实与历史踩坑录** | Windows + MiKTeX 实测工具链（含 `synctex.exe`/`latexdiff.exe`）、Python/Node 基线、Windows 保留名 `aux` / Poppler 绝对路径 / 日志乱码 / Schemastery 兼容兜底 / 发包白名单等真实故障经验 |
| [04_workbench_contracts.md](./04_workbench_contracts.md) | **`v0.5` 伴生工作台冻结契约** | `bridge/bridge.mjs` CLI 协议、FastAPI 全部 HTTP 路由与完整 JSON 示例、`RoundSnapshot` / `DefectItem` / `ProgramScore` 数据结构、零构建前端组件栈与模块间通信约定 |

---

## 按协作角色推荐的上下文加载清单

当你在本地启动 AI 编程助手协助开发某一 Workstream 时，**无需把整个仓库塞进上下文**，按下方清单精准加载对应文件即可：

- **通用入门（全员首次阅读）**：`ARCHITECTURE.md` + `ROADMAP.md`
- **WS-1（插件入口微增强 / `bridge.mjs` / FastAPI 网关）**：`02_core_modules_reference.md` + `03_environment_and_gotchas.md` + `04_workbench_contracts.md`
- **WS-2（Python 确定性评分 / A5 机检 / SyncTeX / Latexdiff）**：`01_paperfit_methodology.md` + `03_environment_and_gotchas.md` + `04_workbench_contracts.md`
- **WS-3（多轮 VTO 闭环调度与离线回放模式）**：`01_paperfit_methodology.md` + `02_core_modules_reference.md` + `04_workbench_contracts.md`
- **WS-4 / WS-5（零构建可视化前端工作台）**：`ARCHITECTURE.md` + `04_workbench_contracts.md`（外加 `01_paperfit_methodology.md` 第 3 节 18-ID 速查表）
- **WS-6（可控缺陷注入器、基准样例与端到端验收）**：`01_paperfit_methodology.md`（Table 2 扰动策略）+ `03_environment_and_gotchas.md` + `04_workbench_contracts.md`

---

## 维护约定

1. 本目录属于维护者与协作者文档，**不包含在 `package.json` 的 `files` 发布白名单中**，不会增大 npm/DSH 插件包体积。
2. 任何接口字段或模块导出变更，必须先更新 `04_workbench_contracts.md`（或 `docs/INTERFACES.md`），并在 PR 描述中显式标注。
3. 所有文件必须保持**无 BOM 的标准 UTF-8 编码**，禁止使用会损坏中文字符的写入工具。
