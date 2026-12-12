# 05 — 任务卡（MVP 版，给没有任何上下文的队员）

> 这份文档只回答三件事：**我们要做出什么、我具体要写哪几个文件、怎么证明我做完了。**
> 读完它再读 [ARCHITECTURE.md](../ARCHITECTURE.md) 的第 1～3 节就够开工，不需要读论文，也不需要读插件源码。

---

## 0. 30 秒看懂我们在做什么

写论文用的 LaTeX 有个老毛病：**能编译出 PDF，不代表排版能交**。比如表格宽得伸出页边、公式冲出版心、引用丢了。

组长早期已经做了一个插件（`dsh-latex-studio`），它在后台能：编译论文、把 PDF 转成一页页图片、检查"有没有偷删引用"、检查"有没有用偷懒写法掩盖问题"。**但它全程在后台跑，没人看得见。**

我们这个小组要做的，就是给它配一个**网页界面**，让人能亲眼看到：

> 选一篇有毛病的论文 → 点"编译"，看到报错和页图 → 点"修一轮"，看到改了哪几行、安全检查是否通过 → 拖滑块对比修改前后 → 不满意就"回滚"。

**底层脏活（编译、转图片、安全检查）已经写好，我们不重写，只调用。**

## 1. 演示故事（所有人的共同目标）

我们只围绕一个故事做，其他一律不做：

1. 打开网页，下拉选择样例论文 `wide_table`（里面有一张太宽的表格、一个太长的公式）。
2. 点 **「编译」** → 看到原稿 R0：页图里表格伸出右边，左栏列出 2 条 Overfull 警告，质量分 **80**。
3. 点 **「修一轮」** → 第一次尝试用了 `\resizebox` 硬压表格 → **被安全检查当场拦截**（右栏出现红色提示"尝试 1 被拦截：禁止 resizebox"）→ 自动换第二种改法（`tabularx`）→ 通过，生成 R1，质量分 **90**。
4. 再点一次 **「修一轮」** → 拆分长公式 → R2，质量分 **100**。
5. 拖动 **对比滑块** 看 R0 和 R2 的页图；点 **Diff** 看改了哪些行；点 **回滚到 R0** 一键还原。

> 上面的分数是我们约定好的"标准答案"，用来验收（见 WS-2、WS-6）。

## 2. 名词小词典

| 词 | 人话解释 |
| :--- | :--- |
| **tex 源码** | 论文的文本文件 `main.tex`，我们要改的对象 |
| **编译** | 把 `.tex` 变成 `.pdf`，插件已经会做 |
| **页图** | 把 PDF 每一页转成一张 PNG 图片，让网页能显示 |
| **Overfull** | 编译警告：某一行/某张表比版心还宽，伸出去了 |
| **一轮（Round）** | "改一次 → 重新编译 → 重新打分"算一轮。R0 是原稿，R1 是第一次修后，以此类推 |
| **Guard（内容保全）** | 检查修改后有没有把 `\cite`（引用）、`\label`/`\ref`（交叉引用）、`\caption`（标题）弄丢 |
| **Policy（偷懒拦截）** | 检查修改里有没有新增 `\resizebox`、`\tiny` 之类"表面好看实则掩盖问题"的写法 |
| **回滚** | 把论文恢复成之前某一轮的样子 |
| **预设补丁（preset）** | 事先写好的"修改后全文"，演示时直接回放，不依赖联网，保证现场不翻车 |
| **桥接（bridge）** | 一个很小的 Node 脚本，让 Python 能调用组长写好的插件核心 |

## 3. 整体怎么连起来

```mermaid
flowchart LR
    Web["浏览器网页<br/>(WS-4 / WS-5)"] -- "JSON 请求" --> API["app.py (FastAPI)<br/>(WS-1)"]
    API --> Fixer["fixer.py 提出修改<br/>(WS-3)"]
    API --> Score["scoring.py 打分/做 diff<br/>(WS-2)"]
    API -- "subprocess" --> Bridge["bridge.mjs<br/>(WS-1)"]
    Bridge --> Core["插件核心 lib/core/*<br/>已有，不改"]
    Fixer -. "读取" .-> Demos["demos/ 样例+预设补丁<br/>(WS-6)"]
```

## 4. 通用规则（很短）

