#!/usr/bin/env node
/**
 * Thin Node ESM bridge for Python Companion Workbench.
 *
 * Exposes existing zero-dependency `lib/core/*` capabilities as single-line JSON
 * on stdout. Diagnostic logs MUST go to stderr so Python callers can parse stdout
 * deterministically.
 *
 * Commands:
 *   node bridge/bridge.mjs compile --dir <absDir> --entry <main.tex>
 *   node bridge/bridge.mjs check   --base <r0.tex> --before <prev.tex> --after <cand.tex>
 *   node bridge/bridge.mjs audit   --dir <absDir> --entry <main.tex>
 *   node bridge/bridge.mjs doctor
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { DEFAULTS } from '../lib/config.js'
import { probeEnv, latexmkStatus } from '../lib/core/env.js'
import { build } from '../lib/core/compile.js'
import { renderPages } from '../lib/core/render.js'
import { snapshot, verifySnapshot } from '../lib/core/guard.js'
import { checkPolicy } from '../lib/core/policy.js'
import { lintProject } from '../lib/core/lint.js'
import { bibAction, parseBib } from '../lib/core/bib.js'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(HERE, '..')

function parseArgs(argv) {
  const cmd = argv[0] || ''
  const flags = {}
  for (let i = 1; i < argv.length; i++) {
    const token = argv[i]
    if (token.startsWith('--')) {
      const key = token.slice(2)
      const next = argv[i + 1]
      if (next !== undefined && !next.startsWith('--')) {
        flags[key] = next
        i += 1
      } else {
        flags[key] = true
      }
    }
  }
  return { cmd, flags }
}

function readUtf8(filePath) {
  return fs.readFileSync(path.resolve(filePath), 'utf8')
}

async function cmdCompile(flags) {
  const dir = flags.dir ? path.resolve(String(flags.dir)) : ''
  const entry = flags.entry ? String(flags.entry) : 'main.tex'
  if (!dir || !fs.existsSync(dir)) {
    return {
      ok: false,
      pageCount: 0,
      pages: [],
      errors: [{ line: null, message: '工程目录不存在：' + dir }],
      overfull: [],
      missingCitations: [],
      reason: 'DIR_NOT_FOUND',
    }
  }

  const config = { ...DEFAULTS }
  const res = await build({ dir, entry, engine: 'auto', clean: flags.clean === true || flags.clean === 'true', config })
  const passed = res.status === 'passed' && (!Array.isArray(res.errors) || res.errors.length === 0)

  let renderedPaths = []
  let renderBackend = null
  if (res.pdfPath && fs.existsSync(res.pdfPath)) {
    const pagesOut = path.join(dir, config.workDir, 'pages')
    fs.mkdirSync(pagesOut, { recursive: true })
    // Clear stale PNGs before rendering so page count never leaks from earlier runs.
    for (const f of fs.readdirSync(pagesOut)) {
      if (f.toLowerCase().endsWith('.png')) {
        try { fs.unlinkSync(path.join(pagesOut, f)) } catch { /* ignore */ }
      }
    }
    const rendered = await renderPages({
      pdfPath: res.pdfPath,
      pages: 'all',
      dpi: Number(flags.dpi) || 150,
      outDir: pagesOut,
      config,
    })
    renderBackend = rendered.backend || null
    if (Array.isArray(rendered.pages)) {
      renderedPaths = rendered.pages
        .slice()
        .sort((a, b) => (a.index || 0) - (b.index || 0))
        .map((p) => path.resolve(p.path))
    }
  }

  return {
    ok: passed,
    status: res.status,
    engine: res.engine || null,
    via: res.via || null,
    passes: res.passes ?? null,
    durationMs: res.durationMs ?? null,
    renderBackend,
    pdfPath: res.pdfPath && fs.existsSync(res.pdfPath) ? path.resolve(res.pdfPath) : null,
    pageCount: Number(res.pages) || renderedPaths.length || 0,
    pages: renderedPaths,
    errors: (res.errors || []).map((e) => ({
      file: e.file || entry,
      line: Number.isFinite(e.line) ? e.line : null,
      message: String(e.message || e.raw || '编译错误'),
    })),
    overfull: (res.overfull || []).map((o) => ({
      file: o.file || entry,
      line: Number.isFinite(o.line) ? o.line : null,
      amountPt: Number.isFinite(o.amountPt) ? Number(o.amountPt) : null,
      text: String(o.text || ''),
    })),
    missingCitations: Array.isArray(res.missingCitations) ? res.missingCitations.map(String) : [],
    reason: res.reason || null,
  }
}

