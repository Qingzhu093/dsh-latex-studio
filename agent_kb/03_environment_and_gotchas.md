# 03 — 运行环境事实、工具链清单与工程踩坑录

> **用途**：沉淀本仓库在 Windows + MiKTeX + DSH 环境下实测确认的环境事实与真实故障教训，防止新协作者和 AI Agent 反复踩相同的坑。

---

## 1. 实测工具链基线（Windows 11）

| 组件 | 实测状态与路径 / 版本 | 在项目中的角色 |
| :--- | :--- | :--- |
| **Node.js** | `>=22.19.0` 或 `>=24.0.0`（本机 24.x） | 运行 `dsh-latex-studio` 插件本体、149 项单测与 `bridge/bridge.mjs` |
| **Python** | `3.11+`（本机实测 `3.14.7`） | 运行 `v0.5` `workbench/` FastAPI 伴生服务、5 维量化评分、VTO 编排与扰动工具 |
| **MiKTeX** | `D:\MiKTeX\miktex\bin\x64` | 本地 TeX 发行版硬依赖 |
| ├ `pdflatex.exe` / `xelatex.exe` / `lualatex.exe` | 已实测可用 | 核心编译引擎（含中文 `ctex` 自动切 `xelatex`） |
| ├ `latexmk.exe` | 已实测可用（依赖 Perl，可自动探测 Git 自带 Perl） | 优先编译驱动；无 Perl 时自动回退自研多趟驱动 |
| ├ `bibtex.exe` / `biber.exe` / `makeindex.exe` | 已实测可用 | 参考文献与索引生成；`biber --tool` 亦用于 `.bib` 校验 |
| ├ `pdftoppm.exe` / `pdfinfo.exe` (Poppler 24.04) | 已实测可用（随 MiKTeX 自带） | 首选本地零上传 PDF 页图光栅化后端 |
| ├ `mgs.exe` (Ghostscript 9.25) | 已实测可用（随 MiKTeX 自带） | 第二级本地零上传 PDF 页图降级后端 |
| ├ **`synctex.exe`** | **已实测存在** (`D:\MiKTeX\miktex\bin\x64\synctex.exe`) | `v0.5` PDF 页面坐标 ↔ `.tex` 源码行双向精准跳转 |
| ├ **`latexdiff.exe`** (`latexdiff-fast.exe`) | **已实测存在** (`D:\MiKTeX\miktex\bin\x64\latexdiff.exe`) | `v0.5` 对比两版 `.tex` 生成红删蓝增学术审稿修订稿 PDF |
| └ `miktex-chktex.exe` | 可选可用（默认关闭） | 外部 LaTeX 风格静态检查 |
| **DSH 桌面端** | `>=0.2.0-rc.2`（已验证兼容 `v0.2.2`） | 插件运行宿主；profile 位于 `%USERPROFILE%\.dsh` |

---

## 2. 必须牢记的 8 条真实踩坑红线

### 坑 1：Windows 保留设备名 —— 严禁创建名为 `aux/` 的目录
- **事故**：早期工作目录把编译器辅助目录命名为 `.latex-studio/aux/`，导致 Windows 下的 `Copy-Item`、`Robocopy`、资源管理器和压缩工具直接失败。
- **规则**：辅助目录**必须且只能命名为 `auxfiles/`**。`test/docs.test.mjs` 已写死自动化断言防止文档和代码回退。

### 坑 2：含空格与中文的路径 —— 子进程严禁字符串拼接命令
- **事实**：本地开发路径常含空格和中文（例如 `d:\Documents\deepseek harness\DSH插件管理`），且 Windows 下的 Poppler（`pdftoppm.exe`）**不接受正斜杠相对路径，必须传绝对路径**。
- **规则**：
  - Python 调外部 CLI（`node` / `synctex.exe` / `latexdiff.exe`）一律用 `subprocess.run([exe, arg1, arg2], shell=False)` 数组传参，严禁 `shell=True` 拼命令字符串；
  - 涉及 Poppler / SyncTeX 时先 `os.path.abspath()` 转为规范绝对路径。