1. **只改你卡片里列出的文件。** 别人的文件有问题，开 Issue 告诉他，不要自己改——这样我们几乎不会产生 Git 冲突。
2. **分支名** 用卡片里写的；做完发 Pull Request，组长看过再合并。
3. **三条红线**：不要往 `lib/` 里加依赖；不要建名叫 `aux` 的文件夹；路径里可能有空格和中文，Python 调命令一律用列表传参，不要拼字符串（`subprocess.run([...])`，不要 `shell=True`）。
4. **用 AI 写代码时**：把本文件第 0～3 节 + 你自己的那张卡 + [04_workbench_contracts.md](./04_workbench_contracts.md) 一起贴给它。每张卡末尾有现成的提示词。
5. **做完的标准是"验收步骤能跑通"**，不是"代码写完了"。

---

## 5. 六张任务卡

### WS-1 后端骨架：桥接脚本 + FastAPI 五个接口

- **负责人**：组长　**难度**：★★☆　**AI 辅助下预计**：2～3 天
- **分支**：`feat/ws1-backend`
- **一句话**：让"网页点按钮 → Python → 插件核心"这条路通，并且**第一天就给前端一份假数据**。

**你新建的文件**

- `bridge/bridge.mjs`
- `workbench/app.py`
- `workbench/bridge_client.py`
- `workbench/requirements.txt`（`fastapi`、`uvicorn`、`pytest`；联网修复再加 `httpx`）
- `workbench/fixtures/mock_state.json`（假数据，**第 1 天必须合并**）
- `workbench/README.md`（怎么启动，5 行以内）

**具体要做**

1. **第 1 天**：写 `mock_state.json`（格式见 [04](./04_workbench_contracts.md) §2，放 3 轮 R0/R1/R2，含一条被拦截事件），写 `app.py`：`GET /api/state` 直接返回它，并把 `workbench/web/` 当静态页面托管。这样 WS-4/WS-5 当天就能开工。
2. **`bridge.mjs` 只做两个命令**（别多做）：
   - `node bridge/bridge.mjs compile --dir <绝对路径> --entry main.tex`
     调用 `lib/core/compile.js` 的 `build()` 和 `lib/core/render.js` 的 `renderPages()`，向 stdout 打印**一行 JSON**：`{ok, pageCount, pages:[绝对路径...], errors:[{line,message}], overfull:[{line,amountPt}], missingCitations:[...]}`。
   - `node bridge/bridge.mjs check --base <R0.tex> --before <上一轮.tex> --after <候选.tex>`
     用 `guard.js` 的 `snapshot(base)` + `verifySnapshot(...)` 与 `policy.js` 的 `checkPolicy(before, after)`，打印：`{guard:{ok, lost:[...]}, policy:{ok, violations:[{id,line,message,hint}]}}`。
   - 调试信息只能写 stderr，**stdout 必须只有一行 JSON**。
3. **`bridge_client.py`**：两个函数 `compile(dir)`、`check(base, before, after)`，内部 `subprocess.run([...], capture_output=True, encoding="utf-8", errors="replace")` 并解析那行 JSON。
4. **`app.py` 五个接口**（详细字段见 04）：`GET /api/samples`、`GET /api/state`、`POST /api/compile`、`POST /api/fix`、`POST /api/rollback`。
   - 开始时把 `demos/<sample>/` **复制**到 `workbench/runs/<sample>/` 再操作（别弄脏样例；`runs/` 要加进 `.gitignore`）。
   - 每一轮编译后，把页图复制到 `runs/<sample>/rounds/r<N>/page-001.png`，并通过 `/files/...` 提供给网页。
   - `/api/fix` 的流程（核心，照抄）：
     ```
     上一轮 = 最后一轮
     for attempt in 1..3:
         候选 = fixer.propose_fix(...)            # WS-3
         if 候选 is None: break
         检查 = bridge.check(base=R0, before=上一轮.tex, after=候选.tex)
         if 检查.guard.ok and 检查.policy.ok:
             编译候选 → 打分(scoring.compute_score) → 生成 diff → 追加一轮 → 记一条 accepted 事件 → 结束
         else:
             记一条 blocked 事件（带上违规规则 id、行号），继续下一次尝试
     全部失败：不新增轮次，返回一条 no_candidate 事件
     ```
   - 回滚：把 `tex` 恢复为目标轮次的内容，丢弃它之后的轮次。**不需要任何备份目录**，每一轮的完整 `tex` 就存在轮次记录里。

**你不需要懂**：LaTeX 排版原理、论文里的 18 类缺陷、前端。

**验收**