function cmdCheck(flags) {
  const baseText = readUtf8(flags.base)
  const beforeText = readUtf8(flags.before)
  const afterText = readUtf8(flags.after)

  const baseSnap = snapshot([{ path: 'main.tex', text: baseText }])
  const guardRes = verifySnapshot(baseSnap, [{ path: 'main.tex', text: afterText }])
  const policyRes = checkPolicy(beforeText, afterText)

  return {
    guard: {
      ok: guardRes.ok === true,
      lost: Array.isArray(guardRes.protectedLost) ? guardRes.protectedLost : [],
      warnings: Array.isArray(guardRes.warnings) ? guardRes.warnings : [],
      counts: {
        cites: (guardRes.protected?.cites || []).length,
        labels: (guardRes.protected?.labels || []).length,
        refs: (guardRes.protected?.refs || []).length,
        captions: (guardRes.protected?.captions || []).length,
      },
    },
    policy: {
      ok: policyRes.ok === true,
      violations: (policyRes.violations || []).map((v) => ({
        id: v.id,
        name: v.name || v.id,
        severity: v.severity || 'major',
        line: Number.isFinite(v.line) ? v.line : null,
        message: v.message,
        hint: v.hint || '',
      })),
    },
  }
}

function loadTemplatesFile() {
  return JSON.parse(fs.readFileSync(path.join(ROOT, 'lib', 'data', 'templates.json'), 'utf8'))
}

function stripLatexComments(text) {
  return String(text || '')
    .split(/\r?\n/)
    .map((line) => line.replace(/(^|[^\\])%.*$/, '$1'))
    .join('\n')
}

