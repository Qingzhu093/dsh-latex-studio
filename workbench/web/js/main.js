/**
 * 主控调度（瑞士学术校样台）：
 * - 单一主行动按钮语义动态切换（未编译→「编译原稿」，已有 R0→「修一轮」，重编退居次要文字操作）
 * - 自适应双区（<1480px）与三段式无框网格（>=1480px）
 * - 原生 <dialog closedby="any"> 与非支持浏览器的外点回退
 */

import * as api from './api.js'
import * as editor from './editor.js'
import * as viewer from './viewer.js'
import * as panel from './panel.js'
import { icons } from './icons.js'

const $ = (sel) => document.querySelector(sel)

const appState = {
  sample: 'wide_table',
  state: null,
  roundIndex: 0,
  inspectorTab: 'audit', // 'audit' | 'source'
  busy: false,
}

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
}

function showError(msg) {
  $('#errorText').textContent = msg
  $('#errorBanner').classList.remove('hidden')
}

function clearError() {
  $('#errorBanner').classList.add('hidden')
}

function setBusy(flag, text = '') {
  appState.busy = flag
  const notice = $('#statusNotice')
  notice.innerHTML = flag
    ? `<span class="spinner" aria-hidden="true"></span><span>${esc(text)}</span>`
    : esc(text)
  updateControls()
}

function updateControls() {
  const rounds = appState.state?.rounds || []
  const hasRounds = rounds.length > 0
  const primary = $('#btnPrimary')
  const secondary = $('#btnSecondary')
  const rollback = $('#btnRollback')

  if (!hasRounds) {
    primary.innerHTML = `${icons.play(12)}<span>编译原稿</span>`
    primary.dataset.action = 'compile'
    secondary.classList.add('hidden')
  } else {
    primary.innerHTML = `${icons.step(13)}<span>修一轮</span>`
    primary.dataset.action = 'fix'
    secondary.innerHTML = `${icons.refresh(12)}<span>重编</span>`
    secondary.classList.remove('hidden')
  }

  const canRollback = hasRounds && appState.roundIndex < rounds.length - 1
  if (canRollback) {
    rollback.innerHTML = `${icons.undo(12)}<span>回滚至 R${appState.roundIndex}</span>`
    rollback.classList.remove('hidden')
  } else {
    rollback.classList.add('hidden')
  }

  primary.disabled = appState.busy
  secondary.disabled = appState.busy
  rollback.disabled = appState.busy || !canRollback
  $('#sampleSelect').disabled = appState.busy
  $('#modeSelect').disabled = appState.busy
}

function setInspectorTab(tab) {
  appState.inspectorTab = tab === 'source' ? 'source' : 'audit'
  $('#deskStage').dataset.inspectorTab = appState.inspectorTab
  document.querySelectorAll('[data-insp-tab]').forEach((btn) => {
    const active = btn.dataset.inspTab === appState.inspectorTab
    btn.classList.toggle('active', active)
    btn.setAttribute('aria-selected', String(active))
  })
  $('#auditPane').classList.toggle('hidden', appState.inspectorTab !== 'audit')
  $('#sourcePaneInline').classList.toggle('hidden', appState.inspectorTab !== 'source')
}

function renderRoundStepper() {
  const host = $('#roundTabs')
  const rounds = appState.state?.rounds || []
  if (rounds.length === 0) {
    host.innerHTML = '<span class="step-empty">未建立基线</span>'
    return
  }

  host.innerHTML = rounds
    .map((r, idx) => {
      const blocked = (r.events || []).some((e) => e.type === 'blocked')
      const sep = idx > 0 ? '<span class="step-arrow" aria-hidden="true">/</span>' : ''
      const dot = blocked ? '<span class="step-dot-blocked" title="本轮曾触发安全门禁拦截"></span>' : ''
      return `
        ${sep}
        <button class="step-btn ${idx === appState.roundIndex ? 'active' : ''}" data-round="${idx}" type="button">
          <span>R${r.round}</span>
          <span class="step-score">${r.score?.total ?? 0}</span>
          ${dot}
        </button>
      `
    })
    .join('')

  host.querySelectorAll('[data-round]').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.roundIndex = Number(btn.dataset.round) || 0
      renderAll()
    })
  })
}

