/**
 * 源码、Diff 与在线编辑面板：
 * - 支持在超宽屏左列或常规屏右侧标签页渲染，响应诊断行点击跳转；
 * - 支持轻量切换「编辑」态，现场修改 LaTeX 源码并触发 Guard/Policy 硬门禁校验与重编译。
 */

import { icons } from './icons.js?v=0.7.1'
import { exportTexUrl } from './api.js?v=0.7.1'

let subTab = 'source' // 'source' | 'diff' | 'edit'
let draftKey = ''
let draftTex = ''
let draftLabel = '手动修订'
let lastEditNotice = null // { type: 'blocked' | 'ok', text: string } | null

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

export function renderPlainDiff(diffText) {
  if (!diffText || !diffText.trim()) {
    return '<div class="quiet-empty"><h3>初始原稿</h3>当前版本尚无源码变更；在右侧「DSH 对话」中让 DSH 修改或手动编辑保存后，即可在此对比精确改动行。</div>'
  }
  const rows = diffText.split(/\r?\n/).map((line) => {
    let cls = ''
    if (line.startsWith('+++') || line.startsWith('---') || line.startsWith('@@')) cls = 'hunk'
    else if (line.startsWith('+')) cls = 'add'
    else if (line.startsWith('-')) cls = 'del'
    return `<div class="plain-diff-row ${cls}">${esc(line)}</div>`
  })
  return `<div class="plain-diff">${rows.join('')}</div>`
}

function renderDiffMarkup(diffText) {
  if (!diffText || !diffText.trim()) {
    return renderPlainDiff('')
  }
  if (window.Diff2Html && typeof window.Diff2Html.html === 'function') {
    try {
      return window.Diff2Html.html(diffText, {
        drawFileList: false,
        matching: 'lines',
        outputFormat: 'line-by-line',
      })
    } catch {
      /* graceful fallback */
    }
  }
  return renderPlainDiff(diffText)
}

function lineAnnotations(round) {
  const map = new Map()
  if (!round?.compile) return map
  for (const e of round.compile.errors || []) {
    if (e.line != null) map.set(e.line, { cls: 'err', note: '错误' })
  }
  for (const ov of round.compile.overfull || []) {
    if (ov.line != null && !map.has(ov.line)) {
      const pt = ov.amountPt != null ? `+${Number(ov.amountPt).toFixed(1)}pt` : '溢出'
      map.set(ov.line, { cls: 'warn', note: pt })
    }
  }
  return map
}

function renderSourceLines(tex, notes) {
  return String(tex || '')
    .split(/\r?\n/)
    .map((txt, idx) => {
      const no = idx + 1
      const hit = notes.get(no)
      return `
        <div class="code-line ${hit ? hit.cls : ''}" data-line="${no}">
          <span class="code-ln">${no}</span>
          <span class="code-txt">${esc(txt) || ' '}</span>
          ${hit ? `<span class="code-note ${hit.cls}">${esc(hit.note)}</span>` : ''}
        </div>
      `
    })
    .join('')
}

export function setSubTab(tab) {
  if (tab === 'diff' || tab === 'edit') subTab = tab
  else subTab = 'source'
}

export function setEditNotice(notice) {
  lastEditNotice = notice
}

export function resetDraft() {
  draftKey = ''
  draftTex = ''
  draftLabel = '手动修订'
  lastEditNotice = null
  if (subTab === 'edit') subTab = 'source'
}

export function highlightLine(container, lineNo) {
  if (!container || !Number.isFinite(lineNo) || lineNo <= 0) return
  const row = container.querySelector(`.code-line[data-line="${lineNo}"]`)
  if (!row) return
  row.scrollIntoView({ behavior: 'smooth', block: 'center' })
  row.classList.remove('flash')
  void row.offsetWidth
  row.classList.add('flash')
}

