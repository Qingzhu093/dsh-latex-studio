/**
 * 主控调度（VSCode LaTeX Workshop + 原生 DSH 多轮对话工作台）：
 * - 左栏：LaTeX 源码浏览 / 在线编辑（Ctrl+S 编译）/ Diff；
 * - 中栏：实时 PDF 预览、原稿卷帘对比、历史版本快照与 PDF 导出；
 * - 右栏：彻底分离「DSH 对话」（原生 --session-id 多轮续聊）与「诊断与门禁」。
 */

import * as api from './api.js?v=0.7.1'
import * as editor from './editor.js?v=0.7.1'
import * as viewer from './viewer.js?v=0.7.1'
import * as panel from './panel.js?v=0.7.1'
import * as chatView from './chat.js?v=0.7.1'
import { icons } from './icons.js?v=0.7.1'

const $ = (sel) => document.querySelector(sel)

const appState = {
  samples: [],
  sample: 'wide_table',
  state: null,
  roundIndex: 0,
  inspectorTab: 'chat', // 'chat' | 'audit' | 'source'
  busy: false,
  chat: null,
  chatRunning: false,
  activeTrace: [],
  activeText: '',
  liveSource: null,
  chatES: null,
  watchES: null,
  watchInfo: null,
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

function setStatus(spinning, text = '') {
  const notice = $('#statusNotice')
  notice.innerHTML = spinning
    ? `<span class="spinner" aria-hidden="true"></span><span>${esc(text)}</span>`
    : esc(text)
}

function setBusy(flag, text = '') {
  appState.busy = flag
  setStatus(flag, text)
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
  const isCustomProject = state?.source === 'project' || state?.source === 'linked'
  const compileBtn = $('#btnCompile')
  const delBtn = $('#btnDeleteProject')
  const locked = appState.busy || appState.chatRunning

  compileBtn.innerHTML = `${icons.play(11)}<span>编译 PDF</span>`
  compileBtn.disabled = locked

  delBtn.classList.toggle('hidden', !isCustomProject)
  delBtn.title = state?.source === 'linked' ? '断开本地目录连接（不删除原文件）' : '删除当前工程'
  delBtn.disabled = locked
  $('#btnImport').disabled = locked
  $('#sampleSelect').disabled = locked
}

function setInspectorTab(tab) {
  const allowed = tab === 'audit' || tab === 'source' ? tab : 'chat'
  appState.inspectorTab = allowed
  $('#deskStage').dataset.inspectorTab = allowed
  document.querySelectorAll('[data-insp-tab]').forEach((btn) => {
    const active = btn.dataset.inspTab === allowed
    btn.classList.toggle('active', active)
    btn.setAttribute('aria-selected', String(active))
  })
  $('#chatPane').classList.toggle('hidden', allowed !== 'chat')
  $('#auditPane').classList.toggle('hidden', allowed !== 'audit')
  $('#sourcePaneInline').classList.toggle('hidden', allowed !== 'source')
}

function renderSampleSelect() {
  const sel = $('#sampleSelect')
  const demos = appState.samples.filter((s) => s.source !== 'project' && s.source !== 'linked')
  const projects = appState.samples.filter((s) => s.source === 'project' || s.source === 'linked')
  const renderOpts = (list) =>
    list.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join('')

  if (projects.length > 0) {
    sel.innerHTML = `
      <optgroup label="示例工程">${renderOpts(demos)}</optgroup>
      <optgroup label="我的工程与本地目录">${renderOpts(projects)}</optgroup>
    `
  } else {
    sel.innerHTML = renderOpts(demos)
  }
  sel.value = appState.sample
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
    busy: appState.busy || appState.chatRunning,
    liveSource: appState.liveSource,
    onSubmitEdit: runEdit,
    onSyncSwitch: renderEditors,
  }
  editor.render($('#sourcePane'), appState.state, appState.roundIndex, opts)
  editor.render($('#sourcePaneInline'), appState.state, appState.roundIndex, opts)
}

