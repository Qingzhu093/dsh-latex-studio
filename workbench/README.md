# dsh-latex-studio 视觉排版校样台（Workbench）

零构建前端 + FastAPI 薄桥接，直接复用本机 MiKTeX 与 `dsh-latex-studio` 插件内核（`lib/core/*`）。

## 快速启动

```powershell
# 启动服务（默认监听 http://127.0.0.1:8765）
python workbench/app.py
```

浏览器打开 `http://127.0.0.1:8765` 即可使用（附加 `?mock=1` 可脱离 MiKTeX 预览界面）。

## 核心功能

- **多场景内置演示闭环**：
  - `wide_table`：英文单栏宽表 + 长公式，`80 → 拦截 resizebox → 90 → 100`
  - `chinese_ctex`：中文 `ctexart`（自动 `XeLaTeX`），`80 → 拦截 \tiny → 90 → 100` + BibTeX 孤立文献审计
  - `ieee_twocol`：IEEE 双栏 `IEEEtran`，`90 → 拦截 resizebox → 跨双栏 table* 100`
- **导入模板与新建工程**：点击顶栏「+ 导入」支持上传任意本地 `.tex` 或完整 `.zip` 模板包（安全解压防 Zip-Slip、自动定位主入口与识别 14 套模板及禁用宏包冲突），或从中文 `ctexart` / IEEE 双栏 / 英文 `article` 脚手架一键新建编译。
- **源码在线编辑与硬门禁实测**：在「源码与编辑」切换至「编辑」，现场改稿并强制过 Guard（内容保全）与 Policy（反伪修复）校验后重编译；违规修改当场红牌拦截并记录 Diff。
- **真实导出与安全回滚**：支持前后卷帘对比、行级 Diff、任意轮次回滚，以及一键导出当前轮次的真 PDF 与 `.tex` 源码。
