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

async function cmdDoctor() {
  const envReport = await probeEnv({ ...DEFAULTS })
  const lmk = latexmkStatus()
  const tplRaw = JSON.parse(fs.readFileSync(path.join(ROOT, 'lib', 'data', 'templates.json'), 'utf8'))
  const templateIds = Object.keys(tplRaw.templates || {})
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
  } else if (cmd === 'doctor') {
    output = await cmdDoctor()
  } else {
    output = { ok: false, error: '未知命令：' + cmd + '（支持 compile | check | doctor）' }
    process.exitCode = 2
  }
  process.stdout.write(JSON.stringify(output) + '\n')
}

main().catch((err) => {
  process.stderr.write(String(err?.stack || err) + '\n')
  process.stdout.write(JSON.stringify({ ok: false, error: String(err?.message || err) }) + '\n')
  process.exitCode = 1
})