function renderChatOnly() {
  chatView.render($('#chatPane'), {
    chat: appState.chat,
    running: appState.chatRunning,
    activeTrace: appState.activeTrace,
    activeText: appState.activeText,
    watchInfo: appState.watchInfo,
    linkedDir: appState.state?.linkedDir || null,
    busy: appState.busy,
    onSend: runChatSend,
    onStop: runChatStop,
    onReset: runChatReset,
    onSyncWatch: runSyncWatchDir,
  })
}

function renderAuditOnly() {
  panel.render($('#auditPane'), appState.state, appState.roundIndex, {
    onJumpLine: jumpToSourceLine,
    onPresetStep: runPresetStep,
    busy: appState.busy || appState.chatRunning,
  })
}

function renderViewerOnly() {
  viewer.render($('#proofPane'), appState.state, appState.roundIndex, {
    busy: appState.busy || appState.chatRunning,
    onSelectVersion: (idx) => {
      appState.roundIndex = idx
      renderAll()
    },
    onRollback: runRollback,
  })
}

function renderAll() {
  const rounds = appState.state?.rounds || []
  if (rounds.length > 0 && appState.roundIndex >= rounds.length) {
    appState.roundIndex = rounds.length - 1
  }
  if (appState.roundIndex < 0) appState.roundIndex = 0

  const round = rounds[appState.roundIndex] || null
  const diagCount = (round?.compile?.errors?.length || 0) + (round?.compile?.overfull?.length || 0)
  const score = round?.score?.total
  const msgCount = (appState.chat?.messages || []).length

  const chatMeta = $('#tabChatCount')
  chatMeta.textContent = appState.chatRunning ? '运行中' : (msgCount > 0 ? `${Math.ceil(msgCount / 2)}` : '')
  chatMeta.classList.toggle('alert', appState.chatRunning)

  const auditMeta = $('#tabAuditCount')
  auditMeta.textContent = round ? `${score ?? 0}` : ''
  auditMeta.classList.toggle('alert', Boolean(round && (score ?? 100) < 100))

  const srcMeta = $('#tabSourceCount')
  srcMeta.textContent = diagCount > 0 ? `${diagCount}` : ''
  srcMeta.classList.toggle('alert', diagCount > 0)

  renderViewerOnly()
  renderChatOnly()
  renderAuditOnly()
  renderEditors()
  updateControls()
}

function closeChatStream() {
  if (appState.chatES) {
    appState.chatES.close()
    appState.chatES = null
  }
}

function closeWatchStream() {
  if (appState.watchES) {
    appState.watchES.close()
    appState.watchES = null
  }
  appState.watchInfo = null
}

function handleChatEvent(ev) {
  if (!ev || typeof ev !== 'object') return
  const type = ev.type

  if (type === 'idle') {
    if (ev.chat) appState.chat = ev.chat
    appState.chatRunning = false
    closeChatStream()
    renderAll()
    return
  }

  if (type === 'tool_call') {
    appState.activeTrace.push(ev)
    setStatus(true, `DSH 调用 ${ev.tool}…`)
    renderChatOnly()
    return
  }

  if (type === 'tool_result' || type === 'thinking') {
    appState.activeTrace.push(ev)
    renderChatOnly()
    return
  }

  if (type === 'text_delta' && ev.text) {
    appState.activeText += (appState.activeText ? '\n\n' : '') + ev.text
    renderChatOnly()
    return
  }

  if (type === 'source_sync') {
    appState.liveSource = {
      tex: ev.tex,
      diff: ev.diff,
      tool: ev.tool,
      guard: ev.guard,
      policy: ev.policy,
    }
    appState.activeTrace.push(ev)
    setStatus(true, '源码已实时同步')
    renderEditors()
    renderChatOnly()
    return
  }

  if (type === 'checkpoint') {
    appState.liveSource = null
    if (ev.state) {
      appState.state = ev.state
      appState.roundIndex = Math.max(0, (ev.state.rounds?.length || 1) - 1)
      editor.resetDraft()
    }
    const sc = appState.state?.rounds?.[appState.roundIndex]?.score?.total ?? 0
    setStatus(true, `PDF 已刷新 · ${sc} 分`)
    renderAll()
    return
  }

  if (type === 'error') {
    showError(ev.message || 'DSH 执行出错')
    return
  }

  if (type === 'session_end') {
    appState.chatRunning = false
    appState.activeTrace = []
    appState.activeText = ''
    appState.liveSource = null
    closeChatStream()
    if (ev.chat) appState.chat = ev.chat
    if (ev.state) {
      appState.state = ev.state
      appState.roundIndex = Math.max(0, (ev.state.rounds?.length || 1) - 1)
      editor.resetDraft()
    }
    setStatus(false, ev.stopped ? '已停止' : '完成')
    renderAll()
  }
}