function detectTemplateInfo(texText, tplRaw) {
  const clean = stripLatexComments(texText)
  const templates = tplRaw.templates || {}
  const rules = Array.isArray(tplRaw.detection_rules) ? tplRaw.detection_rules : []

  const clsMatch = /\\documentclass(?:\[([^\]]*)\])?\{([^}]+)\}/.exec(clean)
  const classOptions = clsMatch && clsMatch[1] ? clsMatch[1].split(',').map((s) => s.trim()).filter(Boolean) : []
  const documentClass = clsMatch && clsMatch[2] ? clsMatch[2].trim() : null

  const packages = new Set()
  const pkgRe = /\\usepackage(?:\[[^\]]*\])?\{([^}]*)\}/g
  let m
  while ((m = pkgRe.exec(clean)) !== null) {
    for (const item of m[1].split(',').map((s) => s.trim()).filter(Boolean)) {
      packages.add(item)
    }
  }

  let matchedId = null
  let columnOverride = null
  const preambleEnd = clean.indexOf('\\begin{document}')
  const preamble = preambleEnd >= 0 ? clean.slice(0, preambleEnd) : clean.slice(0, 6000)

  // 1. 优先匹配特定顶会/期刊规则（如 IEEEtran、cvpr、iclr2025 等）
  for (const rule of rules) {
    if (!rule || !rule.pattern) continue
    const pat = String(rule.pattern).toLowerCase()
    const hay = preamble.toLowerCase()
    if (hay.includes(pat)) {
      if (rule.template && templates[rule.template] && !matchedId) {
        matchedId = rule.template
      }
      if (rule.column_type && !columnOverride) {
        columnOverride = rule.column_type
      }
    }
  }

  // 2. 回退匹配文档类名（如 article / report / book / ctexart / ctexrep / ctexbook）
  if (!matchedId && documentClass) {
    const exact = Object.keys(templates).find((k) => k.toLowerCase() === documentClass.toLowerCase())
    if (exact) matchedId = exact
  }

  const spec = matchedId ? templates[matchedId] : null
  const hasTwoColOpt = classOptions.some((o) => o.toLowerCase() === 'twocolumn')
  const columnType = hasTwoColOpt ? 'double' : (spec?.column_type || columnOverride || 'single')

  const forbiddenList = Array.isArray(spec?.forbidden_packages) ? spec.forbidden_packages : []
  const forbiddenPackageHits = forbiddenList
    .filter((pkg) => packages.has(pkg))
    .map((pkg) => ({
      package: pkg,
      message: `${spec?.name || matchedId} 模板不建议使用 \\usepackage{${pkg}}`,
    }))

  const macroSubs = spec?.macro_substitutions && typeof spec.macro_substitutions === 'object' ? spec.macro_substitutions : {}
  const macroSubstitutionHits = Object.entries(macroSubs)
    .filter(([macro]) => clean.includes(macro))
    .map(([macro, advice]) => ({ macro, advice: String(advice) }))

  return {
    id: matchedId,
    name: spec?.name || (documentClass ? `自定义文档类 (${documentClass})` : '未识别文档类'),
    known: Boolean(spec),
    documentClass,
    classOptions,
    columnType,
    expectedPages: spec?.expected_pages ?? null,
    defaultFigureWidth: spec?.default_figure_width || (columnType === 'double' ? '\\columnwidth' : '\\linewidth'),
    defaultTableWidth: spec?.default_table_width || (columnType === 'double' ? '\\columnwidth' : '\\linewidth'),
    pageMargins: spec?.page_margins || null,
    notes: spec?.notes || (documentClass ? `未内置 ${documentClass} 专属规范，已按通用${columnType === 'double' ? '双栏' : '单栏'}基线运行。` : ''),
    packages: [...packages].sort(),
    forbiddenPackageHits,
    macroSubstitutionHits,
  }
}

function listProjectFilesByExt(dir, ext, depth = 0) {
  if (depth > 2) return []
  const skip = new Set(['.git', 'node_modules', '.latex-studio', 'build', 'aux', 'auxfiles', 'pages', 'backups', 'reports', 'presets', '__MACOSX'])
  let entries = []
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true })
  } catch {
    return []
  }
  const out = []
  for (const item of entries) {
    if (item.name.startsWith('.')) continue
    const abs = path.join(dir, item.name)
    if (item.isDirectory()) {
      if (skip.has(item.name)) continue
      out.push(...listProjectFilesByExt(abs, ext, depth + 1))
    } else if (item.isFile() && path.extname(item.name).toLowerCase() === ext) {
      out.push(abs)
    }
  }
  return out
}

