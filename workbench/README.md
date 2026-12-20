# dsh-latex-studio 伴生可视化工作台（Workbench · v0.7.1）

零构建瑞士校样台前端 + FastAPI 伴生服务 + Node 薄桥接（`bridge/bridge.mjs`），直接复用本机 MiKTeX、DeepSeek Harness (DSH) 与 `dsh-latex-studio` 插件内核（`lib/core/*`）。

## 一、3 分钟虚拟环境初始化与启动

```powershell
# 1. 一键创建 Python 虚拟环境 .venv 并安装依赖（FastAPI / Uvicorn / pytest）
pwsh -NoProfile -ExecutionPolicy Bypass -File .\workbench\setup_venv.ps1

# 2. 启动工作台服务（默认监听 http://127.0.0.1:8765）
.\.venv\Scripts\python.exe workbench\app.py
```

启动后在浏览器打开 `http://127.0.0.1:8765`。

## 二、核心能力一览

- **VSCode LaTeX Workshop 风格三栏协作**：
  - **左栏（源码工作区）**：源码行号浏览（自动高亮编译错误与溢出磅值）、行级 Diff 对比、在线编辑（支持 `Ctrl+S` 保存校验重编译与源码导出）；DSH 改写源码时实时同步。
  - **中栏（实时 PDF 预览校样台）**：高清逐页渲染、历史版本快照下拉（`v0 / v1 / ...`）与一键恢复、原稿 vs 修订版左右卷帘对比、一键导出编译生成的真实 PDF。
  - **右栏（双标签分离）**：
    - **`DSH 对话`**：直连本机 `dsh --profile headless --session-id`，支持真正带上下文记忆的多轮连续聊天、完整 Markdown 回复、可折叠工具调用明细（实时流式推送）；
    - **`诊断与门禁`**：独立展示确定性质量分、版本趋势折线、溢出行号跳转、Guard 内容保全与 Policy 反伪修复双门禁、文档结构与 BibTeX 文献对账，以及断网演示保底的「离线预设单步演示」。
- **三种打开方式**：点击顶栏「+ 导入」支持 **上传 `.tex / .zip` 模板包**（防 Zip-Slip 穿越、兼容 GB18030、自动剥壳探测主入口）、**LaTeX 模板导入**（中文 `ctexart` / IEEE 双栏 / 英文 `article` 开箱即编译）、**连接本地目录**（直接挂载本机论文目录，与 DSH Desktop 或终端 CLI 双向实时同步）。
- **内置三套真实演示样例**：
  - `wide_table`：英文单栏超宽 8 列表格 + 超长单行公式（`pdflatex`，`80 → 100`）；
  - `chinese_ctex`：中文 `ctexart`（自动 `XeLaTeX`）+ 孤立文献审计 + 拦截 `\tiny`；
  - `ieee_twocol`：IEEE 双栏 `IEEEtran` 跨栏表格（`table*`）+ 拦截 `\resizebox`。

## 三、自动化测试命令

```powershell
# Python 单元测试（打分、差异、安全导入、修复引擎）
.\.venv\Scripts\python.exe -m pytest workbench\tests -v

# 前端 ES Module 语法校验
Get-ChildItem workbench\web\js\*.js | ForEach-Object { node --check $_.FullName }

# 插件内核 150 项自动化单测 + 封装自检
npm test
npm run verify:package
```

更详细的测试清单、项目文档写作蓝图与 20 分钟 PPT 剧本，请参阅根目录 [`TEAM_HANDOFF.md`](../TEAM_HANDOFF.md)。
