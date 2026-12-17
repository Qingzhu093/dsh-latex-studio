"""内置精选可编译 LaTeX 模板脚手架。

所有脚手架均严格使用本机 MiKTeX 零额外配置可直出的宏包，
方便用户一键新建中文课程论文、IEEE 双栏论文或标准英文学术报告。
"""

from __future__ import annotations

from typing import Any


def _escape_latex_text(text: str) -> str:
    """对用户输入的标题/作者做轻量 LaTeX 特殊字符转义，避免破坏编译。"""
    replacements = (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
    )
    out = str(text or "").strip()
    for src, dst in replacements:
        out = out.replace(src, dst)
    return out


STARTER_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "ctexart_cn",
        "kernelId": "ctexart",
        "name": "中文课程 / 数学建模论文（ctexart）",
        "shortName": "中文 ctexart",
        "engineHint": "XeLaTeX 自动切换",
        "columnType": "single",
        "pageBudget": 4,
        "defaultTitle": "基于多源数据的校园建筑能耗评估模型",
        "defaultAuthor": "课程研究小组",
        "summary": "含中文摘要、关键词、三线表、多行数学公式与参考文献，自动由 XeLaTeX 编译。",
        "tags": ["XeLaTeX", "单栏", "中文标准"],
    },
    {
        "id": "ieee_twocol",
        "kernelId": "IEEE",
        "name": "IEEE Transactions 双栏会议/期刊（IEEEtran）",
        "shortName": "IEEE 双栏",
        "engineHint": "pdfLaTeX · 双栏",
        "columnType": "double",
        "pageBudget": 4,
        "defaultTitle": "Controlled Visual Layout Repair for Academic Manuscripts",
        "defaultAuthor": "Research Group",
        "summary": "标准 IEEEtran 双栏结构，内置栏宽合规表、跨栏示范与 IEEE 引用规范检查。",
        "tags": ["IEEEtran", "双栏", "顶刊规范"],
    },
    {
        "id": "article_en",
        "kernelId": "article",
        "name": "标准英文学术报告（article）",
        "shortName": "英文 article",
        "engineHint": "pdfLaTeX · 单栏",
        "columnType": "single",
        "pageBudget": 3,
        "defaultTitle": "Empirical Evaluation of Automated LaTeX Typesetting",
        "defaultAuthor": "Research Group",
        "summary": "干净轻量的单栏学术报告模板，预置 booktabs 三线表、tabularx 与 BibTeX 文献对账。",
        "tags": ["article", "单栏", "通用轻量"],
    },
]


def list_starter_templates() -> list[dict[str, Any]]:
    """返回前端展示用的精选可编译模板元数据。"""
    return [dict(item) for item in STARTER_TEMPLATES]


