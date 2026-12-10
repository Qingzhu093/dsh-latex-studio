# 01 — PaperFit 方法学与学界/开源生态参考

> **一手来源**：Bihui Yu et al., *PaperFit: Vision-in-the-Loop Typesetting Optimization for Scientific Documents*, `arXiv:2605.10341`（2026-05，47 页，UCAS / Shanghai AI Lab / SJTU，MIT 仓库 `OpenRaiser/PaperFit`）。  
> **用途**：为 `dsh-latex-studio` 的算法设计、门禁规则、确定性评分与前端交互提供严格可核对的理论依据。

---

## 1. 核心命题：为什么必须是多轮视觉闭环？

传统文档自动化工具停留在 **Structural Formatting（结构化排版，目标是产出可编译 `.tex`）**，漏掉了结构化排版之后、出版交付之前的 **VTO（Visual Typesetting Optimization，视觉排版优化）** 环节。

已有方案在 VTO 上失败源于三大根本限制：
1. **观测不完整（Incomplete Observability）**：规则工具与 `.log` 只能提供一维代码级信号，无法感知留白分布、双栏空洞、浮动体视觉拥挤、图表比例失衡等二维空间缺陷。
2. **修复动作空间无约束（Unconstrained Repair Space）**：模型面临庞大的 LaTeX 语法空间，其中大多数快捷手段属于**伪修复（Pseudo-fixes）**（如 `\resizebox` 硬压表格、`\vspace` 硬凑间距、`\newpage` 强控页数），能编过但严重破坏排版规范。
3. **非局部级联效应未验证（Unverified Cascading Effects）**：LaTeX 排版高度非局部，微调一个浮动体宽度可能引发后续多页分页重排。开环文本编辑或单轮看图修改都无法验证改动的全局后果。

---

## 2. VTO 形式化定义与硬约束优先序（论文 §4.1）

设 $x$ 为可编译 LaTeX 工程，$\tau$ 为目标模板，$b$ 为可选页数预算。经编译与渲染得到日志 $\ell$、PDF $P$、页图集合 $I$ 与总页数 $p$。VTO 求解修正源码 $x^*$：