### 坑 3：MiKTeX 控制台输出编码混杂（UTF-8 / CP936 / UTF-16）
- **事实**：Windows 简体中文环境下，`pdfinfo`、`mgs` 或 MiKTeX 引擎报错时可能吐出 GBK (CP936) 时区字节甚至 UTF-16LE 片段，严格 UTF-8 解码会直接抛 `UnicodeDecodeError`。
- **规则**：Python 读取子进程 stdout/stderr 一律传 `encoding="utf-8", errors="replace"`（或先读 `bytes` 再按 UTF-8 → GBK 回退解码）；日志解析优先直接经 `bridge.mjs` 复用已经过防御处理的 `lib/core/logparse.js`。

### 坑 4：PowerShell 写入中文文件易引入 BOM 或 ANSI 乱码
- **事故**：旧版 Windows PowerShell 5.1 的 `Set-Content` 曾把 `README.md` 重写为系统 ANSI 代码页，导致全篇中文变乱码/出现 `U+FFFD`。
- **规则**：终端脚本优先使用 **PowerShell 7 (`pwsh`)**；任何文本文件必须保存为 **UTF-8 无 BOM**（`test/docs.test.mjs` 会扫描全库拦截 `U+FFFD` 与 UTF-8 BOM）。

### 坑 5：`cordis.patch.yml` 严禁写入 `config:` 块
- **原理**：DSH 的 Cordis patch 会整块替换而非深合并 `config`；若在 `cordis.patch.yml` 复制默认值，用户修改单一字段时其余字段会被静默丢弃。
- **规则**：配置默认值只存两处——`lib/index.js` Schema 与 `lib/config.js` `DEFAULTS`，由 `test/config.test.mjs` 强制对齐。

### 坑 6：旧版宿主 peer 树缺失 `Schema.prototype.volatile`
- **原理**：若用户环境存在旧全局安装的 `@deepseek-ai/schemastery`（如 3.18.2），不兜底会导致插件面板整页只读或加载失败。
- **规则**：不要绕过 `lib/index.js` 的 `selectSchema()` 与 `lib/config.js` 的 `liveConfig()`；读取配置必须走 `liveConfig()` 实时解包 volatile 引用。

### 坑 7：npm 发布白名单与 `verify:package` 门禁
- **规则**：`package.json` 的 `files` 白名单决定了 `npm pack` 打进 tarball 的内容。`docs/`、`agent_kb/`、`workbench/`、`bridge/`、`.github/`、`ARCHITECTURE.md`、`ROADMAP.md`、`CONTRIBUTING.md` **默认不放进插件 npm 发包白名单**，从而保持 `dsh-latex-studio` 核心插件包体积精简且 100% 通过 `npm run verify:package`。

### 坑 8：测试运行方式与本地代理
- **测试命令**：在 Windows + Node 24 下请运行 `npm test`（即 `node test/run-all.mjs`），不要直接运行 `node --test test/`（目录通配在 Windows Node 24 下易报 `ERR_MODULE_NOT_FOUND`）。
- **网络代理**：若本机配置了局部代理导致 `npm` / `pip` / GitHub HTTPS 超时或 500，切换 SSH remote 或显式临时清除代理环境变量即可。

---

## 3. 常用验证命令速查

```powershell
# 1. 运行全量插件单测（期望 0 failed, 0 skipped）
npm test

# 2. 按模块运行子集测试（例如只测 docs 或 vto）
node test/run-all.mjs docs
node test/run-all.mjs vto

# 3. 环境与安装一致性自检（期望 verdict: HEALTHY）
node tools/doctor.mjs

# 4. 打包与解包加载门禁自证（期望 PACKAGE OK）
npm run verify:package

# 5. 生成 DSH 配置页静态预览
npm run preview
```
