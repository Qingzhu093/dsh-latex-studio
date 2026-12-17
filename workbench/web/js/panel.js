/**
 * 右侧独立标签「诊断与门禁」：
 * 彻底与「DSH 对话」解耦，专注呈现质量评分、编译报错/溢出定位、Guard/Policy 安全门禁与文献体检。
 */

import { icons } from './icons.js?v=0.7.1'
import { renderPlainDiff } from './editor.js?v=0.7.1'

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

function renderSparkline(rounds, activeIdx) {
  if (!rounds || rounds.length < 2) return ''
  const w = 166
  const h = 48
  const padX = 18
  const padTop = 16
  const padBottom = 6
  const stepX = (w - padX * 2) / Math.max(1, rounds.length - 1)
  const pts = rounds.map((r, i) => {
    const score = Number(r.score?.total ?? 0)
    const x = padX + i * stepX
    const y = padTop + ((100 - Math.max(0, Math.min(100, score))) / 100) * (h - padTop - padBottom)
    return { x, y, score }
  })
  const polyline = pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  const nodes = pts
    .map((p, i) => {
      const isCur = i === activeIdx
      return `
        <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${isCur ? 3.8 : 2.6}" fill="${isCur ? '#1a1a1d' : '#8c8c94'}" />
        <text x="${p.x.toFixed(1)}" y="${(p.y - 6).toFixed(1)}" text-anchor="middle" font-size="9" font-family="JetBrains Mono, Consolas, monospace" fill="${isCur ? '#1a1a1d' : '#8c8c94'}" font-weight="${isCur ? '600' : '400'}">${p.score}</text>
      `
    })
    .join('')
  return `
    <div class="score-spark">
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="48" role="img" aria-label="版本得分变化折线">
        <polyline fill="none" stroke="#c8c4b8" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" points="${polyline}" />
        ${nodes}
      </svg>
    </div>
  `
}

function extractJumpLine(detail) {
  const m = /第\s*(\d+)\s*行/.exec(String(detail || ''))
  return m ? Number(m[1]) : null
}

function renderGateLog(events) {
  const blocked = (events || []).filter((e) => e.type === 'blocked')
  if (blocked.length === 0) return ''
  return `
    <section class="section-block">
      <div class="eyebrow">
        <span>GATE INTERCEPTIONS</span>
        <span class="tabular">${blocked.length} 次拦截</span>
      </div>
      <div class="event-stream">
        ${blocked
          .map((ev) => {
            const reasons = (ev.reasons || [])
              .map(
                (r) => `
                <div class="event-copy">
                  <strong class="tabular">${esc(r.id)}</strong>${r.line ? ` · 第 ${r.line} 行` : ''} — ${esc(r.message)}
                </div>
                ${r.hint ? `<div class="event-hint">合规指引：${esc(r.hint)}</div>` : ''}
              `
              )
              .join('')
            const diffFold = ev.diff
              ? `<details class="event-diff-fold"><summary>查看被拦截的改动</summary><div style="margin-top:6px;">${renderPlainDiff(ev.diff)}</div></details>`
              : ''
            return `
              <article class="event-entry blocked">
                <div class="event-title-row">
                  <span class="event-title-left">${icons.slash(13)}<span>${esc(ev.name || '安全门禁拦截')}</span></span>
                  <span class="event-verdict">BLOCKED</span>
                </div>
                ${reasons}
                ${diffFold}
              </article>
            `
          })
          .join('')}
      </div>
    </section>
  `
}