- [ ] `python workbench/app.py` 启动，浏览器打开 `http://127.0.0.1:8765/api/state` 看到假数据。
- [ ] `node bridge/bridge.mjs compile --dir "<含空格和中文的路径>/demos/wide_table" --entry main.tex` 输出合法 JSON，`overfull` 非空。
- [ ] `/api/fix` 连点两次：先出现一条 blocked（resizebox），再成功生成 R1；再点生成 R2；`/api/rollback` 回 R0 成功。
- [ ] 仓库根目录运行 `npm test` 仍是 149 项全绿。

**依赖**：WS-6 的样例论文（第 2 天前给你）、WS-2 的 `compute_score`、WS-3 的 `propose_fix`（用桩函数先顶着）。

**给 AI 的提示词**：
> 我是项目的后端负责人。请严格按附上的"05_task_cards.md 的 WS-1"和"04_workbench_contracts.md"实现。先只做 `mock_state.json` 和返回它的 FastAPI；然后再做 `bridge/bridge.mjs`（只有 compile 与 check 两个命令，stdout 只输出一行 JSON）。注意：路径可能含空格和中文，subprocess 用列表传参，不要 shell=True。

---

### WS-2 打分与差异：三个纯 Python 函数

- **负责人**：Python 基础最弱的同学也能完成　**难度**：★☆☆　**AI 辅助下预计**：1～2 天
- **分支**：`feat/ws2-scoring`
- **一句话**：写三个**不依赖任何外部工具**的函数，输入一个字典，输出一个字典，配好单元测试。

**你新建的文件**

- `workbench/scoring.py`
- `workbench/tests/test_scoring.py`

**要实现的三个函数**

```python
def compute_score(compile_result: dict, guard: dict, policy: dict, page_budget: int | None) -> dict: ...
def extract_defects(compile_result: dict) -> list[dict]: ...
def make_unified_diff(old: str, new: str, fromfile: str = "before", tofile: str = "after") -> str: ...
```

**打分规则（定死，别自己发挥）**：满分 100，按下表扣分，最低 0。

| 情况 | 扣分 |
| :--- | :--- |
| 编译失败（`ok` 为 False 或 `errors` 非空） | 直接 0 分，`items` 里写一条"编译失败 -100" |
| 每个 Overfull | −10，最多扣 40 |
| 每个未解析引用（`missingCitations`） | −10，最多扣 30 |
| Guard 每丢失一个键（`guard.lost`） | −25 |
| Policy 每条违规（`policy.violations`） | −15 |
| 页数超出预算（`page_budget` 不为 None 时，每多一页） | −10 |

返回：`{"total": 80, "items": [{"name": "Overfull 溢出", "delta": -10, "detail": "第31行 42.1pt"}, ...]}`；每个扣分项一条，`detail` 写成人话。

`extract_defects` 把编译结果转成列表：`[{"kind": "overfull", "line": 31, "message": "第31行超出 42.1pt"}]`，`kind` 只有 `error` / `overfull` / `missing-citation` 三种。

`make_unified_diff` 直接包一层 `difflib.unified_diff`，返回完整字符串（没有差异时返回空字符串）。

**输入输出样例（直接拿去写测试）**

```python
compile_result = {"ok": True, "pageCount": 2, "errors": [],
                  "overfull": [{"line": 31, "amountPt": 42.1}, {"line": 48, "amountPt": 18.4}],
                  "missingCitations": []}
guard = {"ok": True, "lost": []}
policy = {"ok": True, "violations": []}
compute_score(compile_result, guard, policy, 2)["total"]   # → 80
```
再写至少 5 个测试：无问题=100；编译失败=0；Overfull 超过 4 个仍只扣 40；丢 1 个引用=75；超 1 页预算=90。

**你不需要懂**：LaTeX、网页、插件。

**验收**

- [ ] `pytest workbench/tests/test_scoring.py` 全绿（≥ 6 个用例）。
- [ ] 三个函数都有中文 docstring，没有 `import` 任何第三方库。

**依赖**：无。WS-1 会调用你的函数，所以请**第 2 天内合并**。

**给 AI 的提示词**：
> 请用 Python 3.11 实现 `workbench/scoring.py` 的三个纯函数，扣分规则见下表（贴表）。不要引入第三方库。并为它写 pytest 单元测试，覆盖：满分、编译失败、Overfull 封顶 40、丢失 1 个引用、超页数预算。

---

### WS-3 修复引擎：预设补丁回放（必做）+ 接大模型（选做）

