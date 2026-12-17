/**
 * 主控调度（瑞士学术校样台）：
 * - 单一主行动按钮语义动态切换（未编译→「编译原稿」，预设样例→「修一轮」，导入工程→「编辑源码」）
 * - 支持上传本地 .tex/.zip 模板包、内置可编译模板新建、源码在线编辑与硬门禁拦截
 * - 自适应双区（<1480px）与三段式无框网格（>=1480px）
 */

import * as api from './api.js'
import * as editor from './editor.js'
import * as viewer from './viewer.js'
import * as panel from './panel.js'
import { icons } from './icons.js'

const $ = (sel) => document.querySelector(sel)

const appState = {
  samples: [],
  sample: 'wide_table',
  state: null,
  roundIndex: 0,
  inspectorTab: 'audit', // 'audit' | 'source'
  busy: false,
  dshAvailable: false,
  instruction: '',
  liveProgress: null,
  progressTimer: null,
  starters: [],
  selectedStarter: 'ctexart_cn',
  pendingFile: null,
}

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

function showError(msg) {
  $('#errorText').textContent = msg
  $('#errorBanner').classList.remove('hidden')
}

function clearError() {
  $('#errorBanner').classList.add('hidden')
}

function showDialogError(msg) {
  const el = $('#importError')
  if (!msg) {
    el.classList.add('hidden')
    el.textContent = ''
    return
  }
  el.textContent = msg
  el.classList.remove('hidden')
}

function setBusy(flag, text = '') {
  appState.busy = flag
  const notice = $('#statusNotice')
  notice.innerHTML = flag
    ? `<span class="spinner" aria-hidden="true"></span><span>${esc(text)}</span>`
    : esc(text)
  updateControls()
}

function wireDialogLightDismiss(dialog) {
  if ('closedBy' in HTMLDialogElement.prototype) return
  dialog.addEventListener('click', (ev) => {
    if (ev.target !== dialog) return
    const rect = dialog.getBoundingClientRect()
    const inside =
      rect.top <= ev.clientY &&
      ev.clientY <= rect.top + rect.height &&
      rect.left <= ev.clientX &&
      ev.clientX <= rect.left + rect.width
    if (!inside) dialog.close()
  })
}