function renderAuditSection(audit) {
  if (!audit || !audit.ok) return ''
  const tpl = audit.template || {}
  const bib = audit.bib || {}
  const lintFindings = (audit.lint?.findings || []).slice(0, 6)
  const forbiddenHits = tpl.forbiddenPackageHits || []
  const macroHits = tpl.macroSubstitutionHits || []
  const missingBib = bib.missingInBib || []
  const uncitedBib = bib.uncited || []

  const colLabel = tpl.columnType === 'double' ? '双栏' : '单栏'
  const bibSummary =
    (bib.files || []).length > 0
      ? `条目 ${bib.entryCount ?? 0} · 缺引 ${missingBib.length} · 未引用 ${uncitedBib.length}`
      : '未检测到 .bib 文献库'

  const rows = []
  for (const hit of forbiddenHits) {
    rows.push(`
      <div class="audit-row warn">
        <span class="metric-tag err">宏包冲突</span>
        <span class="audit-copy">${esc(hit.message)}</span>
      </div>
    `)
  }
  for (const hit of macroHits) {
    rows.push(`
      <div class="audit-row">
        <span class="metric-tag">宏替换</span>
        <span class="audit-copy">${esc(hit.macro)} — ${esc(hit.advice)}</span>
      </div>
    `)
  }
  if (missingBib.length > 0) {
    rows.push(`
      <div class="audit-row warn">
        <span class="metric-tag err">缺失引用</span>
        <span class="audit-copy tabular">${esc(missingBib.join(', '))}</span>
      </div>
    `)
  }
  if (uncitedBib.length > 0) {
    rows.push(`
      <div class="audit-row">
        <span class="metric-tag">未引用条目</span>
        <span class="audit-copy tabular">${esc(uncitedBib.join(', '))}</span>
      </div>
    `)
  }
  for (const f of lintFindings) {
    const isErr = f.severity === 'critical' || f.severity === 'major'
    rows.push(`
      <button class="metric-row ${f.line ? '' : 'static'}" type="button" data-jump="${f.line ?? ''}" title="${f.line ? '点击定位到源码第 ' + f.line + ' 行' : ''}">
        <span class="metric-main">
          <span class="metric-tag ${isErr ? 'err' : ''}">${esc(f.rule)}</span>
          <span class="metric-detail">${f.line ? 'L' + f.line + ' · ' : ''}${esc(f.message)}</span>
        </span>
      </button>
    `)
  }

  return `
    <section class="section-block">
      <div class="eyebrow">
        <span>DOCUMENT &amp; BIBTEX AUDIT</span>
        <span class="tabular">${esc(tpl.documentClass || 'article')} · ${colLabel}</span>
      </div>
      <div class="gate-strip">
        <div class="gate-col">
          <div class="gate-head">
            ${icons.book(13)}
            <span>文档结构</span>
          </div>
          <div class="gate-meta">${esc(tpl.name || '通用文档类')} · 表宽 ${esc(tpl.defaultTableWidth || '\\linewidth')}</div>
        </div>
        <div class="gate-col">
          <div class="gate-head">
            <span>文献对账</span>
            <span class="gate-status-text ${missingBib.length > 0 ? 'fail' : ''}">${missingBib.length > 0 ? '缺引' : '正常'}</span>
          </div>
          <div class="gate-meta">${esc(bibSummary)}</div>
        </div>
      </div>
      ${
        rows.length > 0
          ? `<div class="audit-list">${rows.join('')}</div>`
          : '<div class="gate-meta" style="color:var(--pine);">宏包、静态检查与 BibTeX 对账无异常。</div>'
      }
    </section>
  `
}