async function cmdAudit(flags) {
  const dir = flags.dir ? path.resolve(String(flags.dir)) : ''
  const entry = flags.entry ? String(flags.entry) : 'main.tex'
  if (!dir || !fs.existsSync(dir)) {
    return { ok: false, error: '工程目录不存在：' + dir }
  }

  const entryAbs = path.resolve(dir, entry)
  const entryText = fs.existsSync(entryAbs) ? fs.readFileSync(entryAbs, 'utf8') : ''
  const tplRaw = loadTemplatesFile()
  const template = detectTemplateInfo(entryText, tplRaw)

  const lintRes = lintProject({
    dir,
    entry,
    config: { ...DEFAULTS, enableChktex: false },
  })
  const lintFindings = (lintRes.findings || [])
    .map((f) => ({
      rule: f.rule || 'lint',
      severity: f.severity || 'minor',
      file: f.file ? path.relative(dir, f.file).replaceAll('\\', '/') : entry,
      line: Number.isFinite(f.line) ? f.line : null,
      message: String(f.message || ''),
      hint: String(f.hint || ''),
    }))
    .filter((f) => !f.file.startsWith('presets/'))

  const texAbsList = listProjectFilesByExt(dir, '.tex')
  const texRelList = texAbsList.map((p) => path.relative(dir, p).replaceAll('\\', '/'))
  if (fs.existsSync(entryAbs)) {
    const entryRel = path.relative(dir, entryAbs).replaceAll('\\', '/')
    if (!texRelList.includes(entryRel)) texRelList.unshift(entryRel)
  }

  const bibAbsList = listProjectFilesByExt(dir, '.bib')
  const bibFiles = bibAbsList.map((p) => path.relative(dir, p).replaceAll('\\', '/'))
  let entryCount = 0
  const missingSet = new Set()
  const uncitedSet = new Set()
  const bibIssues = []
  let bibOk = true

  for (const bibAbs of bibAbsList) {
    try {
      const parsed = parseBib(fs.readFileSync(bibAbs, 'utf8'))
      entryCount += (parsed.entries || []).length
    } catch {
      /* ignore parse count error; bibAction reports it */
    }
    const auditRes = await bibAction({
      action: 'audit',
      bibPath: bibAbs,
      texFiles: texRelList,
      baseDir: dir,
      config: DEFAULTS,
    })
    if (auditRes.ok === false) bibOk = false
    for (const key of auditRes.missingInBib || []) missingSet.add(key)
    for (const key of auditRes.uncited || []) uncitedSet.add(key)
    for (const iss of auditRes.issues || []) {
      bibIssues.push({
        code: iss.code || 'BIB',
        severity: iss.severity || 'info',
        message: String(iss.message || ''),
        key: iss.key || null,
      })
    }
  }

  return {
    ok: true,
    template,
    lint: {
      count: lintFindings.length,
      findings: lintFindings,
    },
    bib: {
      files: bibFiles,
      ok: bibOk,
      entryCount,
      missingInBib: [...missingSet].sort(),
      uncited: [...uncitedSet].sort(),
      issues: bibIssues,
    },
  }
}

async function cmdDoctor() {
  const envReport = await probeEnv({ ...DEFAULTS })
  const lmk = latexmkStatus()
  const tplRaw = loadTemplatesFile()
  const tplMap = tplRaw.templates || {}
  const templateIds = Object.keys(tplMap)
  const templateDetails = templateIds.map((id) => ({
    id,
    name: tplMap[id].name || id,
    columnType: tplMap[id].column_type || 'single',
    expectedPages: tplMap[id].expected_pages ?? null,
    forbiddenPackages: tplMap[id].forbidden_packages || [],
    notes: tplMap[id].notes || '',
  }))
  return {
    ok: Boolean(envReport?.latex?.path || envReport?.latex?.engines?.pdflatex || envReport?.latex?.engines?.xelatex),
    latex: {
      isMiKTeX: Boolean(envReport?.latex?.isMiKTeX),
      version: envReport?.latex?.version || null,
      engines: envReport?.latex?.engines || {},
      latexmk: lmk,
      bibtex: envReport?.latex?.bibtex || null,
      biber: envReport?.latex?.biber || null,
    },
    poppler: envReport?.poppler || {},
    node: envReport?.node || { version: process.version },
    templates: templateIds,
    templateDetails,
    advice: envReport?.advice || [],
  }
}

async function main() {
  const { cmd, flags } = parseArgs(process.argv.slice(2))
  let output
  if (cmd === 'compile') {
    output = await cmdCompile(flags)
  } else if (cmd === 'check') {
    output = cmdCheck(flags)
  } else if (cmd === 'audit') {
    output = await cmdAudit(flags)
  } else if (cmd === 'doctor') {
    output = await cmdDoctor()
  } else {
    output = { ok: false, error: '未知命令：' + cmd + '（支持 compile | check | audit | doctor）' }
    process.exitCode = 2
  }
  process.stdout.write(JSON.stringify(output) + '\n')
}

main().catch((err) => {
  process.stderr.write(String(err?.stack || err) + '\n')
  process.stdout.write(JSON.stringify({ ok: false, error: String(err?.message || err) }) + '\n')
  process.exitCode = 1
})