- **负责人**：有一点 Python 基础的同学　**难度**：★★☆　**AI 辅助下预计**：2～3 天
- **分支**：`feat/ws3-fixer`
- **一句话**：写一个函数，回答"**这一轮，修改后的论文全文长什么样？**"

**你新建的文件**

- `workbench/fixer.py`
- `workbench/tests/test_fixer.py`

**要实现的函数**

```python
def propose_fix(sample_dir: Path, round_no: int, attempt: int, tex: str,
                defects: list[dict], mode: str = "preset") -> dict | None:
    """返回 {"tex": 候选全文, "name": "尝试1：用 resizebox 压缩表格", "source": "preset"|"llm"}；没有更多候选时返回 None"""
```

**必做：`mode="preset"`**

- 读取 `sample_dir/presets/presets.json`，格式：
  ```json
  {"rounds": {"1": [{"name": "尝试1：用 resizebox 压缩表格", "file": "r1_attempt1_resizebox.tex"},
                    {"name": "尝试2：改用 tabularx", "file": "r1_attempt2_tabularx.tex"}],
              "2": [{"name": "尝试1：用 multline 拆分长公式", "file": "r2_attempt1_multline.tex"}]}}
  ```
- `propose_fix(..., round_no=1, attempt=1)` 返回第 1 个候选，`attempt=2` 返回第 2 个，超出则返回 `None`。
- 这些预设文件由 **WS-6** 提供；你开发时可以先自己造 2 个假文件测试。
- 文件找不到时抛出 `FixerError("找不到预设补丁：...")`（自己定义这个异常类，信息用中文）。

**选做（P1）：`mode="llm"`**

- 读环境变量 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`（OpenAI 兼容接口，用 `httpx` 发 POST）。没配置就抛 `FixerError("未配置 LLM_API_KEY")`。
- 提示词要点（写进代码常量里）：给它当前 `tex` 和 `defects`；要求"只输出修改后的完整 tex，不要解释；**禁止使用 \resizebox、\tiny、\scriptsize、裸 \vspace、\newpage；禁止删除任何 \cite、\label、\ref、\caption**"；表格太宽应改用 `tabularx`，长公式应改用 `multline` 或 `align`。
- 即使模型犯规也没关系，**WS-1 的安全检查会拦下来**，这正是我们要演示的东西。

**你不需要懂**：怎么编译、怎么渲染、前端。

**验收**

- [ ] `pytest workbench/tests/test_fixer.py` 全绿：覆盖"第 1/2 个候选、超出返回 None、文件缺失报 FixerError"。
- [ ] （选做）配好 Key 后，对 `demos/wide_table/main.tex` 调用 `mode="llm"` 能拿到一份不同于原稿的 tex。
- [ ] 没配 Key 时，`mode="preset"` 完全不受影响。

**依赖**：WS-6 的预设文件；WS-1 会调用你的函数。

**给 AI 的提示词**：
> 请实现 `workbench/fixer.py` 的 `propose_fix`，先只做 preset 模式：从 `presets/presets.json` 按轮次和尝试序号返回候选全文，超出范围返回 None，文件缺失抛自定义 FixerError（中文信息）。再写 pytest。llm 模式留作第二步：OpenAI 兼容接口，用 httpx，环境变量读 Key，提示词里明确禁止 resizebox/tiny/scriptsize/裸 vspace/newpage 以及删除 cite/label/ref/caption。

---

### WS-4 前端 A：页面骨架 + 左栏（源码 / 报错 / Diff）

- **负责人**：前端同学 A　**难度**：★★☆　**AI 辅助下预计**：2～3 天
- **分支**：`feat/ws4-web-left`
- **一句话**：搭好整个页面的架子，并做好**左边那一栏**。

**你新建的文件**（都在 `workbench/web/` 下）

- `index.html`、`css/studio.css`
- `js/main.js`（全局状态和渲染调度）
- `js/api.js`（四个请求函数）
- `js/editor.js`（左栏）

**技术约束**：**不用任何构建工具**（没有 npm、没有 Vite、没有 TypeScript）。样式用 Tailwind 的 CDN，普通 `<script type="module">`。`diff2html` 从 jsdelivr 引入（包名 `diff2html`，具体地址看它的 README）。

**具体要做**

1. **第 1 天内合并骨架**（让 WS-5 能接上）：`index.html` 里三个容器 `#left`、`#center`、`#right`，顶栏里有：样例下拉框、按钮【编译】【修一轮】【回滚到所选轮次】、一排轮次按钮【R0】【R1】【R2】（根据 `state.rounds` 动态生成，点击切换"当前查看的轮次"）。
2. **约定的渲染接口**（WS-4 和 WS-5 都遵守）：每个面板文件导出一个函数 `export function render(container, state, roundIndex)`。`main.js` 在"数据更新"或"切换轮次"时依次调用 `editor.render($("#left"), ...)`、`viewer.render($("#center"), ...)`、`panel.render($("#right"), ...)`。WS-5 的文件没到之前，你放两个空壳。
3. **`api.js`**：`getState(sample)`、`compile(sample)`、`fix(sample, mode)`、`rollback(sample, round)`，加一个开关：URL 带 `?mock=1` 时，`getState` 直接读 `/fixtures/mock_state.json`，其余按钮提示"演示数据模式"。
4. **左栏 `editor.js`**：上下两块——
   - 上：当前轮次的 `tex` 全文，带行号（`<pre>` 加行号即可，**不需要 CodeMirror**）；有报错/Overfull 的行**标黄**，行内悬停显示原因。
   - 下：标签页【报错列表】【Diff】。报错列表来自 `round.compile.errors` 和 `round.compile.overfull`；Diff 标签用 `diff2html` 渲染 `round.diff`（R0 没有 diff，显示"原稿"）。