function updateControls() {
  const state = appState.state
  const rounds = state?.rounds || []
  const hasRounds = rounds.length > 0
  const hasPresets = Boolean(state?.hasPresets)
  const isCustomProject = state?.source === 'project'
  const modeSel = $('#modeSelect')
  const presetOpt = modeSel.querySelector('option[value="preset"]')

  if (presetOpt) {
    presetOpt.disabled = !hasPresets
    presetOpt.textContent = hasPresets ? '离线预设演示' : '离线预设（仅内置样例）'
  }
  if (!hasPresets && modeSel.value === 'preset') {
    modeSel.value = 'dsh'
  }
  const mode = modeSel.value

  const primary = $('#btnPrimary')
  const secondary = $('#btnSecondary')
  const rollback = $('#btnRollback')
  const delBtn = $('#btnDeleteProject')

  if (!hasRounds) {
    primary.innerHTML = `${icons.play(12)}<span>编译原稿</span>`
    primary.dataset.action = 'compile'
    secondary.classList.add('hidden')
  } else {
    const ctaText = mode === 'dsh' ? 'DSH 修一轮' : (mode === 'llm' ? '模型修一轮' : '预设修一轮')
    primary.innerHTML = `${icons.step(13)}<span>${ctaText}</span>`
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

  delBtn.classList.toggle('hidden', !isCustomProject)
  modeSel.classList.remove('hidden')
  $('#modeSep').classList.remove('hidden')

  primary.disabled = appState.busy
  secondary.disabled = appState.busy
  rollback.disabled = appState.busy || !canRollback
  delBtn.disabled = appState.busy
  $('#btnImport').disabled = appState.busy
  $('#sampleSelect').disabled = appState.busy
  modeSel.disabled = appState.busy
}

function startProgressPolling(sample) {
  stopProgressPolling()
  appState.liveProgress = { active: true, stage: '已提交任务', detail: '等待后端响应…', elapsedSec: 0 }
  renderAuditOnly()
  const poll = async () => {
    try {
      const snap = await api.getProgress(sample)
      if (!appState.busy) return
      if (snap && snap.active) {
        appState.liveProgress = snap
        const txt = `${snap.stage} · ${snap.elapsedSec}s`
        $('#statusNotice').innerHTML = `<span class="spinner" aria-hidden="true"></span><span>${esc(txt)}</span>`
        renderAuditOnly()
      }
    } catch {
      /* ignore transient poll error */
    }
  }
  appState.progressTimer = window.setInterval(poll, 700)
}

function stopProgressPolling() {
  if (appState.progressTimer !== null) {
    window.clearInterval(appState.progressTimer)
    appState.progressTimer = null
  }
  appState.liveProgress = null
}

function renderAuditOnly() {
  panel.render($('#auditPane'), appState.state, appState.roundIndex, {
    onJumpLine: jumpToSourceLine,
    mode: $('#modeSelect').value,
    busy: appState.busy,
    instruction: appState.instruction,
    onInstructionChange: (val) => { appState.instruction = val },
    onRunFix: runFix,
    liveProgress: appState.liveProgress,
  })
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

function renderSampleSelect() {
  const sel = $('#sampleSelect')
  const demos = appState.samples.filter((s) => s.source !== 'project')
  const projects = appState.samples.filter((s) => s.source === 'project')

  const renderOpts = (list) =>
    list.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')

  if (projects.length > 0) {
    sel.innerHTML = `
      <optgroup label="内置演示样例">${renderOpts(demos)}</optgroup>
      <optgroup label="导入与新建工程">${renderOpts(projects)}</optgroup>
    `
  } else {
    sel.innerHTML = renderOpts(demos)
  }
  sel.value = appState.sample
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

function openSourceEditor() {
  editor.setSubTab('edit')
  const wide = window.matchMedia('(min-width: 1480px)').matches
  if (!wide) setInspectorTab('source')
  renderEditors()
  const host = wide ? $('#sourcePane') : $('#sourcePaneInline')
  const textarea = host.querySelector('.source-editor')
  if (textarea) textarea.focus()
}

function jumpToSourceLine(lineNo) {
  editor.setSubTab('source')
  const wide = window.matchMedia('(min-width: 1480px)').matches
  if (wide) {
    renderEditors()
    editor.highlightLine($('#sourcePane'), lineNo)
  } else {
    setInspectorTab('source')
    renderEditors()
    editor.highlightLine($('#sourcePaneInline'), lineNo)
  }
}

function renderEditors() {
  const opts = {
    busy: appState.busy,
    onSubmitEdit: runEdit,
    onSyncSwitch: renderEditors,
  }
  editor.render($('#sourcePane'), appState.state, appState.roundIndex, opts)
  editor.render($('#sourcePaneInline'), appState.state, appState.roundIndex, opts)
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
  renderAuditOnly()
  renderEditors()
  updateControls()
}

async function refreshSampleList(selectId = null) {
  appState.samples = await api.getSamples()
  if (selectId && appState.samples.some((s) => s.id === selectId)) {
    appState.sample = selectId
  } else if (!appState.samples.some((s) => s.id === appState.sample)) {
    appState.sample = appState.samples[0]?.id || 'wide_table'
  }
  renderSampleSelect()
}

async function runCompile() {
  clearError()
  setBusy(true, 'MiKTeX 编译与体检中…')
  startProgressPolling(appState.sample)
  try {
    const data = await api.compileSample(appState.sample)
    stopProgressPolling()
    appState.state = data
    appState.roundIndex = 0
    editor.resetDraft()
    setInspectorTab('audit')
    setBusy(false, 'R0 已就绪')
    renderAll()
  } catch (err) {
    stopProgressPolling()
    setBusy(false, '')
    showError(err.message)
    renderAuditOnly()
  }
}

async function runFix() {
  clearError()
  const mode = $('#modeSelect').value
  const label = mode === 'dsh' ? '启动本机 DSH 实时修版…' : (mode === 'llm' ? '模型提案与门禁校验中…' : '门禁校验与重编译中…')
  setBusy(true, label)
  startProgressPolling(appState.sample)
  try {
    const instr = mode === 'preset' ? '' : appState.instruction.trim()
    const data = await api.fixSample(appState.sample, mode, instr)
    stopProgressPolling()
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    if (instr) appState.instruction = ''
    editor.resetDraft()
    setInspectorTab('audit')
    const latest = data.rounds?.[appState.roundIndex]
    const blocked = (latest?.events || []).filter((e) => e.type === 'blocked').length
    setBusy(false, blocked > 0 ? `已拦停 ${blocked} 次违规` : `已生成 R${latest?.round ?? 0}`)
    renderAll()
  } catch (err) {
    stopProgressPolling()
    setBusy(false, '')
    showError(err.message)
    renderAuditOnly()
  }
}

async function runEdit(tex, label) {
  clearError()
  setBusy(true, '门禁校验与重编译中…')
  try {
    const data = await api.editSample(appState.sample, tex, label)
    const outcome = data.editOutcome || {}
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    if (outcome.blocked) {
      editor.setEditNotice({
        type: 'blocked',
        text: outcome.message || '安全门禁拦截了本次修改，请在诊断栏查看拦截明细。',
      })
      setInspectorTab('audit')
      setBusy(false, '已拦截违规编辑')
    } else {
      editor.resetDraft()
      editor.setSubTab('source')
      setInspectorTab('audit')
      setBusy(false, outcome.unchanged ? '源码无变动' : `已生成 R${appState.roundIndex}`)
    }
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
    editor.resetDraft()
    setBusy(false, `已回滚至 R${target}`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runDeleteCurrentProject() {
  if (!appState.state || appState.state.source !== 'project') return
  const targetId = appState.sample
  const targetName = appState.state.name || targetId
  clearError()
  setBusy(true, `删除「${targetName}」…`)
  try {
    await api.deleteProject(targetId)
    await refreshSampleList('wide_table')
    await loadState(appState.sample)
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function loadState(sample) {
  clearError()
  editor.resetDraft()
  setBusy(true, '读取工程…')
  try {
    const data = await api.getState(sample)
    appState.sample = data.sample || sample
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    renderSampleSelect()
    setBusy(false, '')
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

function setImportTab(tab) {
  showDialogError('')
  const target = tab === 'starter' ? 'starter' : 'upload'
  document.querySelectorAll('[data-import-tab]').forEach((btn) => {
    const active = btn.dataset.importTab === target
    btn.classList.toggle('active', active)
    btn.setAttribute('aria-selected', String(active))
  })
  document.querySelectorAll('[data-import-panel]').forEach((panelEl) => {
    panelEl.classList.toggle('hidden', panelEl.dataset.importPanel !== target)
  })
}

function renderStarterList() {
  const host = $('#starterList')
  if (!appState.starters.length) {
    host.innerHTML = '<div class="gate-meta">暂无可用模板。</div>'
    return
  }
  host.innerHTML = appState.starters
    .map((tpl) => {
      const selected = tpl.id === appState.selectedStarter
      const tags = (tpl.tags || []).map((t) => `<span class="starter-tag">${esc(t)}</span>`).join('')
      return `
        <button class="starter-row ${selected ? 'active' : ''}" type="button" data-starter-id="${esc(tpl.id)}">
          <div class="starter-row-head">
            <span class="starter-name">${esc(tpl.name)}</span>
            <span class="starter-tags">${tags}</span>
          </div>
          <div class="starter-summary">${esc(tpl.summary)}</div>
        </button>
      `
    })
    .join('')

  host.querySelectorAll('[data-starter-id]').forEach((btn) => {
    btn.addEventListener('click', () => {
      appState.selectedStarter = btn.dataset.starterId
      renderStarterList()
    })
  })
}

async function openImportDialog(defaultTab = 'upload') {
  showDialogError('')
  setImportTab(defaultTab)
  $('#importDialog').showModal()
  if (!appState.starters.length) {
    try {
      const res = await api.getTemplates()
      appState.starters = res.starters || []
      if (appState.starters.length) {
        appState.selectedStarter = appState.starters[0].id
      }
      renderStarterList()
    } catch (err) {
      showDialogError('加载内置模板失败：' + err.message)
    }
  } else {
    renderStarterList()
  }
}

function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const str = String(reader.result || '')
      const idx = str.indexOf(',')
      resolve(idx >= 0 ? str.slice(idx + 1) : str)
    }
    reader.onerror = () => reject(new Error('读取本地文件失败。'))
    reader.readAsDataURL(file)
  })
}

function setPendingUploadFile(file) {
  appState.pendingFile = file || null
  const label = $('#uploadFileName')
  if (file) {
    const kb = Math.max(1, Math.round(file.size / 1024))
    label.textContent = `${file.name}（${kb} KB）`
    $('#uploadDropzone').classList.add('has-file')
  } else {
    label.textContent = '拖拽或选择本地 .tex 源码 / .zip 模板压缩包'
    $('#uploadDropzone').classList.remove('has-file')
  }
}

async function handleUploadSubmit(ev) {
  ev.preventDefault()
  showDialogError('')
  const file = appState.pendingFile || $('#uploadFileInput').files?.[0]
  if (!file) {
    showDialogError('请先选择一个本地 .tex 文件或 .zip 模板压缩包。')
    return
  }
  const name = $('#uploadProjectName').value.trim()
  const autoCompile = $('#uploadAutoCompile').checked
  const submitBtn = $('#uploadSubmit')
  submitBtn.disabled = true
  submitBtn.textContent = autoCompile ? '导入并编译中…' : '导入中…'
  try {
    const contentBase64 = await readFileAsBase64(file)
    const data = await api.importProject({
      name,
      filename: file.name,
      contentBase64,
      autoCompile,
    })
    $('#importDialog').close()
    setPendingUploadFile(null)
    $('#uploadFileInput').value = ''
    $('#uploadProjectName').value = ''
    await refreshSampleList(data.sample)
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    editor.resetDraft()
    setInspectorTab('audit')
    setBusy(false, autoCompile ? '已导入并建立 R0' : '已导入工程')
    renderAll()
  } catch (err) {
    showDialogError(err.message)
  } finally {
    submitBtn.disabled = false
    submitBtn.textContent = '导入并编译'
  }
}

async function handleStarterSubmit(ev) {
  ev.preventDefault()
  showDialogError('')
  const submitBtn = $('#starterSubmit')
  submitBtn.disabled = true
  submitBtn.textContent = '创建并编译中…'
  try {
    const data = await api.createFromTemplate({
      templateId: appState.selectedStarter,
      title: $('#starterTitle').value.trim(),
      author: $('#starterAuthor').value.trim(),
      autoCompile: true,
    })
    $('#importDialog').close()
    $('#starterTitle').value = ''
    $('#starterAuthor').value = ''
    await refreshSampleList(data.sample)
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    editor.resetDraft()
    setInspectorTab('audit')
    setBusy(false, '模板已编译就绪')
    renderAll()
  } catch (err) {
    showDialogError(err.message)
  } finally {
    submitBtn.disabled = false
    submitBtn.textContent = '创建并编译'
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
    appState.dshAvailable = Boolean(doc.dsh?.available)
    dot.className = 'env-dot ' + (doc.ok ? 'ok' : 'warn')
    const tplCount = (doc.templates || []).length
    label.textContent = doc.ok
      ? (appState.dshAvailable ? `DSH + MiKTeX · ${tplCount} 模板` : `MiKTeX · ${tplCount} 模板`)
      : '环境未就绪'

    if (openModal) {
      const stdSet = new Set(['article', 'report', 'book', 'ctexart', 'ctexrep', 'ctexbook'])
      const venueTpls = (doc.templates || []).filter((id) => !stdSet.has(id))
      const stdTpls = (doc.templates || []).filter((id) => stdSet.has(id))
      const lmk = doc.latex?.latexmk
      const engines = Object.keys(doc.latex?.engines || {}).filter((k) => doc.latex.engines[k])
      const dshText = doc.dsh?.available
        ? `dsh ${doc.dsh.version || ''} · profile=${doc.dsh.profile} · 已联通`
        : `未联通（${doc.dsh?.reason || '未检测到 dsh'}）`
      body.innerHTML = `
        <table class="swiss-table">
          <tbody>
            <tr><th>DeepSeek Harness</th><td>${esc(dshText)}</td></tr>
            <tr><th>TeX 发行版</th><td>${esc(doc.latex?.version || 'MiKTeX')}</td></tr>
            <tr><th>可用编译引擎</th><td>${esc(engines.join(' / ') || 'pdflatex')}</td></tr>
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
  $('#importClose').innerHTML = icons.close(14)
  $('#btnImport').innerHTML = `${icons.plus(12)}<span>导入</span>`
  $('#btnDeleteProject').innerHTML = icons.trash(13)
  $('#uploadIcon').innerHTML = icons.upload(18)

  $('#errorClose').addEventListener('click', clearError)

  const doctorDialog = $('#doctorDialog')
  $('#doctorClose').addEventListener('click', () => doctorDialog.close())
  wireDialogLightDismiss(doctorDialog)

  const importDialog = $('#importDialog')
  $('#importClose').addEventListener('click', () => importDialog.close())
  $('#uploadCancel').addEventListener('click', () => importDialog.close())
  $('#starterCancel').addEventListener('click', () => importDialog.close())
  wireDialogLightDismiss(importDialog)

  document.querySelectorAll('[data-import-tab]').forEach((btn) => {
    btn.addEventListener('click', () => setImportTab(btn.dataset.importTab))
  })

  const fileInput = $('#uploadFileInput')
  const dropzone = $('#uploadDropzone')
  fileInput.addEventListener('change', () => setPendingUploadFile(fileInput.files?.[0] || null))
  dropzone.addEventListener('dragover', (ev) => {
    ev.preventDefault()
    dropzone.classList.add('dragover')
  })
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'))
  dropzone.addEventListener('drop', (ev) => {
    ev.preventDefault()
    dropzone.classList.remove('dragover')
    const f = ev.dataTransfer?.files?.[0]
    if (f) setPendingUploadFile(f)
  })

  $('#uploadForm').addEventListener('submit', handleUploadSubmit)
  $('#starterForm').addEventListener('submit', handleStarterSubmit)

  $('#btnImport').addEventListener('click', () => openImportDialog('upload'))
  $('#btnDeleteProject').addEventListener('click', runDeleteCurrentProject)
  $('#btnDoctor').addEventListener('click', () => refreshDoctor(true))
  $('#btnPrimary').addEventListener('click', () => {
    const act = $('#btnPrimary').dataset.action
    if (act === 'fix') runFix()
    else if (act === 'edit') openSourceEditor()
    else runCompile()
  })
  $('#btnSecondary').addEventListener('click', runCompile)
  $('#btnRollback').addEventListener('click', runRollback)
  $('#modeSelect').addEventListener('change', () => {
    updateControls()
    renderAuditOnly()
  })

  document.querySelectorAll('[data-insp-tab]').forEach((btn) => {
    btn.addEventListener('click', () => setInspectorTab(btn.dataset.inspTab))
  })

  $('#sampleSelect').addEventListener('change', (ev) => loadState(ev.target.value))

  try {
    await refreshSampleList('wide_table')
    await loadState(appState.sample)
  } catch (err) {
    showError(err.message)
  }

  refreshDoctor(false)
}

boot()