function handleWatchEvent(ev) {
  if (!ev || typeof ev !== 'object') return
  const type = ev.type
  if (type === 'watch_ready' || type === 'watch_meta') {
    appState.watchInfo = {
      dir: ev.dir || appState.state?.linkedDir,
      studioMeta: ev.studioMeta || appState.watchInfo?.studioMeta || null,
    }
    renderChatOnly()
    return
  }
  if (type === 'source_sync') {
    appState.liveSource = {
      tex: ev.tex,
      diff: ev.diff,
      tool: ev.tool,
      guard: ev.guard,
      policy: ev.policy,
    }
    setStatus(false, '已同步外部源码变更')
    renderEditors()
    return
  }
  if (type === 'checkpoint') {
    appState.liveSource = null
    if (ev.state) {
      appState.state = ev.state
      appState.roundIndex = Math.max(0, (ev.state.rounds?.length || 1) - 1)
      editor.resetDraft()
    }
    setStatus(false, '外部 PDF 已同步')
    renderAll()
  }
}

function attachChatStream(sample) {
  closeChatStream()
  const es = new EventSource(api.chatStreamUrl(sample))
  appState.chatES = es
  es.onmessage = (msg) => {
    try {
      handleChatEvent(JSON.parse(msg.data))
    } catch {
      /* ignore */
    }
  }
  es.onerror = () => {
    if (!appState.chatRunning) closeChatStream()
  }
}