5. 点击报错列表中的某一条 → 源码区滚动到那一行并闪一下。

**你不需要懂**：Python、LaTeX 原理。

**验收**

- [ ] 浏览器打开 `http://127.0.0.1:8765/?mock=1`，能看到三栏；点轮次按钮，左栏源码和 Diff 跟着变。
- [ ] 点报错项，源码滚动到对应行。
- [ ] 浏览器控制台没有红色报错；在 1440×900 的屏幕上不错位。
- [ ] PR 里附一张截图。

**给 AI 的提示词**：
> 请写一个不依赖任何构建工具的网页：index.html + 原生 ES module，Tailwind 用 CDN。三栏布局，顶栏有样例下拉框、编译/修一轮/回滚按钮和一排轮次按钮。每个面板模块导出 `render(container, state, roundIndex)`。左栏显示带行号的源码（有问题的行标黄）、报错列表，以及用 diff2html 渲染的 Diff。数据格式见附上的 mock_state.json。

---

### WS-5 前端 B：中栏页图对比 + 右栏分数与门禁

- **负责人**：前端同学 B　**难度**：★★☆　**AI 辅助下预计**：2～3 天
- **分支**：`feat/ws5-web-right`
- **一句话**：把演示里**最好看的部分**做出来——前后对比滑块、分数、安全检查结果。

**你新建的文件**（都在 `workbench/web/js/` 下）

- `viewer.js`（中栏）
- `panel.js`（右栏）

**具体要做**

1. **中栏 `viewer.js`**：
   - 默认显示当前轮次的页图（`round.pages`，是图片 URL 列表），下方页码缩略图可切换。
   - 一个开关【单图】/【对比】：对比模式用 `img-comparison-slider`（npm 包名同名，jsdelivr 引入，用法看它的 README）把"R0 的同一页"和"当前轮次的同一页"放在滑块两侧；左边标"R0 原稿"，右边标"R2"之类。
2. **右栏 `panel.js`**，从上到下四块：
   - **质量分卡片**：大号数字 `round.score.total`，下面列出 `round.score.items`（每项一行，扣分用红色 `-10`）；和上一轮比较，显示 `↑10` 之类的变化。
   - **Guard 徽章**：`round.guard.ok` 为真显示绿色"内容保全 ✓ 引用/标签/标题零丢失"，否则红色并列出 `lost`。
   - **Policy 徽章**：同理，`round.policy.ok`。
   - **事件时间线**：`round.events`，`blocked` 用红色卡片显示"尝试 N 被拦截：规则 id，第几行，原因"，`accepted` 用绿色显示"尝试 N 通过"。**这块是演示的高潮，请认真做。**
3. 没数据（只有 R0）时各块显示友好的占位文字，不要报错。

**你不需要懂**：Python、后端、LaTeX。

**验收**

- [ ] `?mock=1` 下：拖动滑块能前后对比；切换轮次，分数/徽章/事件时间线跟着变。
- [ ] mock 数据里的 blocked 事件在右栏显示成醒目的红色。
- [ ] 控制台零报错；PR 附截图。

**依赖**：WS-4 的骨架（第 1 天）、WS-1 的 `mock_state.json`。在它们到位之前，你可以先自己写一个小 HTML 试用 `img-comparison-slider`。