$$x^* = \arg\min_{x'} \sum_{d \in D(x')} w_{c(d)} \cdot s(d) + \lambda_e \cdot \Delta(x, x')$$

受限于四条硬约束：
1. $\text{COMPILE}(x', \tau) = \text{success}$
2. $\text{RENDER}(x', \tau) = \text{success}$
3. $\text{CONTENT}(x') \supseteq \text{CONTENT}(x)$（所有图表、标题、标签、引用与文献条目完整保留）
4. $|\text{PAGES}(x', \tau)| = b$（若指定页数预算 $b$）

其中 $D(x')$ 为渲染页上的缺陷集合，$w_{c(d)}$ 为类别权重，$s(d)$ 为严重度，$\Delta(x, x')$ 为源码编辑距离。

**严格约束优先序（不可颠倒）**：
```text
content preservation > compilation/rendering > page budget > visual quality > edit minimality
（内容保全）          > （编译/渲染）          > （页数预算）  > （视觉质量）    > （最小改动）
```

---

## 3. 五类 18 个缺陷分类体系（VTO Taxonomy）

本仓库已将 PaperFit 上游分类法转化为 `lib/data/vto_taxonomy.json`（与 `layout_rules.json` 对齐）。严重度中 `critical` 与 `major` 为门禁阻断级（`gate_blocking: true`），`minor` 为提示级。

| ID | 类别 | 中文名 | 默认严重度 | 需看页图 | 核心量化指标 / 阈值 | 允许的首选修复方向（Layout-native） |
| :--- | :---: | :--- | :---: | :---: | :--- | :--- |
| **A1** | A 空间 | 孤行 / 寡行 | major | 是 | 末行宽比 `< 0.25`；目标 `0` 处 | `\looseness` 微调、浮动体位置重排、万不得已时受控语义精简 |
| **A2** | A 空间 | 末页大面积留白 | major | 是 | 末页尾部留白 `> 0.20` | 优化浮动体分布、合理排布图表宽度、调整图表跨栏策略 |
| **A3** | A 空间 | 页数预算违反 | critical | 否 | 实际页数 `!= pageBudget` | 消除空白浪费、优化浮动体与表格紧凑度、末位受控语义润色 |
| **A4** | A 空间 | 双栏末页高度不齐 | minor | 是 | 左右栏底高度差 `> 2` 行 | `flushend` / `balance` 宏包或合理调整末页浮动体 |
| **A5** | A 空间 | 双栏页内列竖向空洞 | major | 是 | 单列连续竖向空白占栏高 `> 0.30` | 移除滥用的 `[H]`/`\FloatBarrier`/`\newpage`，改为 `[htbp]` |
| **B1** | B 浮动体 | 浮动体远离首次引用 | major | 是 | 图/表与首次 `\ref` 相距 `> 1` 页 | 调整源码中浮动体锚点与 `[htbp]` 位置参数 |
| **B2** | B 浮动体 | 浮动体宽度不适配栏宽 | major | 是 | 宽利用率超出 `(0.95, 1.0]` 或过小 | 归一化 `\linewidth` / `\textwidth` 或切换 `figure*`/`table*` |
| **B3** | B 浮动体 | 浮动体连续堆叠 | minor | 是 | 连续无正文穿插浮动体 `> 2` 个 | 分散浮动体声明位置，引入合理正文穿插 |
| **B4** | B 浮动体 | 浮动体跨页孤立分裂 | minor | 是 | 不当浮动页孤立数 `> 0` | 调整浮动体尺寸比例与页顶/页底参数 |
| **C1** | C 一致性 | 表格字号不统一 / 暴力缩放 | minor | 是 | 表格存在 `\resizebox` 或字号漂移 | 移除 `\resizebox`，改用 `tabularx` / `booktabs` / 统一 `\small` |
| **C2** | C 一致性 | 图片分辨率 / 风格不一致 | minor | 是 | 视觉分辨率或配色风格割裂 | **仅支持诊断提示**，不自动重绘原始实验图片 |
| **C3** | C 一致性 | Caption 格式不统一 | minor | 是 | 标点、位置（表上/图下）或前缀不一致 | 统一 caption 风格与模板约定（不得改写核心语义） |
| **D1** | D 溢出 | Overfull hbox 文本溢出 | major | 是 | 日志与页图 `overfull_hbox_count > 0` | 调整换行、断词、表格列格式或宽表改 `table*` |
| **D2** | D 溢出 | 长公式未合理断行 | major | 是 | 单行公式冲出栏宽 | 拆分为 `amsmath` 的 `align` / `multline` / `split` 多行环境 |
| **D3** | D 溢出 | URL / 长标识符溢出 | minor | 是 | URL/代码标识符冲出边界 | 启用 `xurl` / `\url{}` / `\seqsplit` 允许自然折行 |
| **E1** | E 跨模板 | 单双栏图表尺寸失配 | critical | 是 | 跨模板迁移后图宽越界或过窄 | 按新模板 `columnType` 重新映射单栏/通栏宽度 |
| **E2** | E 跨模板 | 模板迁移后页数失配 | critical | 否 | 迁移后页数偏离目标会场限制 | 结合模板紧凑参数与空间利用修复对齐新预算 |
| **E3** | E 跨模板 | 模板宏包兼容性错误 | critical | 否 | 迁移后编译失败或宏冲突 | 清理禁用的冲突宏包，替换为目标模板兼容宏 |

---

## 4. Sense → Act → Verify 闭环机制（论文 §4.2–§4.4）

### 4.1 Sense：四层证据融合
任何单一证据源都存在盲区，必须同时融合：
1. **源码层（`.tex`）**：模板配置、宏包、浮动体与表格结构、受保护对象计数。
2. **日志层（`.log`）**：编译错误、未定义控制序列、缺引用、`Overfull/Underfull`。
3. **PDF 层（`.pdf`）**：精确页数、页序、浮动体落点与跨页引用距离。
4. **页图层（Rendered PNG）**：二维空间分布、空洞、溢出与美学一致性。

每条结构化缺陷抽象为四元组：$d = (c, o, r, e)$，即 **类别 $c \in \{A..E\}$、位置 $o$（页码/区域）、严重度 $r \in \{\text{blocking}, \text{degrading}, \text{cosmetic}\}$、多源支撑证据 $e$**。

### 4.2 Act：修复优先序与三层动作策略 $\pi$
- **选择次序**：`编译错误 > Overflow(D) > Float placement(B) > Table consistency(C) > Space utilization(A) > Cross-template(E)`。每轮聚焦最高优先级未解缺陷。
- **三层动作边界**：
  1. **Layout-native（首选）**：`[htbp]` 重锚定、`align`/`multline` 公式断行、`tabularx`/`table*` 表格重构、`\linewidth` 宽度归一化。
  2. **Spacing-manipulative（受限）**：带显式局部理由的微调，必须重验。
  3. **Pseudo-fix（禁止作为主修复）**：表格 `\resizebox`、`\newpage`/`\pagebreak` 强凑页数、`\scalebox` 硬缩、裸 `\vspace`、删除正文内容。
- **有界语义润色兜底（§4.3.3）**：仅在 Layout-native 手段耗尽且仅余轻微孤行/页数差时允许极小范围措辞收紧（不改变任何论断、数字与引用），并受内容保全快照守卫。

### 4.3 Verify：跨轮状态机与门禁裁决
每轮状态表示为 $S_t = (x_t, \ell_t, P_t, I_t, D_t, H_t, a_t)$。每次改动后**必须全量重编译与重渲染**，由质量门禁输出三态裁决：
- **`DONE`**：编译与渲染通过 + 逐页视觉核验 + 无阻断缺陷 + 内容保全 100% 通过 + 页数预算达标 + 零回归。
- **`CONTINUE`**：硬约束安全但仍有未消除缺陷，进入下一轮。
- **`BLOCKED`**：修改触发安全红线或不可收敛，应回滚并交由人工处理。

---

## 5. 关键实验证据与双轨评分体系（论文 §5）

### 5.1 六基线主结果（PaperFit-Bench：200 篇论文 × 10 顶会模板 × 13 扰动）

| Method | 反馈范式 | Compile ↑ | Render ↑ | VLM (0–5) ↑ | Win ↑ | Program (0–5) ↑ | Page hit ↑ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Perturbed` | 未修改扰动基准 | 0.5800 | 0.8200 | 1.8275 | 0.0000 | 3.6344 | 0.3750 |
| `RuleLog` | 纯规则+日志 | 0.5200 | 0.7600 | 2.1838 | 0.3800 | 3.3401 | 0.4444 |
| `TextST` | 单轮纯文本 | 0.5850 | 0.5850 | 1.8522 | 0.2800 | 2.5738 | 0.4530 |
| `TextMR` | 多轮文本+日志 | 0.6100 | 0.6100 | 2.1601 | 0.4250 | 2.7433 | 0.6230 |
| `VisualST` | 单轮视觉 | 0.6250 | 0.6250 | 1.8741 | 0.2950 | 2.7681 | 0.4560 |
| `VisualMR` | 朴素多轮视觉（无机制） | 0.9750 | 0.9750 | 2.8006 | 0.6500 | 4.5789 | 0.5487 |
| **`PaperFit`** | **结构化闭环+门禁** | **1.0000** | **1.0000** | **3.3907** | **0.8950** | **4.5790** | **0.8050** |

**对本项目的核心工程启示**：
1. 仅给模型看图做单轮修复（`VisualST`）效果极差（Win 29.5%）；
2. 即使多轮看图（`VisualMR`），缺少显式缺陷台账、受限修复策略与验收门禁，Page hit 也仅有 54.9%；
3. 在 4 个不同 LLM 后端上（Table 7），PaperFit 的 VLM 极差仅 **0.14**，远小于与 `VisualMR` 的 **0.59** 差距——**决定质量上限的是闭环机制而非模型本身**。

### 5.2 双轨量化评测体系（`v0.5` Python 引擎直接落地依据）

- **Program Score（0–5，确定性程序计算）**：5 个等权维度 $s_1 \dots s_5 \in [0, 1]$ 求均乘 5：
  1. `compile reliability`（编译与渲染可用性）
  2. `content integrity`（受保护对象保全率）
  3. `reference quality`（无未解析引用与严重日志错误）
  4. `page precision`（页数预算匹配度，并对过度重写施加编辑距离惩罚）
  5. `content embedding / text similarity`（相对原稿的内容语义保持度）
- **VLM Visual Score（0–5，门控视觉评分）**：
  $$\text{VLM}_{\text{raw}} = 0.35 S_{\text{abs}} + 0.40 S_{\text{repair}} + 0.25 S_{\text{final}}$$
  并受硬约束封顶（编译脏/不可渲染/页数违约/引入新严重缺陷时强制封顶）。与人类专家评分 Spearman 相关性达 **$r = 0.8571$**。

### 5.3 论文 §5.7 残余失败模式（Error Analysis）
论文诚实记录了四类残余失败：① 全局页数失控（局部修好但膨胀多出空白页）；② 单张大浮动体多挤出一页；③ 硬约束通过但裁切图未真修好；④ 编过且页数对但页面灰化异常。这进一步证明了**可视化人工复核工作台**的现实必要性。

---

## 6. 周边学界与开源生态借鉴清单（`v0.5` 融合来源）

| 项目 / 论文 | 来源 | 本项目借鉴的具体机制 |
| :--- | :--- | :--- |
| **DocReward** | Microsoft 等, `arXiv:2510.11391` | 将“视觉版面评判（Pairwise 对比）”与“源码修改”解耦为独立评估步骤，缓解同模型自吹自擂 |
| **LaTeX2Layout** | AAAI 2025/2026 | 不依赖重型图像识别去反推源码位置，直接借助 LaTeX 编译追踪（`-synctex=1` + `synctex.exe`）实现页面 ↔ 源码精确映射 |
| **PaperFit 官方脚本** | `OpenRaiser/PaperFit` (MIT) | 在 Python 伴生层接回官方 `detect_column_void.py`（行向墨迹投影 + OpenCV）补齐 A5 双栏空洞确定性机检 |
| **`papilotai/papilot`** | GitHub (MIT) | 借鉴「点击 PDF 预览定位上下文 → 审阅排版前后差异 → 显式 Accept/Reject」的现代学术工作台交互 |
| **`sadimanna/byotex-ai`** | GitHub (MIT) | 借鉴「本地回环零上传隐私优先 + BYOK + 逐块红绿 Diff 审阅」的轻量本地工作台架构 |
| **成熟前端开源轮子** | `sneas/img-comparison-slider`、`rtfpessoa/diff2html`、`CodeMirror`、`ftilmann/latexdiff` | 直接组合零构建 Web 组件实现页图卷帘对比、GitHub 级并排 Diff 与红删蓝增学术修订 PDF，极大降低维护成本 |