function attachWatchStream(sample) {
  closeWatchStream()
  if (!appState.state?.linkedDir) return
  const es = new EventSource(api.watchStreamUrl(sample))
  appState.watchES = es
  es.onmessage = (msg) => {
    try {
      handleWatchEvent(JSON.parse(msg.data))
    } catch {
      /* ignore */
    }
  }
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
  setBusy(true, '正在编译 PDF…')
  try {
    const data = await api.compileSample(appState.sample)
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    appState.liveSource = null
    editor.resetDraft()
    setBusy(false, '编译完成')
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runChatSend(message) {
  clearError()
  const sample = appState.sample
  appState.chatRunning = true
  appState.activeTrace = []
  appState.activeText = ''
  appState.liveSource = null
  setStatus(true, '正在连接本机 DSH…')
  updateControls()
  renderChatOnly()

  try {
    const res = await api.sendChatMessage(sample, message)
    if (res.state) {
      appState.state = res.state
      appState.roundIndex = Math.max(0, (res.state.rounds?.length || 1) - 1)
    }
    if (res.chat) appState.chat = res.chat
    renderAll()
    attachChatStream(sample)
  } catch (err) {
    appState.chatRunning = false
    setStatus(false, '')
    showError(err.message)
    renderAll()
  }
}

async function runChatStop() {
  try {
    await api.stopChat(appState.sample)
  } catch (err) {
    showError(err.message)
  }
}

async function runChatReset() {
  clearError()
  closeChatStream()
  try {
    appState.chat = await api.resetChat(appState.sample)
    appState.chatRunning = false
    appState.activeTrace = []
    appState.activeText = ''
    setStatus(false, '已开启新对话')
    renderAll()
  } catch (err) {
    showError(err.message)
  }
}

async function runPresetStep() {
  clearError()
  setBusy(true, '离线预设演示中…')
  try {
    const data = await api.fixSample(appState.sample, 'preset', '')
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    editor.resetDraft()
    setInspectorTab('audit')
    setBusy(false, `已生成 v${appState.roundIndex}`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runEdit(tex, label) {
  clearError()
  setBusy(true, '校验并重新编译中…')
  try {
    const data = await api.editSample(appState.sample, tex, label)
    const outcome = data.editOutcome || {}
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    if (outcome.blocked) {
      editor.setEditNotice({
        type: 'blocked',
        text: outcome.message || '安全门禁已拦截本次修改，请查看「诊断与门禁」。',
      })
      setInspectorTab('audit')
      setBusy(false, '门禁已拦截')
    } else {
      editor.resetDraft()
      editor.setSubTab('source')
      setBusy(false, outcome.unchanged ? '源码无变动' : '已保存并编译')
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
  setBusy(true, `正在恢复 v${target}…`)
  try {
    const data = await api.rollbackSample(appState.sample, target)
    appState.state = data
    appState.roundIndex = data.currentRound
    appState.liveSource = null
    editor.resetDraft()
    setBusy(false, `已恢复至 v${target}`)
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runSyncWatchDir() {
  clearError()
  setBusy(true, '同步本地目录…')
  try {
    const data = await api.syncWatchDir(appState.sample)
    appState.state = data
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    appState.liveSource = null
    setBusy(false, '已同步最新状态')
    renderAll()
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

async function runDeleteCurrentProject() {
  if (!appState.state || (appState.state.source !== 'project' && appState.state.source !== 'linked')) return
  const targetId = appState.sample
  clearError()
  closeChatStream()
  closeWatchStream()
  setBusy(true, '正在移除工程…')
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
  closeChatStream()
  closeWatchStream()
  appState.chatRunning = false
  appState.activeTrace = []
  appState.activeText = ''
  appState.liveSource = null
  editor.resetDraft()
  chatView.setDraftPrompt('')
  setBusy(true, '正在加载工程…')
  try {
    const [data, chatData] = await Promise.all([
      api.getState(sample),
      api.getChatHistory(sample).catch(() => ({ sample, running: false, messages: [], activeTrace: [], activeText: '' })),
    ])
    appState.sample = data.sample || sample
    appState.state = data
    appState.chat = chatData
    appState.roundIndex = Math.max(0, (data.rounds?.length || 1) - 1)
    renderSampleSelect()
    setBusy(false, '')
    renderAll()

    if (data.linkedDir) {
      attachWatchStream(appState.sample)
    }
    if (chatData && chatData.running) {
      appState.chatRunning = true
      appState.activeTrace = chatData.activeTrace || []
      appState.activeText = chatData.activeText || ''
      renderAll()
      attachChatStream(appState.sample)
    }
  } catch (err) {
    setBusy(false, '')
    showError(err.message)
  }
}

function setImportTab(tab) {
  showDialogError('')
  const target = tab === 'starter' ? 'starter' : (tab === 'watch' ? 'watch' : 'upload')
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
      if (appState.starters.length) appState.selectedStarter = appState.starters[0].id
      renderStarterList()
    } catch (err) {
      showDialogError('加载模板失败：' + err.message)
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
    label.textContent = '拖拽或选择本地 .tex 文件 / .zip 模板压缩包'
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
    const data = await api.importProject({ name, filename: file.name, contentBase64, autoCompile })
    $('#importDialog').close()
    setPendingUploadFile(null)
    $('#uploadFileInput').value = ''
    $('#uploadProjectName').value = ''
    await refreshSampleList(data.sample)
    await loadState(data.sample)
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
  submitBtn.textContent = '导入并编译中…'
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
    await loadState(data.sample)
  } catch (err) {
    showDialogError(err.message)
  } finally {
    submitBtn.disabled = false
    submitBtn.textContent = '导入并编译'
  }
}

async function handleWatchSubmit(ev) {
  ev.preventDefault()
  showDialogError('')
  const dirPath = $('#watchDirInput').value.trim()
  if (!dirPath) {
    showDialogError('请输入本机论文文件夹的绝对路径。')
    return
  }
  const submitBtn = $('#watchSubmit')
  submitBtn.disabled = true
  submitBtn.textContent = '连接中…'
  try {
    const data = await api.attachLocalDir({
      dirPath,
      entry: $('#watchEntryInput').value.trim(),
      name: $('#watchNameInput').value.trim(),
      autoCompile: true,
    })
    $('#importDialog').close()
    $('#watchDirInput').value = ''
    $('#watchEntryInput').value = ''
    $('#watchNameInput').value = ''
    await refreshSampleList(data.sample)
    await loadState(data.sample)
  } catch (err) {
    showDialogError(err.message)
  } finally {
    submitBtn.disabled = false
    submitBtn.textContent = '连接并同步'
  }
}

async function refreshDoctor(openModal = false) {
  const dot = $('#doctorDot')
  const label = $('#doctorLabel')
  const dialog = $('#doctorDialog')
  const body = $('#doctorBody')
  if (openModal) {
    body.textContent = '正在检测本机环境…'
    dialog.showModal()
  }
  try {
    const doc = await api.getDoctor()
    const dshOk = Boolean(doc.dsh?.available)
    dot.className = 'env-dot ' + (doc.ok ? 'ok' : 'warn')
    label.textContent = doc.ok ? (dshOk ? 'DSH · MiKTeX 就绪' : 'MiKTeX 就绪') : '环境未就绪'

    if (openModal) {
      const lmk = doc.latex?.latexmk
      const engines = Object.keys(doc.latex?.engines || {}).filter((k) => doc.latex.engines[k])
      const dshText = dshOk
        ? `dsh ${doc.dsh.version || ''} · ${doc.dsh.pluginMounted ? '插件已就绪' : '已连接'}`
        : `未连接（${doc.dsh?.reason || '未检测到 dsh'}）`
      body.innerHTML = `
        <table class="swiss-table">
          <tbody>
            <tr><th>DeepSeek Harness</th><td>${esc(dshText)}</td></tr>
            <tr><th>TeX 引擎</th><td>${esc(doc.latex?.version || 'MiKTeX')}（${esc(engines.join(' / ') || 'pdflatex')}）</td></tr>
            <tr><th>编译驱动</th><td>${lmk?.usable ? esc(lmk.version) : '多趟收敛驱动'}</td></tr>
            <tr><th>本地渲染</th><td>${doc.poppler?.pdftoppm ? 'Poppler (pdftoppm) · 本地离线' : 'MiKTeX Ghostscript'}</td></tr>
          </tbody>
        </table>
      `
    }
  } catch (err) {
    dot.className = 'env-dot warn'
    label.textContent = '环境异常'
    if (openModal) body.textContent = '环境检测失败：' + err.message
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
  $('#watchCancel').addEventListener('click', () => importDialog.close())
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
  $('#watchForm').addEventListener('submit', handleWatchSubmit)

  $('#btnImport').addEventListener('click', () => openImportDialog('upload'))
  $('#btnDeleteProject').addEventListener('click', runDeleteCurrentProject)
  $('#btnDoctor').addEventListener('click', () => refreshDoctor(true))
  $('#btnCompile').addEventListener('click', runCompile)

  document.querySelectorAll('[data-insp-tab]').forEach((btn) => {
    btn.addEventListener('click', () => setInspectorTab(btn.dataset.inspTab))
  })

  $('#sampleSelect').addEventListener('change', (ev) => loadState(ev.target.value))

  // 从窄屏拉宽到三栏布局时，若当前停留在「源码」标签则自动切回「DSH 对话」，避免右侧出现空白
  const wideMq = window.matchMedia('(min-width: 1480px)')
  wideMq.addEventListener('change', (ev) => {
    if (ev.matches && appState.inspectorTab === 'source') {
      setInspectorTab('chat')
    }
  })

  setInspectorTab('chat')

  try {
    await refreshSampleList('wide_table')
    await loadState(appState.sample)
  } catch (err) {
    showError(err.message)
  }

  refreshDoctor(false)
}

boot()
