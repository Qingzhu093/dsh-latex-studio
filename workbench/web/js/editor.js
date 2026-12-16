/**
 * 源码与 Diff 面板：支持在超宽屏左列或常规屏右侧标签页渲染，并响应诊断行点击跳转。
 */

let subTab = 'source' // 'source' | 'diff'

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

export function renderPlainDiff(diffText) {
  if (!diffText || !diffText.trim()) {
    return '<div class="quiet-empty"><h3>原稿基线</h3>当前轮次无源码变更；执行「修一轮」或在顶栏切换至 R1 / R2 查看精准修改行。</div>'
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
  subTab = tab === 'diff' ? 'diff' : 'source'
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

export function render(container, state, roundIndex) {
  if (!container) return
  const round = state?.rounds?.[roundIndex] || null
  const tex = round ? round.tex : (state?.sourceTex || '')
  const hasDiff = Boolean(round?.diff && round.diff.trim())
  const notes = lineAnnotations(round)

  if (!round && subTab === 'diff') subTab = 'source'

  container.innerHTML = `
    <div class="source-shell">
      <div class="source-subbar">
        <span class="source-filename">${esc(state?.entry || 'main.tex')}${round ? ' · R' + round.round : ''}</span>
        <div class="sub-switch" role="tablist">
          <button class="sub-tab ${subTab === 'source' ? 'active' : ''}" data-subtab="source" type="button">源码</button>
          <button class="sub-tab ${subTab === 'diff' ? 'active' : ''}" data-subtab="diff" type="button">Diff${hasDiff ? ' ·' : ''}</button>
        </div>
      </div>
      <div class="source-scroll">
        ${
          subTab === 'diff'
            ? `<div class="diff-wrap">${renderDiffMarkup(round?.diff || '')}</div>`
            : renderSourceLines(tex, notes)
        }
      </div>
    </div>
  `

  container.querySelectorAll('[data-subtab]').forEach((btn) => {
    btn.addEventListener('click', () => {
      subTab = btn.dataset.subtab
      render(container, state, roundIndex)
    })
  })
}
