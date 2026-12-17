/**
 * 右侧「DSH 对话」独立标签面板：
 * - 真正的多轮上下文对话流（基于本机 dsh --session-id）；
 * - 完整展示 DSH 回复正文（轻量安全 Markdown 排版，绝不截断）；
 * - 可折叠执行明细（运行中自动展开直播工具调用，完成后收起为清爽单行摘要）；
 * - 严格区分安全门禁红牌（Guard/Policy）与普通工具重试。
 */

import { icons } from './icons.js?v=0.7.1'

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

/** 轻量安全 Markdown 转 HTML（支持代码块、行内代码、加粗、无序/有序列表与段落）。 */
function renderMarkdown(raw) {
  const src = String(raw || '').replace(/\r\n/g, '\n').trim()
  if (!src) return ''

  const codeBlocks = []
  const withPlaceholders = src.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_m, _lang, body) => {
    const idx = codeBlocks.length
    codeBlocks.push(`<pre class="chat-code-block"><code>${esc(body.replace(/\n$/, ''))}</code></pre>`)
    return `\u0000CODEBLOCK_${idx}\u0000`
  })

  const formatInline = (text) =>
    esc(text)
      .replace(/`([^`\n]+)`/g, '<code class="chat-inline-code">$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')

  const lines = withPlaceholders.split('\n')
  const out = []
  let inUl = false
  let inOl = false

  const closeLists = () => {
    if (inUl) { out.push('</ul>'); inUl = false }
    if (inOl) { out.push('</ol>'); inOl = false }
  }

  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) {
      closeLists()
      continue
    }
    const cbMatch = /^\u0000CODEBLOCK_(\d+)\u0000$/.exec(trimmed)
    if (cbMatch) {
      closeLists()
      out.push(codeBlocks[Number(cbMatch[1])])
      continue
    }
    const hMatch = /^#{1,4}\s+(.+)$/.exec(trimmed)
    if (hMatch) {
      closeLists()
      out.push(`<div class="chat-heading">${formatInline(hMatch[1])}</div>`)
      continue
    }
    const ulMatch = /^[-*•]\s+(.+)$/.exec(trimmed)
    if (ulMatch) {
      if (inOl) { out.push('</ol>'); inOl = false }
      if (!inUl) { out.push('<ul class="chat-list">'); inUl = true }
      out.push(`<li>${formatInline(ulMatch[1])}</li>`)
      continue
    }
    const olMatch = /^\d+\.\s+(.+)$/.exec(trimmed)
    if (olMatch) {
      if (inUl) { out.push('</ul>'); inUl = false }
      if (!inOl) { out.push('<ol class="chat-list">'); inOl = true }
      out.push(`<li>${formatInline(olMatch[1])}</li>`)
      continue
    }
    closeLists()
    out.push(`<p class="chat-para">${formatInline(trimmed)}</p>`)
  }
  closeLists()
  return out.join('')
}

function renderTraceItems(trace) {
  if (!Array.isArray(trace) || trace.length === 0) return ''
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
      const isGate = Boolean(res?.gateBlocked)
      const isRetry = Boolean(res?.toolRetry)
      const cls = isGate ? 'blocked' : (item.isPluginTool ? 'plugin' : '')
      const badge = isGate
        ? '<span class="trace-status fail">门禁拦截</span>'
        : isRetry
        ? '<span class="trace-status muted">重试</span>'
        : isDone
        ? '<span class="trace-status ok">完成</span>'
        : '<span class="trace-status run">执行中</span>'
      rows.push(`
        <div class="trace-row ${cls}">
          <div class="trace-head">
            <span class="trace-tool tabular">${esc(item.tool)}</span>
            ${item.summary ? `<span class="trace-args">${esc(item.summary)}</span>` : ''}
            ${badge}
          </div>
          ${isGate && res?.summary ? `<div class="trace-note fail">${esc(res.summary)}</div>` : ''}
        </div>
      `)
    } else if (item.type === 'source_sync') {
      rows.push(`
        <div class="trace-row sync">
          <div class="trace-head">
            <span class="trace-tool tabular">源码已同步</span>
            <span class="trace-args">左栏源码与 Diff 已实时更新（${esc(item.tool || 'edit')}）</span>
            <span class="trace-status ok">SYNC</span>
          </div>
        </div>
      `)
    } else if (item.type === 'thinking') {
      rows.push(`<div class="trace-thought">${esc(item.text)}</div>`)
    }
  }
  return rows.join('')
}

function summarizeTrace(trace, elapsedSec) {
  const toolNames = []
  let gateCount = 0
  for (const item of trace || []) {
    if (item.type === 'tool_call' && item.tool && !toolNames.includes(item.tool)) {
      toolNames.push(item.tool)
    }
    if (item.type === 'tool_result' && item.gateBlocked) gateCount += 1
  }
  const parts = []
  if (toolNames.length) parts.push(`调用 ${toolNames.slice(0, 4).join(' · ')}${toolNames.length > 4 ? ' 等' : ''}`)
  else parts.push('思考与分析')
  if (gateCount > 0) parts.push(`门禁拦截 ${gateCount} 次`)
  if (elapsedSec) parts.push(`${Number(elapsedSec).toFixed(1)}s`)
  return parts.join(' · ')
}

function renderMessage(msg) {
  if (msg.role === 'user') {
    return `
      <div class="chat-turn user">
        <div class="chat-bubble-user">${esc(msg.content)}</div>
      </div>
    `
  }
  const traceHtml = renderTraceItems(msg.trace)
  const foldHtml = traceHtml
    ? `
      <details class="chat-trace-fold">
        <summary>${esc(summarizeTrace(msg.trace, msg.elapsedSec))}</summary>
        <div class="chat-trace-inner">${traceHtml}</div>
      </details>
    `
    : ''
  return `
    <div class="chat-turn assistant">
      <div class="chat-role-line">
        <span class="chat-role-name">DSH</span>
        ${msg.elapsedSec ? `<span class="tabular chat-role-meta">${Number(msg.elapsedSec).toFixed(1)}s</span>` : ''}
      </div>
      ${foldHtml}
      <div class="chat-body">${renderMarkdown(msg.content)}</div>
    </div>
  `
}

let draftPrompt = ''

export function setDraftPrompt(val) {
  draftPrompt = String(val ?? '')
}

export function render(
  container,
  {
    chat,
    running = false,
    activeTrace = [],
    activeText = '',
    watchInfo = null,
    linkedDir = null,
    busy = false,
    onSend,
    onStop,
    onReset,
    onSyncWatch,
  } = {}
) {
  if (!container) return
  const messages = chat?.messages || []
  const hasSession = Boolean(chat?.sessionId)

  const prevScroll = container.querySelector('.chat-stream')
  const wasNearBottom = !prevScroll || (prevScroll.scrollHeight - prevScroll.scrollTop - prevScroll.clientHeight < 60)

  const watchBar = linkedDir
    ? `
      <div class="watch-banner compact">
        <div class="watch-banner-top">
          <span class="live-dot-pulse pine" aria-hidden="true"></span>
          <strong>已连接本地目录</strong>
          <button class="quiet-inline-btn" data-watch-sync type="button">同步</button>
        </div>
        <div class="watch-path tabular" title="${esc(linkedDir)}">${esc(linkedDir)}</div>
      </div>
    `
    : ''

  let streamBody = ''
  if (messages.length === 0 && !running) {
    streamBody = `
      <div class="chat-empty">
        <h3>与本机 DSH 直接对话</h3>
        <p>直接输入排版或修改要求，DSH 会调用 LaTeX 插件编译、诊断、改写源码并自动刷新左栏源码与中栏 PDF。</p>
        <div class="quick-prompts">
          <button class="quick-chip" type="button" data-quick="请排查并修复当前论文的全部编译报错与排版溢出，保持引用与标签完整，验证收敛后再汇报修改明细。">排查并修复全部排版溢出</button>
          <button class="quick-chip" type="button" data-quick="请检查当前论文的参考文献引用、图表标签与排版格式是否存在问题，给出详细诊断并询问是否需要修改。">检查引用与排版诊断</button>
        </div>
      </div>
    `
  } else {
    const historyHtml = messages.map(renderMessage).join('')
    let activeHtml = ''
    if (running) {
      const liveTraceHtml = renderTraceItems(activeTrace)
      activeHtml = `
        <div class="chat-turn assistant active">
          <div class="chat-role-line">
            <span class="spinner" aria-hidden="true"></span>
            <span class="chat-role-name">DSH 正在处理…</span>
          </div>
          ${
            liveTraceHtml
              ? `<details class="chat-trace-fold" open><summary>实时执行过程（${activeTrace.length} 步）</summary><div class="chat-trace-inner">${liveTraceHtml}</div></details>`
              : '<div class="chat-thinking-placeholder">正在连接本机 DSH 并读取当前论文…</div>'
          }
          ${activeText ? `<div class="chat-body">${renderMarkdown(activeText)}</div>` : ''}
        </div>
      `
    }
    streamBody = historyHtml + activeHtml
  }

  container.innerHTML = `
    <div class="chat-shell">
      <div class="chat-topbar">
        <span class="chat-session-tag">
          <span class="env-dot ${running ? 'warn' : 'ok'}" aria-hidden="true"></span>
          <span>${running ? 'DSH 运行中' : (hasSession ? '多轮上下文已保持' : 'DSH 已就绪')}</span>
        </span>
        ${
          messages.length > 0 && !running
            ? '<button class="text-action compact" data-chat-reset type="button">新对话</button>'
            : ''
        }
      </div>
      ${watchBar}
      <div class="chat-stream">${streamBody}</div>
      <div class="chat-composer">
        <textarea
          class="chat-input"
          rows="2"
          placeholder="给 DSH 发送指令（Enter 发送，Shift+Enter 换行）"
          aria-label="给 DSH 发送指令"
          ${running || busy ? 'disabled' : ''}
        >${esc(draftPrompt)}</textarea>
        ${
          running
            ? `<button class="chat-send-btn stop" data-chat-stop type="button" title="停止生成">${icons.stop(11)}<span>停止</span></button>`
            : `<button class="chat-send-btn" data-chat-send type="button" title="发送指令" ${busy ? 'disabled' : ''}>${icons.send(13)}<span>发送</span></button>`
        }
      </div>
    </div>
  `

  const streamEl = container.querySelector('.chat-stream')
  if (streamEl && wasNearBottom) {
    streamEl.scrollTop = streamEl.scrollHeight
  }

  const inputEl = container.querySelector('.chat-input')
  if (inputEl) {
    inputEl.addEventListener('input', () => {
      draftPrompt = inputEl.value
    })
    inputEl.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' && !ev.shiftKey && !running && !busy) {
        ev.preventDefault()
        const text = inputEl.value.trim()
        if (text && typeof onSend === 'function') {
          draftPrompt = ''
          onSend(text)
        }
      }
    })
  }

  const sendBtn = container.querySelector('[data-chat-send]')
  if (sendBtn) {
    sendBtn.addEventListener('click', () => {
      const text = (inputEl?.value || '').trim()
      if (text && typeof onSend === 'function') {
        draftPrompt = ''
        onSend(text)
      }
    })
  }

  const stopBtn = container.querySelector('[data-chat-stop]')
  if (stopBtn && typeof onStop === 'function') {
    stopBtn.addEventListener('click', () => onStop())
  }

  const resetBtn = container.querySelector('[data-chat-reset]')
  if (resetBtn && typeof onReset === 'function') {
    resetBtn.addEventListener('click', () => {
      draftPrompt = ''
      onReset()
    })
  }

  const syncBtn = container.querySelector('[data-watch-sync]')
  if (syncBtn && typeof onSyncWatch === 'function') {
    syncBtn.addEventListener('click', () => onSyncWatch())
  }

  container.querySelectorAll('[data-quick]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const text = btn.dataset.quick || ''
      if (text && typeof onSend === 'function') {
        draftPrompt = ''
        onSend(text)
      }
    })
  })
}