function jumpToSourceLine(lineNo) {
  editor.setSubTab('source')
  const wide = window.matchMedia('(min-width: 1480px)').matches
  if (wide) {
    editor.render($('#sourcePane'), appState.state, appState.roundIndex)
    editor.highlightLine($('#sourcePane'), lineNo)
  } else {
    setInspectorTab('source')
    editor.render($('#sourcePaneInline'), appState.state, appState.roundIndex)
    editor.highlightLine($('#sourcePaneInline'), lineNo)
  }
}

function renderAll() {
  const rounds = appState.state?.rounds || []
  if (rounds.length > 0 && appState.roundIndex >= rounds.length) {
    appState.roundIndex = rounds.length - 1
  }
  if (appState.roundIndex < 0) appState.roundIndex = 0

  const round = rounds[appState.roundIndex] || null
  const diagCount = (round?.compile?.errors?.length || 0) + (round?.compile?.overfull?.length || 0)
  const blockedCount = (round?.events || []).filter((e) => e.type === 'blocked').length

  const auditMeta = $('#tabAuditCount')
  auditMeta.textContent = blockedCount > 0 ? `拦 ${blockedCount}` : (round ? `${round.score?.total ?? 0}` : '')
  auditMeta.classList.toggle('alert', blockedCount > 0)

  const srcMeta = $('#tabSourceCount')
  srcMeta.textContent = diagCount > 0 ? `${diagCount}` : (round?.diff ? 'Diff' : '')
  srcMeta.classList.toggle('alert', diagCount > 0)

  renderRoundStepper()
  viewer.render($('#proofPane'), appState.state, appState.roundIndex)
  panel.render($('#auditPane'), appState.state, appState.roundIndex, { onJumpLine: jumpToSourceLine })
  editor.render($('#sourcePane'), appState.state, appState.roundIndex)
  editor.render($('#sourcePaneInline'), appState.state, appState.roundIndex)
  updateControls()
}

