# 演示脚本：表格太宽 + 公式太长

使用工作台的预设修复模式。样例位于 `demos/wide_table/`，编号为
`wide_table`。原稿和每个修复版本均使用同一个 `refs.bib`。

| 步骤 | 操作 | 预期画面 |
| --- | --- | --- |
| 1 | 打开工作台，选择「表格太宽 + 公式太长」。 | 工作区切换到该样例，显示入口文件 `main.tex`。 |
| 2 | 点「编译」，查看 R0 的第一页。 | 出现 PDF 页图，表格和公式都超出版心，警告区显示 2 条 Overfull，质量分为 80。 |
| 3 | 点一次「修一轮」。 | 第一个候选因新增 `resizebox` 被拦截，界面保留拦截提示。随后采用 `tabularx` 候选生成 R1。表格收进版心，公式仍溢出，余 1 条警告，质量分为 90。 |
| 4 | 再点一次「修一轮」。 | `multline` 将长公式拆成多行，生成 R2。Overfull 清零，质量分为 100。引用、交叉引用和表题仍在。 |
| 5 | 用滑块对比 R0 与 R2，再打开 Diff，最后点「回滚到 R0」。 | 页图和源码都能看到表格与公式的变化。回滚后，当前页图与原稿一致，重新编译会恢复两条警告。 |

## 单独核对样例

将某个版本复制到一个临时目录，统一命名为 `main.tex`，并把
`refs.bib` 放到同一目录。分别用原稿和三个候选重复操作，避免沿用上一版
的辅助文件。可以选一个包含中文和空格的父目录，例如
`D:\测试 目录\`，再在该目录的终端运行：

```powershell
pdflatex -halt-on-error -interaction=nonstopmode main.tex
bibtex main
pdflatex -halt-on-error -interaction=nonstopmode main.tex
pdflatex -halt-on-error -interaction=nonstopmode main.tex
Select-String -Path main.log -Pattern '^Overfull'
```

| 版本 | Overfull 条数 | 内容保全检查 | 修复规则检查 |
| --- | ---: | --- | --- |
| 原稿 R0 | 2 | 建立基准 | 建立基准 |
| 第一轮尝试 1（`resizebox`） | 1 | 通过 | 拦截 |
| 第一轮尝试 2（`tabularx`） | 1 | 通过 | 通过 |
| 第二轮尝试 1（`multline`） | 0 | 通过 | 通过 |

联调时，如某一步与预期不同，在对应任务的 Issue 中记下步骤、版本、
实际结果，以及截图或日志。

---

## 20 分钟答辩扩展演示剧本（多模板 + 导入 + 现场手改防质疑）

1. **中文原生 XeLaTeX 闭环（`chinese_ctex`）**：
   - 下拉切换到「中文论文 · XeLaTeX + 禁 tiny」，点击「编译原稿」→ 自动识别 `ctexart` 与 `XeLaTeX`，2 处 Overfull（80 分），且右侧 `TEMPLATE & AUDIT` 面板自动检出 `.bib` 中未引用的孤立文献 `legacy_audit_note`。
   - 点「修一轮」→ Policy 当场红牌拦停 `\tiny` (`tiny-font`) 并自动改用 `tabularx`（90 分）；再点「修一轮」→ `multline` 拆长公式收敛 100 分。
2. **IEEE 双栏跨栏修复（`ieee_twocol`）**：
   - 切换到「IEEE 双栏 · 跨栏 table* 修复」，编译后看到单栏宽表冲破双栏中缝（90 分，自动识别 `IEEE · 双栏`）。
   - 点「修一轮」→ Policy 红牌拦停 `\resizebox`，自动升级为规范的跨双栏 `table* + tabularx`（100 分）。
3. **模板新建与外部 `.zip` 导入**：
   - 点击顶栏「+ 导入」，可切换「从内置模板新建」（填入现场自定义标题与小组署名一键编译中文或 IEEE 论文）或「上传 `.tex` / `.zip` 模板」（上传任意学校/顶会压缩包自动剥壳、匹配模板规范与检测禁用宏包冲突）。
4. **评委互动：现场手改源码触碰门禁红线 + 导出真 PDF**：
   - 打开「源码与编辑 → 编辑」，故意删除一个 `\cite{...}` 或插入 `\tiny`，点击「校验并重编译」→ Guard/Policy 立即亮红牌拦截，拒绝写入磁盘并展示拦截 Diff。
   - 改为合规修订（如修改章节名），再次校验重编译通过，最后点击校样台底注栏「导出 PDF」下载真实编译产物。