export function render(container, state, roundIndex, { busy = false, liveSource = null, onSubmitEdit, onSyncSwitch } = {}) {
  if (!container) return
  const rounds = state?.rounds || []
  const round = rounds[roundIndex] || null
  const latestRound = rounds.length > 0 ? rounds[rounds.length - 1] : null
  const isViewingLatest = rounds.length === 0 || roundIndex === rounds.length - 1
  const activeLive = isViewingLatest && liveSource ? liveSource : null
  const tex = activeLive ? activeLive.tex : (round ? round.tex : (state?.sourceTex || ''))
  const diffText = activeLive ? activeLive.diff : (round?.diff || '')
  const latestTex = latestRound ? latestRound.tex : (state?.sourceTex || '')
  const hasDiff = Boolean(diffText && diffText.trim())
  const notes = activeLive ? new Map() : lineAnnotations(round)

  const curKey = `${state?.sample || ''}:${rounds.length}`
  if (draftKey !== curKey) {
    draftKey = curKey
    draftTex = latestTex
    lastEditNotice = null
  }

  if (!round && subTab === 'diff') subTab = 'source'
  const canEdit = Boolean(state?.sample && (rounds.length > 0 || state?.source === 'project'))
  if (!canEdit && subTab === 'edit') subTab = 'source'

  const texHref = state?.sample
    ? exportTexUrl(state.sample, round ? round.round : null)
    : '#'

  let bodyHtml = ''
  if (subTab === 'edit') {
    const noticeHtml = lastEditNotice
      ? `<div class="edit-notice ${lastEditNotice.type === 'blocked' ? 'blocked' : 'ok'}">${esc(lastEditNotice.text)}</div>`
      : ''
    const baseHint = latestRound
      ? '按 Ctrl+S 直接保存并重新编译 PDF · 自动执行内容保全与反伪修复门禁'
      : '编辑后按 Ctrl+S 保存并编译生成 PDF'
    bodyHtml = `
      <div class="edit-shell">
        ${noticeHtml}
        <textarea class="source-editor" spellcheck="false" aria-label="编辑 LaTeX 源码" ${busy ? 'disabled' : ''}>${esc(draftTex)}</textarea>
        <div class="edit-foot">
          <div class="edit-hint">${esc(baseHint)}</div>
          <div class="edit-actions">
            <input class="edit-label-input" type="text" maxlength="24" value="${esc(draftLabel)}" placeholder="修订说明" aria-label="修订说明" ${busy ? 'disabled' : ''} />
            <button class="quiet-btn" data-edit-cancel type="button" ${busy ? 'disabled' : ''}>取消</button>
            <button class="ink-btn" data-edit-submit type="button" ${busy ? 'disabled' : ''}>${icons.check(12)}<span>校验并重编译</span></button>
          </div>
        </div>
      </div>
    `
  } else if (subTab === 'diff') {
    bodyHtml = `<div class="source-scroll"><div class="diff-wrap">${renderDiffMarkup(diffText)}</div></div>`
  } else {
    bodyHtml = `<div class="source-scroll">${renderSourceLines(tex, notes)}</div>`
  }

  const liveBadge = activeLive
    ? `<span class="live-sync-pill"><span class="live-dot-pulse" aria-hidden="true"></span><span>LIVE · ${esc(activeLive.tool || 'sync')}</span></span>`
    : ''

  container.innerHTML = `
    <div class="source-shell">
      <div class="source-subbar">
        <span class="source-filename" title="${esc(state?.entry || 'main.tex')}">${esc(state?.entry || 'main.tex')}${liveBadge}</span>
        <div class="sub-switch" role="tablist">
          <button class="sub-tab ${subTab === 'source' ? 'active' : ''}" data-subtab="source" type="button">源码</button>
          <button class="sub-tab ${subTab === 'diff' ? 'active' : ''}" data-subtab="diff" type="button" ${round || activeLive ? '' : 'disabled'}>Diff${hasDiff ? ' ·' : ''}</button>
          ${
            canEdit
              ? `<button class="sub-tab ${subTab === 'edit' ? 'active' : ''}" data-subtab="edit" type="button" ${busy ? 'disabled' : ''}>${icons.edit(11)}<span>编辑</span></button>`
              : ''
          }
          <a class="sub-icon-link" href="${esc(texHref)}" download title="下载当前 .tex 源码">${icons.download(12)}</a>
        </div>
      </div>
      ${bodyHtml}
    </div>
  `

  container.querySelectorAll('[data-subtab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (btn.disabled) return
      subTab = btn.dataset.subtab
      if (subTab === 'edit' && !draftTex) draftTex = latestTex
      if (typeof onSyncSwitch === 'function') onSyncSwitch()
      else render(container, state, roundIndex, { busy, onSubmitEdit, onSyncSwitch })
    })
  })

  if (subTab === 'edit') {
    const textarea = container.querySelector('.source-editor')
    const labelInput = container.querySelector('.edit-label-input')
    if (textarea) {
      textarea.addEventListener('input', () => {
        draftTex = textarea.value
      })
      textarea.addEventListener('keydown', (ev) => {
        if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') {
          ev.preventDefault()
          if (!busy && typeof onSubmitEdit === 'function') {
            onSubmitEdit(textarea.value, draftLabel || '手动修订')
          }
        }
      })
    }
    if (labelInput) {
      labelInput.addEventListener('input', () => {
        draftLabel = labelInput.value
      })
    }
    const cancelBtn = container.querySelector('[data-edit-cancel]')
    if (cancelBtn) {
      cancelBtn.addEventListener('click', () => {
        draftTex = latestTex
        lastEditNotice = null
        subTab = 'source'
        if (typeof onSyncSwitch === 'function') onSyncSwitch()
        else render(container, state, roundIndex, { busy, onSubmitEdit, onSyncSwitch })
      })
    }
    const submitBtn = container.querySelector('[data-edit-submit]')
    if (submitBtn) {
      submitBtn.addEventListener('click', () => {
        if (typeof onSubmitEdit === 'function') {
          onSubmitEdit(draftTex, draftLabel || '手动修订')
        }
      })
    }
  }
}