export function render(
  container,
  state,
  roundIndex,
  { onJumpLine, onPresetStep, busy = false } = {}
) {
  if (!container) return
  const rounds = state?.rounds || []
  const round = rounds[roundIndex] || null
  const prevRound = roundIndex > 0 ? rounds[roundIndex - 1] : null

  if (!round) {
    container.innerHTML = `
      <div class="audit-flow">
        <div class="quiet-empty">
          <h3>暂无诊断结果</h3>
          点击右上角「编译 PDF」后，这里将展示精确到行号的编译诊断、版心溢出、内容保全与文献体检。
        </div>
      </div>
    `
    return
  }

  const total = Number(round.score?.total ?? 0)
  const items = round.score?.items || []
  const delta = prevRound ? total - Number(prevRound.score?.total ?? 0) : null
  const deltaHtml =
    delta !== null && delta !== 0
      ? `<span class="score-delta ${delta < 0 ? 'down' : ''}">${delta > 0 ? '+' + delta : delta}</span>`
      : ''

  const guard = round.guard || { ok: true, lost: [] }
  const policy = round.policy || { ok: true, violations: [] }
  const blockedCount = (round.events || []).filter((e) => e.type === 'blocked').length
  const countsText = guard.counts
    ? `cite ${guard.counts.cites} · label ${guard.counts.labels} · ref ${guard.counts.refs} · cap ${guard.counts.captions}`
    : '引用与标签完整'

  const offlineDemoHtml = state?.hasPresets
    ? `
      <section class="section-block offline-demo-block">
        <div class="offline-demo-row">
          <span class="gate-meta">演示保底（断网时可用）</span>
          <button class="quiet-btn" data-preset-step type="button" ${busy ? 'disabled' : ''}>离线预设单步演示</button>
        </div>
      </section>
    `
    : ''

  container.innerHTML = `
    <div class="audit-flow">
      <!-- 1. 版面质量分与可点击行号诊断 -->
      <section class="section-block">
        <div class="eyebrow">
          <span>QUALITY SCORE · v${round.round}</span>
          <span class="tabular">${round.compile?.pageCount ?? 0} / ${state.pageBudget ?? '∞'} 页</span>
        </div>

        <div class="score-row">
          <div class="score-figure-wrap">
            <span class="score-figure ${total === 100 ? 'perfect' : ''}">${total}</span>
            <span class="score-denom">/ 100</span>
            ${deltaHtml}
          </div>
          ${renderSparkline(rounds, roundIndex)}
        </div>

        <div class="metric-list">
          ${
            items.length === 0
              ? `<div class="metric-row static"><span class="metric-main" style="color:var(--pine);font-weight:500;">${icons.check(13)}<span>零编译错误、零版心溢出、零缺失引用</span></span><span class="tabular" style="color:var(--pine);">0</span></div>`
              : items
                  .map((it) => {
                    const lineNo = extractJumpLine(it.detail)
                    const isErr = it.name.includes('失败') || it.name.includes('丢失')
                    return `
                      <button class="metric-row ${lineNo ? '' : 'static'}" type="button" data-jump="${lineNo ?? ''}" title="${lineNo ? '点击定位到源码第 ' + lineNo + ' 行' : ''}">
                        <span class="metric-main">
                          <span class="metric-tag ${isErr ? 'err' : ''}">${esc(it.name.replace(' 溢出', ''))}</span>
                          <span class="metric-detail">${esc(it.detail)}</span>
                        </span>
                        <span class="metric-delta">${it.delta}</span>
                      </button>
                    `
                  })
                  .join('')
          }
        </div>
      </section>

      <!-- 2. 双道硬门禁 -->
      <section class="section-block">
        <div class="eyebrow"><span>SAFETY GATES</span></div>
        <div class="gate-strip">
          <div class="gate-col">
            <div class="gate-head">
              ${icons.shield(13)}
              <span>Guard 内容保全</span>
              <span class="gate-status-text ${guard.ok ? '' : 'fail'}">${guard.ok ? '通过' : '拦截'}</span>
            </div>
            <div class="gate-meta">${guard.ok ? esc(countsText) : '丢失：' + esc((guard.lost || []).join(', '))}</div>
          </div>

          <div class="gate-col">
            <div class="gate-head">
              ${icons.slash(13)}
              <span>Policy 反伪修复</span>
              <span class="gate-status-text ${policy.ok ? '' : 'fail'}">${policy.ok ? '合规' : '违规'}</span>
            </div>
            <div class="gate-meta">${blockedCount > 0 ? `已拦截 ${blockedCount} 次违规改法` : '新增禁用写法 0 处'}</div>
          </div>
        </div>
      </section>

      <!-- 3. 门禁拦截记录（仅存在真正安全拦截时显现） -->
      ${renderGateLog(round.events)}

      <!-- 4. 文档规范与 BibTeX 体检 -->
      ${renderAuditSection(round.audit)}

      <!-- 5. 离线演示保底入口 -->
      ${offlineDemoHtml}
    </div>
  `

  container.querySelectorAll('[data-jump]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const lineNo = Number(btn.dataset.jump)
      if (Number.isFinite(lineNo) && lineNo > 0 && typeof onJumpLine === 'function') {
        onJumpLine(lineNo)
      }
    })
  })

  const presetBtn = container.querySelector('[data-preset-step]')
  if (presetBtn && typeof onPresetStep === 'function') {
    presetBtn.addEventListener('click', () => onPresetStep())
  }
}
