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
