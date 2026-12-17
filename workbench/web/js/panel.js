/**
 * 右侧检视栏「诊断与门禁」视图：零套娃卡片，靠 56px 衬线分数、极简元数据与校对朱红拦截实录建立焦点。
 */

import { icons } from './icons.js'
import { renderPlainDiff } from './editor.js'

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
    return { x, y, score, round: r.round }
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
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="48" role="img" aria-label="多轮得分收敛折线">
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

function renderEvents(events, { mode = 'dsh' } = {}) {
  if (!events || events.length === 0) {
    const tip =
      mode === 'preset'
        ? '当前为离线预设模式。点击右上角「预设修一轮」，观察门禁如何拦截违规改法并自动重试合规方案。'
        : '点击右上角「启动 DSH 闭环」，本机 DeepSeek Harness 将直接调用插件工具链实时修版并同步刷新左栏源码与中间页图。'
    return `<div style="font-size:12px;color:var(--ink-muted);line-height:1.65;">${tip}</div>`
  }
  return `
    <div class="event-stream">
      ${events
        .map((ev) => {
          const metaParts = []
          if (ev.source === 'dsh') metaParts.push('DSH 实时')
          if (ev.steps) metaParts.push(`${ev.steps} 步`)
          if (ev.durationMs) metaParts.push(`${(ev.durationMs / 1000).toFixed(1)}s`)
          const metaBadge = metaParts.length ? `<div class="event-meta tabular">${esc(metaParts.join(' · '))}</div>` : ''
          const instrRow = ev.instruction
            ? `<div class="event-hint">指令：${esc(ev.instruction)}</div>`
            : ''
          if (ev.type === 'blocked') {
            const reasons = (ev.reasons || [])
              .map(
                (r) => `
                <div class="event-copy">
                  <strong class="tabular">${esc(r.kind === 'policy' ? r.id : r.id)}</strong>${r.line ? ` · 第 ${r.line} 行` : ''} — ${esc(r.message)}
                </div>
                ${r.hint ? `<div class="event-hint">合规指引：${esc(r.hint)}</div>` : ''}
              `
              )
              .join('')
            const diffFold = ev.diff
              ? `<details class="event-diff-fold"><summary>查看被拦截的候选改动</summary><div style="margin-top:6px;">${renderPlainDiff(ev.diff)}</div></details>`
              : ''
            return `
              <article class="event-entry blocked">
                <div class="event-title-row">
                  <span class="event-title-left">${icons.slash(13)}<span>${esc(ev.name || '尝试 ' + ev.attempt)}</span></span>
                  <span class="event-verdict">BLOCKED</span>
                </div>
                ${metaBadge}
                ${reasons}
                ${diffFold}
              </article>
            `
          }
          if (ev.type === 'accepted') {
            const copy = ev.summary
              ? esc(ev.summary)
              : '通过内容保全、反伪修复校验与本地重编译验证。'
            return `
              <article class="event-entry accepted">
                <div class="event-title-row">
                  <span class="event-title-left">${icons.check(13)}<span>${esc(ev.name || '尝试 ' + ev.attempt)}</span></span>
                  <span class="event-verdict">PASSED</span>
                </div>
                ${metaBadge}
                ${instrRow}
                <div class="event-copy">${copy}</div>
              </article>
            `
          }
          return `
            <article class="event-entry">
              <div class="event-title-row">
                <span class="event-title-left">${icons.alert(13)}<span>闭环结束</span></span>
                <span class="event-verdict">DONE</span>
              </div>
              <div class="event-copy">${esc(ev.message || '当前已无更多修复提案。')}</div>
            </article>
          `
        })
        .join('')}
    </div>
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
      ? `条目 ${bib.entryCount ?? 0} · 缺引 ${missingBib.length} · 孤立 ${uncitedBib.length}`
      : '未检测到 .bib 文件'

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
        <span class="metric-tag err">缺失文献</span>
        <span class="audit-copy tabular">${esc(missingBib.join(', '))}</span>
      </div>
    `)
  }
  if (uncitedBib.length > 0) {
    rows.push(`
      <div class="audit-row">
        <span class="metric-tag">孤立文献</span>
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
        <span>TEMPLATE &amp; AUDIT</span>
        <span class="tabular">${esc(tpl.id || tpl.documentClass || 'generic')} · ${colLabel}</span>
      </div>
      <div class="gate-strip">
        <div class="gate-col">
          <div class="gate-head">
            ${icons.book(13)}
            <span>${esc(tpl.name || '通用文档类')}</span>
          </div>
          <div class="gate-meta">表宽 ${esc(tpl.defaultTableWidth || '\\linewidth')}${tpl.expectedPages ? ' · 建议 ' + tpl.expectedPages + ' 页' : ''}</div>
        </div>
        <div class="gate-col">
          <div class="gate-head">
            <span>BibTeX 对账</span>
            <span class="gate-status-text ${missingBib.length > 0 ? 'fail' : ''}">${missingBib.length > 0 ? '缺引' : '就绪'}</span>
          </div>
          <div class="gate-meta">${esc(bibSummary)}</div>
        </div>
      </div>
      ${
        rows.length > 0
          ? `<div class="audit-list">${rows.join('')}</div>`
          : `<div class="gate-meta" style="color:var(--pine);">模板宏包合规，静态 Lint 与 BibTeX 审计无异常。</div>`
      }
    </section>
  `
}

function renderLiveTrace(trace, running) {
  if (!Array.isArray(trace) || trace.length === 0) return ''
  // 归并 tool_call 与 tool_result 便于清爽展示
  const resultMap = new Map()
  for (const item of trace) {
    if (item.type === 'tool_result' && item.callId) {
      resultMap.set(item.callId, item)
    }
  }
  const rows = []
  for (const item of trace) {
    if (item.type === 'tool_call') {
      const res = resultMap.get(item.callId)
      const isDone = Boolean(res)
      const isBlocked = Boolean(res?.blocked)
      const cls = isBlocked ? 'blocked' : (item.isPluginTool ? 'plugin' : '')
      const stateBadge = isBlocked
        ? '<span class="trace-status fail">BLOCKED</span>'
        : isDone
        ? '<span class="trace-status ok">OK</span>'
        : '<span class="trace-status run">RUN</span>'
      rows.push(`
        <div class="trace-row ${cls}">
          <div class="trace-head">
            <span class="trace-tool tabular">${esc(item.tool)}</span>
            ${item.summary ? `<span class="trace-args">${esc(item.summary)}</span>` : ''}
            ${stateBadge}
          </div>
          ${res?.summary && isBlocked ? `<div class="trace-note fail">${esc(res.summary)}</div>` : ''}
        </div>
      `)
    } else if (item.type === 'source_sync') {
      const gOk = item.guard?.ok !== false
      const pOk = item.policy?.ok !== false
      rows.push(`
        <div class="trace-row sync ${gOk && pOk ? '' : 'blocked'}">
          <div class="trace-head">
            <span class="trace-tool tabular">SOURCE SYNC</span>
            <span class="trace-args">源码已实时同步至左栏（${esc(item.tool || 'edit')}）</span>
            <span class="trace-status ${gOk && pOk ? 'ok' : 'fail'}">${gOk && pOk ? 'SYNC' : 'GATE'}</span>
          </div>
        </div>
      `)
    } else if (item.type === 'thinking') {
      rows.push(`<div class="trace-thought">${esc(item.text)}</div>`)
    } else if (item.type === 'assistant_text' || item.type === 'session_end') {
      if (item.text || item.summary) {
        rows.push(`<div class="trace-summary">${esc(item.text || item.summary)}</div>`)
      }
    } else if (item.type === 'error') {
      rows.push(`<div class="trace-note fail">${esc(item.message)}</div>`)
    }
  }
  if (!rows.length) return ''
  return `
    <div class="live-trace-box">
      <div class="live-trace-head">
        ${running ? '<span class="spinner" aria-hidden="true"></span>' : '<span class="env-dot ok" aria-hidden="true"></span>'}
        <span>${running ? 'DSH 实时工具流（直播中）' : '最近一次 DSH 实时工具流'}</span>
        <span class="tabular trace-count">${rows.length} 步</span>
      </div>
      <div class="live-trace-list">${rows.slice(-14).join('')}</div>
    </div>
  `
}

function renderWatchBar(state, watchInfo) {
  if (!state?.linkedDir) return ''
  const meta = watchInfo?.studioMeta
  const metaText = meta
    ? `VTO R${meta.round ?? 0} · 台账 ${meta.ledgerTotal ?? 0}（未闭 ${meta.ledgerOpen ?? 0}）`
    : '等待外部 DSH 改动自动同步'
  return `
    <div class="watch-banner">
      <div class="watch-banner-top">
        <span class="live-dot-pulse pine" aria-hidden="true"></span>
        <strong>实时监听本地目录</strong>
        <button class="quiet-inline-btn" data-watch-sync type="button">立即同步</button>
      </div>
      <div class="watch-path tabular" title="${esc(state.linkedDir)}">${esc(state.linkedDir)}</div>
      <div class="gate-meta">${esc(metaText)}</div>
    </div>
  `
}

export function render(
  container,
  state,
  roundIndex,
  {
    onJumpLine,
    mode = 'dsh_live',
    busy = false,
    liveRunning = false,
    liveTrace = [],
    watchInfo = null,
    instruction = '',
    onInstructionChange,
    onRunFix,
    onSyncWatch,
    liveProgress = null,
  } = {}
) {
  if (!container) return
  const rounds = state?.rounds || []
  const round = rounds[roundIndex] || null
  const prevRound = roundIndex > 0 ? rounds[roundIndex - 1] : null

  if (!round) {
    container.innerHTML = `
      <div class="audit-flow">
        <div class="quiet-empty">
          <h3>等待建立 R0 基线</h3>
          点击右上角「编译原稿」，系统将提取溢出诊断、冻结引用与标签基线，并计算初始排版质量分。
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

  const watchHtml = renderWatchBar(state, watchInfo)
  const liveTraceHtml = renderLiveTrace(liveTrace, liveRunning)

  const progressHtml =
    !liveRunning && liveProgress && liveProgress.active
      ? `
        <div class="live-progress-box" role="status" aria-live="polite">
          <div class="live-progress-head">
            <span class="spinner" aria-hidden="true"></span>
            <strong>${esc(liveProgress.stage || '执行中…')}</strong>
            <span class="tabular live-progress-time">${Number(liveProgress.elapsedSec || 0).toFixed(1)}s</span>
          </div>
          ${liveProgress.detail ? `<div class="live-progress-detail">${esc(liveProgress.detail)}</div>` : ''}
        </div>
      `
      : ''

  const intentHtml =
    mode !== 'preset'
      ? `
        <div class="intent-bar">
          <input
            class="intent-input"
            type="text"
            maxlength="160"
            value="${esc(instruction)}"
            placeholder="可选：输入给 DSH 的实时排版目标（回车启动，留空自动修至满分）"
            aria-label="向 DSH 下达自定义排版指令"
            ${busy || liveRunning ? 'disabled' : ''}
          />
        </div>
      `
      : ''

  container.innerHTML = `
    <div class="audit-flow">
      ${watchHtml}
      ${progressHtml}
      <!-- 1. 质量分与诊断扣分 -->
      <section class="section-block">
        <div class="eyebrow">
          <span>QUALITY SCORE · R${round.round}</span>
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

      <!-- 2. 双道硬门禁（去卡片化元数据列） -->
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
            <div class="gate-meta">${blockedCount > 0 ? `本轮已拦停 ${blockedCount} 次伪修复` : '新增禁用写法 0 处'}</div>
          </div>
        </div>
      </section>

      <!-- 3. DSH 实时工具流与闭环实录 -->
      <section class="section-block">
        <div class="eyebrow">
          <span>LIVE AGENT &amp; DECISION LOG</span>
          <span class="tabular">${(round.events || []).length} 条记录</span>
        </div>
        ${intentHtml}
        ${liveTraceHtml}
        ${renderEvents(round.events, { mode })}
      </section>

      <!-- 4. 模板规范、静态 Lint 与 BibTeX 文献审计 -->
      ${renderAuditSection(round.audit)}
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

  const intentInput = container.querySelector('.intent-input')
  if (intentInput) {
    intentInput.addEventListener('input', () => {
      if (typeof onInstructionChange === 'function') onInstructionChange(intentInput.value)
    })
    intentInput.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && !busy && !liveRunning && typeof onRunFix === 'function') {
        ev.preventDefault()
        onRunFix()
      }
    })
  }

  const syncBtn = container.querySelector('[data-watch-sync]')
  if (syncBtn && typeof onSyncWatch === 'function') {
    syncBtn.addEventListener('click', () => onSyncWatch())
  }
}