**给 AI 的提示词**：
> 请写 `viewer.js` 和 `panel.js`，各导出 `render(container, state, roundIndex)`，原生 ES module，不用构建工具。viewer：展示页图，并用 img-comparison-slider 对比 R0 与当前轮次同一页。panel：质量分卡片（含扣分项与较上一轮的变化）、Guard/Policy 绿红徽章、事件时间线（blocked 红色醒目，accepted 绿色）。数据格式见附上的 mock_state.json。

---

### WS-6 样例论文、预设补丁与联调验收

- **负责人**：细心、愿意动手测试的同学　**难度**：★☆☆（但很关键）　**AI 辅助下预计**：2～3 天
- **分支**：`feat/ws6-demos`
- **一句话**：做出**一篇"故意有毛病"的论文**，并写好"怎么修"的几个标准答案——整套演示的剧本是你写的。

**你新建的文件**

```text
demos/wide_table/
  main.tex            # 原稿（有毛病）
  refs.bib
  meta.json           # {"id":"wide_table","name":"表格太宽 + 公式太长","entry":"main.tex","pageBudget":2,"description":"..."}
  presets/
    presets.json      # 格式见 WS-3 卡片
    r1_attempt1_resizebox.tex
    r1_attempt2_tabularx.tex
    r2_attempt1_multline.tex
workbench/web/DEMO_SCRIPT.md   # 演示步骤与每一步预期看到的画面
```

**样例论文要求**

- 英文即可，`article` 类，1～2 页。里面要有：**至少 2 处 `\cite`、1 个 `\label`+`\ref`、1 个带 `\caption` 的表格、1 个公式**。
- 故意制造两个毛病：**一张列很多的表格**（编译后 Overfull）、**一个写成单行的超长公式**（编译后 Overfull）。
- 可参考仓库同级目录的 `latex-demo/main.tex`（能编译的最小例子）。

**三个预设补丁（每个都是"修改后的完整 main.tex"）**

1. `r1_attempt1_resizebox`：把表格包进 `\resizebox{\linewidth}{!}{...}` —— **要被 Policy 拦下**。
2. `r1_attempt2_tabularx`：改用 `tabularx` 让表格不再溢出 —— 要通过。
3. `r2_attempt1_multline`：把长公式改成 `multline` 折行 —— 要通过。

**标准答案（用来验收 WS-1/WS-2）**：R0 质量分 80（2 个 Overfull）；R1 质量分 90；R2 质量分 100；三轮 Guard 均通过。

**你不需要懂**：Python、前端。**需要会**：本机能编译 LaTeX（先运行仓库里 `node tools/doctor.mjs` 看是否 HEALTHY）。

**验收**

- [ ] 在本机分别编译 R0、两个候选、R2 的 tex，确认：R0 有 2 个 Overfull；attempt2 之后表格不溢出；R2 无 Overfull。
- [ ] 路径含空格/中文时也能编译（把仓库放到 `D:\测试 目录\` 下试一次）。
- [ ] `DEMO_SCRIPT.md` 写清 5 个步骤和每步预期画面。
- [ ] 后期负责**端到端联调验收**：按 DEMO_SCRIPT 走一遍，把问题开成 Issue 指给对应负责人。

**依赖**：无，**第 2 天前请先合并**，WS-1 和 WS-3 都在等你。

**给 AI 的提示词**：
> 请写一篇英文 LaTeX 短论文（article 类，≤2 页），包含至少 2 个 \cite（配 refs.bib）、一个 \label/\ref、一个带 \caption 的表格、一个公式。故意让表格列很多导致 Overfull，让公式写成一行超长导致 Overfull。然后给出三个"修改后的完整文件"：①把表格包进 \resizebox；②改用 tabularx；③在②基础上把公式改成 multline。所有版本必须保留全部 \cite、\label、\ref、\caption。

---

## 6. 被砍掉的东西（以后有余力再说，现在谁都不要做）

点击页图跳回源码（SyncTeX）、修订 PDF（latexdiff）、双栏空洞检测（OpenCV）、论文里的 5 维评分与视觉打分、DSH 设置页里的入口卡片、自动监听 DSH 文件变化、上传自己的论文、暗色主题、CodeMirror 编辑器、中文样例、多篇样例切换。

> 这些在 [ARCHITECTURE.md](../ARCHITECTURE.md) §5 里作为长期方向保留，但**不属于 v0.5 的验收范围**。