def build_template_files(
    template_id: str,
    title: str | None = None,
    author: str | None = None,
) -> tuple[dict[str, Any], dict[str, str]]:
    """根据模板 ID 生成完整的项目文件映射（相对路径 -> UTF-8 内容）。"""
    spec = next((t for t in STARTER_TEMPLATES if t["id"] == template_id), None)
    if spec is None:
        raise ValueError(f"未知的内置脚手架模板：{template_id}")

    safe_title = _escape_latex_text(title or spec["defaultTitle"]) or spec["defaultTitle"]
    safe_author = _escape_latex_text(author or spec["defaultAuthor"]) or spec["defaultAuthor"]

    if template_id == "ctexart_cn":
        main_tex = (
            "\\documentclass[11pt,a4paper]{ctexart}\n"
            "\\usepackage[margin=2.4cm]{geometry}\n"
            "\\usepackage{amsmath,amssymb}\n"
            "\\usepackage{booktabs}\n"
            "\\usepackage{tabularx}\n"
            "\n"
            f"\\title{{{safe_title}}}\n"
            f"\\author{{{safe_author}}}\n"
            "\\date{\\today}\n"
            "\n"
            "\\begin{document}\n"
            "\\maketitle\n"
            "\n"
            "\\begin{abstract}\n"
            "本文以典型校园公共建筑为研究对象，构建了融合气象因子与运行时段的能耗基线评估模型。\n"
            "实验表明，在保持排版可读性与学术引用完整性的前提下，采用规范的弹性表宽与折行公式可以有效避免版心溢出，\n"
            "相关基线校准思路参考了能源管理与视觉闭环方法 \\cite{iso50001,paperfit2026}。\n"
            "\\end{abstract}\n"
            "\n"
            "\\noindent\\textbf{关键词：}建筑能耗；多元回归；LaTeX 视觉排版；质量门禁\n"
            "\n"
            "\\section{问题重述与数据说明}\n"
            "为定量评估不同功能建筑在典型运行季的电力与供冷负荷特征，我们采集了四个典型楼宇的能耗监测记录。\n"
            "表~\\ref{tab:cn_audit} 汇总了核心样本指标。\n"
            "\n"
            "\\begin{table}[htbp]\n"
            "  \\centering\n"
            "  \\caption{校园典型建筑季度运行能耗监测汇总}\n"
            "  \\label{tab:cn_audit}\n"
            "  \\begin{tabularx}{\\linewidth}{l >{\\raggedright\\arraybackslash}X r r r}\n"
            "    \\toprule\n"
            "    建筑名称 & 功能分区说明 & 建筑面积 ($\\text{m}^2$) & 基准电耗 (kWh) & 节能率 (\\%) \\\\\n"
            "    \\midrule\n"
            "    一号教学楼 & 常规教室与公共研讨空间 & 12,400 & 18,420 & 8.4 \\\\\n"
            "    中心图书馆 & 恒温阅览室与开放学习区 & 18,900 & 29,150 & 11.2 \\\\\n"
            "    信息实验楼 & 机房冷却与高密度算力室 & 9,600 & 31,680 & 6.9 \\\\\n"
            "    综合体育馆 & 间歇大空间通风与照明 & 14,200 & 15,840 & 14.5 \\\\\n"
            "    \\bottomrule\n"
            "  \\end{tabularx}\n"
            "\\end{table}\n"
            "\n"
            "\\section{评估模型建立}\n"
            "综合考虑建筑面积、平均气温偏离度与峰值负荷系数，建立单位周期归一化能耗指标如式~(\\ref{eq:cn_model}) 所示：\n"
            "\\begin{equation}\n"
            "  \\label{eq:cn_model}\n"
            "  \\hat{E}_i = \\beta_0 + \\beta_1 A_i + \\beta_2 \\Delta T_i + \\beta_3 \\rho_{\\text{peak},i} + \\varepsilon_i\n"
            "\\end{equation}\n"
            "其中 $\\hat{E}_i$ 表示第 $i$ 栋建筑的归一化能耗估计值，$A_i$ 为建筑面积，$\\Delta T_i$ 为气象度日偏离量。\n"
            "\n"
            "\\section{结论与展望}\n"
            "本模板由本机 MiKTeX 与 XeLaTeX 原生编译生成，支持直接编辑源码并触发 Guard 内容保全与 Policy 反伪修复双道门禁检查。\n"
            "\n"
            "\\bibliographystyle{plain}\n"
            "\\bibliography{refs}\n"
            "\\end{document}\n"
        )
        refs_bib = (
            "@techreport{iso50001,\n"
            "  author      = {{ISO Technical Committee 301}},\n"
            "  title       = {ISO 50001: Energy Management Systems -- Requirements with Guidance for Use},\n"
            "  institution = {International Organization for Standardization},\n"
            "  year        = {2018}\n"
            "}\n\n"
            "@article{paperfit2026,\n"
            "  author  = {PaperFit Authors},\n"
            "  title   = {PaperFit: Visual Layout Optimization for Academic LaTeX Manuscripts},\n"
            "  journal = {arXiv preprint arXiv:2605.10341},\n"
            "  year    = {2026}\n"
            "}\n"
        )
        return spec, {"main.tex": main_tex, "refs.bib": refs_bib}

    if template_id == "ieee_twocol":
        main_tex = (
            "\\documentclass[10pt,twocolumn,twoside]{IEEEtran}\n"
            "\\usepackage{amsmath,amssymb}\n"
            "\\usepackage{booktabs}\n"
            "\\usepackage{tabularx}\n"
            "\\usepackage{cite}\n"
            "\n"
            f"\\title{{{safe_title}}}\n"
            f"\\author{{{safe_author}}}\n"
            "\n"
            "\\begin{document}\n"
            "\\maketitle\n"
            "\n"
            "\\begin{abstract}\n"
            "Two-column academic venues enforce strict horizontal margins and package rules.\n"
            "This starter manuscript uses the native IEEEtran document class with column-safe tables,\n"
            "wrapped equations, and verified citations \\cite{iso50001,paperfit2026}.\n"
            "\\end{abstract}\n"
            "\n"
            "\\begin{IEEEkeywords}\n"
            "LaTeX typesetting, visual feedback loop, layout verification, IEEEtran.\n"
            "\\end{IEEEkeywords}\n"
            "\n"
            "\\section{Introduction}\n"
            "Automated document generation often passes compilation while still violating two-column width limits.\n"
            "Structured inspection and deterministic gates ensure that table resizing never relies on forbidden scaling hacks \\cite{paperfit2026}.\n"
            "\n"
            "\\section{Experimental Comparison}\n"
            "Table~\\ref{tab:ieee_res} reports representative layout convergence metrics inside a single IEEE column.\n"
            "\n"
            "\\begin{table}[htbp]\n"
            "  \\centering\n"
            "  \\caption{Baseline vs. Gated Visual Loop Metrics}\n"
            "  \\label{tab:ieee_res}\n"
            "  \\begin{tabularx}{\\columnwidth}{X r r}\n"
            "    \\toprule\n"
            "    Method & Compile (\\%) & Win (\\%) \\\\\n"
            "    \\midrule\n"
            "    VisualST & 94.0 & 29.5 \\\\\n"
            "    VisualMR & 97.5 & 65.0 \\\\\n"
            "    Gated Loop & 100.0 & 89.5 \\\\\n"
            "    \\bottomrule\n"
            "  \\end{tabularx}\n"
            "\\end{table}\n"
            "\n"
            "The composite layout penalty is computed via Eq.~(\\ref{eq:ieee_obj}):\n"
            "\\begin{multline}\n"
            "  \\label{eq:ieee_obj}\n"
            "  S(d) = 100 - w_{\\text{err}} N_{\\text{err}}(d) - w_{\\text{ov}} N_{\\text{ov}}(d) \\\\\n"
            "  - w_{\\text{cite}} N_{\\text{miss}}(d) - w_{\\text{page}} \\Delta P(d).\n"
            "\\end{multline}\n"
            "\n"
            "\\section{Conclusion}\n"
            "Native MiKTeX compilation paired with Guard and Policy gates keeps two-column manuscripts publication-ready \\cite{iso50001}.\n"
            "\n"
            "\\bibliographystyle{IEEEtran}\n"
            "\\bibliography{refs}\n"
            "\\end{document}\n"
        )
        refs_bib = (
            "@techreport{iso50001,\n"
            "  author      = {{ISO Technical Committee 301}},\n"
            "  title       = {ISO 50001: Energy Management Systems -- Requirements with Guidance for Use},\n"
            "  institution = {International Organization for Standardization},\n"
            "  year        = {2018}\n"
            "}\n\n"
            "@article{paperfit2026,\n"
            "  author  = {PaperFit Authors},\n"
            "  title   = {PaperFit: Visual Layout Optimization for Academic LaTeX Manuscripts},\n"
            "  journal = {arXiv preprint arXiv:2605.10341},\n"
            "  year    = {2026}\n"
            "}\n"
        )
        return spec, {"main.tex": main_tex, "refs.bib": refs_bib}

    # article_en
    main_tex = (
        "\\documentclass[11pt]{article}\n"
        "\\usepackage[margin=1in]{geometry}\n"
        "\\usepackage{amsmath,amssymb}\n"
        "\\usepackage{booktabs}\n"
        "\\usepackage{tabularx}\n"
        "\n"
        f"\\title{{{safe_title}}}\n"
        f"\\author{{{safe_author}}}\n"
        "\\date{\\today}\n"
        "\n"
        "\\begin{document}\n"
        "\\maketitle\n"
        "\n"
        "\\begin{abstract}\n"
        "This clean single-column report template demonstrates native local compilation,\n"
        "protected citation tracking, and deterministic typesetting audit \\cite{paperfit2026}.\n"
        "\\end{abstract}\n"
        "\n"
        "\\section{Overview}\n"
        "Table~\\ref{tab:en_summary} summarizes the standard checklist enforced during iterative layout refinement.\n"
        "\n"
        "\\begin{table}[htbp]\n"
        "  \\centering\n"
        "  \\caption{Core Typesetting Quality Checks}\n"
        "  \\label{tab:en_summary}\n"
        "  \\begin{tabularx}{\\linewidth}{l >{\\raggedright\\arraybackslash}X r}\n"
        "    \\toprule\n"
        "    Gate & Verification Scope & Target \\\\\n"
        "    \\midrule\n"
        "    Guard & Preserve all citations, labels, refs, and captions & 0 lost \\\\\n"
        "    Policy & Block resizebox, tiny/scriptsize, bare vspace & 0 added \\\\\n"
        "    Compiler & Resolve Overfull hbox and BibTeX cross-references & 100\\% \\\\\n"
        "    \\bottomrule\n"
        "  \\end{tabularx}\n"
        "\\end{table}\n"
        "\n"
        "\\section{Formulation}\n"
        "The verifiable quality index is expressed as:\n"
        "\\begin{equation}\n"
        "  \\label{eq:en_score}\n"
        "  Q = \\max\\bigl(0,\\; 100 - \\sum_{k} \\Delta_k\\bigr).\n"
        "\\end{equation}\n"
        "\n"
        "\\bibliographystyle{plain}\n"
        "\\bibliography{refs}\n"
        "\\end{document}\n"
    )
    refs_bib = (
        "@article{paperfit2026,\n"
        "  author  = {PaperFit Authors},\n"
        "  title   = {PaperFit: Visual Layout Optimization for Academic LaTeX Manuscripts},\n"
        "  journal = {arXiv preprint arXiv:2605.10341},\n"
        "  year    = {2026}\n"
        "}\n"
    )
    return spec, {"main.tex": main_tex, "refs.bib": refs_bib}