async function runCompile() {
  clearError()
  setBusy(true, 'MiKTeX 编译与渲染中…')
  try {
    const data = await api.compileSample(appState.sample)
    appState.state = data
    appState.roundIndex = 0
    setInspectorTab('audit')
    setBusy(false, `R0 已就绪`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runFix() {
  clearError()
  const mode = $('#modeSelect').value
  setBusy(true, mode === 'llm' ? '模型提案与门禁校验中…' : '门禁校验与重编译中…')
  try {
    const data = await api.fixSample(appState.sample, mode)
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    setInspectorTab('audit')
    const latest = data.rounds?.[appState.roundIndex]
    const blocked = (latest?.events || []).filter((e) => e.type === 'blocked').length
    setBusy(false, blocked > 0 ? `已拦停 ${blocked} 次违规` : `已生成 R${latest?.round ?? 0}`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runRollback() {
  clearError()
  const target = appState.roundIndex
  setBusy(true, `回滚至 R${target}…`)
  try {
    const data = await api.rollbackSample(appState.sample, target)
    appState.state = data
    appState.roundIndex = data.currentRound
    setBusy(false, `已回滚至 R${target}`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function loadState(sample) {
  clearError()
  setBusy(true, '读取状态…')
  try {
    const data = await api.getState(sample)
    appState.sample = data.sample || sample
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    setBusy(false, '')
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function refreshDoctor(openModal = false) {
  const dot = $('#doctorDot')
  const label = $('#doctorLabel')
  const dialog = $('#doctorDialog')
  const body = $('#doctorBody')
  if (openModal) {
    body.textContent = '正在探测本机编译环境…'
    dialog.showModal()
  }
  try {
    const doc = await api.getDoctor()
    dot.className = 'env-dot ' + (doc.ok ? 'ok' : 'warn')
    const tplCount = (doc.templates || []).length
    label.textContent = doc.ok ? `MiKTeX · ${tplCount} 模板` : '环境未就绪'

    if (openModal) {
      const stdSet = new Set(['article', 'report', 'book', 'ctexart', 'ctexrep', 'ctexbook'])
      const venueTpls = (doc.templates || []).filter((id) => !stdSet.has(id))
      const stdTpls = (doc.templates || []).filter((id) => stdSet.has(id))
      const lmk = doc.latex?.latexmk
      body.innerHTML = `
        <table class="swiss-table">
          <tbody>
            <tr><th>TeX 发行版</th><td>${esc(doc.latex?.version || 'MiKTeX')}</td></tr>
            <tr><th>编译驱动</th><td>${lmk?.usable ? esc(lmk.version) : '内置多趟收敛驱动'}</td></tr>
            <tr><th>本地页图渲染</th><td>${doc.poppler?.pdftoppm ? 'Poppler (pdftoppm) · 零外部上传' : 'MiKTeX Ghostscript'}</td></tr>
            <tr><th>桥接运行时</th><td>Node ${esc(doc.node?.version || '')} · 零运行时依赖</td></tr>
          </tbody>
        </table>
        <div class="tpl-columns">
          <div>
            <div class="eyebrow"><span>会议与期刊模板（${venueTpls.length}）</span></div>
            <div class="tpl-list">${venueTpls.map((id) => `<span>${esc(id)}</span>`).join('')}</div>
          </div>
          <div>
            <div class="eyebrow"><span>标准文档类兜底（${stdTpls.length}）</span></div>
            <div class="tpl-list std">${stdTpls.map((id) => `<span>${esc(id)}</span>`).join('')}</div>
          </div>
        </div>
      `
    }
  } catch (err) {
    dot.className = 'env-dot warn'
    label.textContent = '体检异常'
    if (openModal) body.textContent = '体检失败：' + err.message
  }
}

async function boot() {
  $('#errorClose').innerHTML = icons.close(14)
  $('#doctorClose').innerHTML = icons.close(14)

  $('#errorClose').addEventListener('click', clearError)
  const doctorDialog = $('#doctorDialog')
  $('#doctorClose').addEventListener('click', () => doctorDialog.close())

  // Fallback for browsers without native <dialog closedby="any"> support (e.g., Safari)
  if (!('closedBy' in HTMLDialogElement.prototype)) {
    doctorDialog.addEventListener('click', (ev) => {
      if (ev.target !== doctorDialog) return
      const rect = doctorDialog.getBoundingClientRect()
      const inside =
        rect.top <= ev.clientY &&
        ev.clientY <= rect.top + rect.height &&
        rect.left <= ev.clientX &&
        ev.clientX <= rect.left + rect.width
      if (!inside) doctorDialog.close()
    })
  }

  $('#btnDoctor').addEventListener('click', () => refreshDoctor(true))
  $('#btnPrimary').addEventListener('click', () => {
    if ($('#btnPrimary').dataset.action === 'fix') runFix()
    else runCompile()
  })
  $('#btnSecondary').addEventListener('click', runCompile)
  $('#btnRollback').addEventListener('click', runRollback)

  document.querySelectorAll('[data-insp-tab]').forEach((btn) => {
    btn.addEventListener('click', () => setInspectorTab(btn.dataset.inspTab))
  })

  $('#sampleSelect').addEventListener('change', (ev) => loadState(ev.target.value))

  try {
    const samples = await api.getSamples()
    $('#sampleSelect').innerHTML = samples
      .map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`)
      .join('')
    appState.sample = samples[0]?.id || 'wide_table'
    await loadState(appState.sample)
  } catch (err) {
    showError(err.message)
  }

  refreshDoctor(false)
}

boot()
