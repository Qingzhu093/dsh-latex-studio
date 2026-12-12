# Contributing to `dsh-latex-studio`

感谢你参与 `dsh-latex-studio` 的共建。本仓库采用**基于 GitHub 的规范化开源协作流程**，同时原生拥抱 **AI Coding Agent 辅助开发**。在提交第一行代码前，请花 3 分钟通读以下约定。

---

## 1. 上手阅读顺序（无上下文快速对齐）

1. **先读** [`agent_kb/05_task_cards.md`](./agent_kb/05_task_cards.md)：30 秒项目介绍、演示故事、名词小词典，以及六张任务卡（找到属于你的那张）。
2. 再读 [`ARCHITECTURE.md`](./ARCHITECTURE.md) 的第 1～3 节，了解插件现有能力。
3. 动手写代码前读 [`agent_kb/04_workbench_contracts.md`](./agent_kb/04_workbench_contracts.md)（数据格式），遇到编译/路径问题查 [`03_environment_and_gotchas.md`](./agent_kb/03_environment_and_gotchas.md)。
4. 想知道进度与里程碑，看 [`ROADMAP.md`](./ROADMAP.md)。

---

## 2. GitHub 协作与分支规范

### 2.1 分支模型
- **`master`**：主干保护分支，任何时刻必须保持 `npm test` 与 `npm run verify:package` 全绿。**禁止直接向 `master` 强推（force-push）或提交未经自检的代码。**
- **功能/修复分支**：从最新的 `master` 切出，命名规范如下：
  - `feat/ws1-backend`
  - `feat/ws2-scoring`
  - `feat/ws3-fixer`
  - `feat/ws4-web-left`
  - `feat/ws5-web-right`
  - `feat/ws6-demos`
  - `fix/<short-description>` / `docs/<short-description>`

### 2.2 Commit 信息规范（Conventional Commits）
采用简洁明确的 Conventional Commits 格式：
```text
feat(workbench): add compute_score with fixed deduction rules
fix(bridge): print a single JSON line on stdout
docs(kb): clarify the events field in the state contract
test(scoring): cover overfull cap and page budget cases
```

### 2.3 文件所有权与低冲突协作
- 为避免多人并行开发产生大量合并冲突，请严格在你的[任务卡](./agent_kb/05_task_cards.md)列出的文件范围内修改。
- 如确需调整共享契约文件（如 `agent_kb/04_workbench_contracts.md` 或 `workbench/web/js/main.js`），请先开 Issue 或在 PR 中 `@maintainer` 对齐后再合并。

---

## 3. AI 辅助开发协作规约

本项目鼓励使用 AI 编程助手（DeepSeek Harness、Antigravity、Claude Code、Cursor 等）提升开发效率，但为防止 AI 产生架构漂移或破坏既有约束，请遵循以下三条规约：

1. **先喂知识库再写代码**：开新会话让 AI 写代码时，把 [`agent_kb/README.md`](./agent_kb/README.md) 中你所属 Workstream 对应的 2~3 篇知识库文档作为上下文传入，明确要求 AI 遵守冻结的 JSON 契约与目录边界。
2. **严禁破坏 5 条硬红线**：
   - 绝不在 `lib/core/*` 中引入 `@deepseek-ai/*` 或外部运行时依赖；
   - 绝不创建名为 `aux/` 的目录（一律用 `auxfiles/`）；
   - 绝不往 `cordis.patch.yml` 里写入 `config:` 默认值块；
   - 绝不用 `shell=True` 拼接可能含空格/中文的路径命令；
   - 绝不向仓库提交包含 UTF-8 BOM、乱码（`U+FFFD`）或真实 API Key 的文件。
3. **人工审阅与实测**：所有 AI 生成的代码必须由提交者本人跑通测试、核对 diff 并确认理解其逻辑后再提 PR。

---

## 4. 提交 PR 前的本地必跑门禁

根据你改动范围，提交 Pull Request 前请务必在终端（Windows 推荐使用 PowerShell 7 `pwsh`）执行对应检查：

```powershell
# 改动涉及插件本体（lib / skills / docs / README / package.json）时必跑：
npm test
node tools/doctor.mjs
npm run verify:package

# 改动涉及 Python Companion Workbench（workbench/）时必跑：
pytest workbench/tests

# 检查工作区无多余临时产物（如 *.tgz / .latex-studio / 密钥）
git status
```

请使用仓库自带的 [PR 模板](./.github/PULL_REQUEST_TEMPLATE.md) 填写变更摘要、关联 Issue、测试证据与截图（前端 PR 建议附带界面截图）。
