# docs 索引

本目录存放**核心插件维护者文档与只读上游规范**。仓库顶层还提供了面向所有读者、协作者与 AI Coding Agent 的全局文档体系。

## 顶层文档导航（仓库根目录）

| 路径 | 面向读者 | 核心内容 |
| :--- | :--- | :--- |
| [README.md](../README.md) | 所有用户与初访者 | 项目简介、快速安装、实战示例、10 工具与 17 配置项速查 |
| [ARCHITECTURE.md](../ARCHITECTURE.md) | 架构理解者与新协作者 | 完整系统架构说明（v0.4.5 全量梳理 + v0.5 Companion Workbench 演进蓝图） |
| [ROADMAP.md](../ROADMAP.md) | 维护者与协作者 | 版本演进路线图、6 条并行 Workstream、里程碑与验收场景 |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | GitHub 贡献者 | 分支/Commit/PR 规范、AI 辅助开发上下文加载规约与本地门禁 |
| [agent_kb/](../agent_kb/README.md) | 新协作者 & AI Agent | 高密度纯文本知识库（论文方法学、模块手册、环境踩坑录、冻结接口契约） |
| [CHANGELOG.md](../CHANGELOG.md) | 所有用户 | 版本变更历史 |

## 本目录文档（`docs/`，内核维护者）

| 文件 | 读它做什么 | 状态 |
| :--- | :--- | :--- |
| [INTERFACES.md](./INTERFACES.md) | `lib/core/*` 与 `lib/tools/*` 模块接口契约、参数基准表 | 现行，改动需同步 |
| [ACCEPTANCE.md](./ACCEPTANCE.md) | 可复现的验收命令与判据 | 现行 |
| [DEVELOPMENT.md](./DEVELOPMENT.md) | **内核维护者总入口**：配置机制、环境配方、排错、已知债与历史记录 | 现行 |
| [paperfit-notes.md](./paperfit-notes.md) | PaperFit 方法学笔记与工具映射 | 现行 |
| [upstream/paperfit/](./upstream/paperfit/) | PaperFit 上游原文（MIT）+ `MANIFEST.json`（逐文件 sha256） | **只读参考**，不随包发布、不注册为技能 |

## 维护约定

- `docs/`、`agent_kb/`、顶层协作文档与只读上游参考**均不随 npm 包发布**（`package.json` 的 `files` 白名单仅包含运行时必需资产）。
- 名词一律使用本插件约定（`vto_*` 工具、`.latex-studio` 工作目录、`auxfiles/` 辅助目录、`dir` 工程相对路径等）。
- 文档内由 `test/docs.test.mjs` 钉住的字段数、工具名、参数名与 UTF-8 无 BOM 编码必须在改动后跑通验证。
