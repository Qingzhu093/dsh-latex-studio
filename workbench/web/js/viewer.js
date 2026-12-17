/**
 * 绝对视觉主角：实时 PDF 预览校样台（#F4F2EC 暖纸底 + 完整展示的 PDF 页图 + 对比原稿卷帘 + 底部极简版本快照）。
 */

import { icons } from './icons.js?v=0.7.1'
import { exportPdfUrl } from './api.js?v=0.7.1'

let viewMode = 'single' // 'single' | 'compare'
let pageIdx = 0

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
}

function wireNativeCurtain(root) {
  const el = root.querySelector('.native-curtain')
  if (!el) return
  const topLayer = el.querySelector('.native-curtain-top')
  const line = el.querySelector('.native-curtain-line')
  const knob = el.querySelector('.native-curtain-knob')
  let dragging = false

  const applyRatio = (ratio) => {
    const clamped = Math.max(0.03, Math.min(0.97, ratio))
    const pct = (clamped * 100).toFixed(2) + '%'
    topLayer.style.clipPath = `inset(0 calc(100% - ${pct}) 0 0)`
    line.style.left = pct
    knob.style.left = pct
  }
  applyRatio(0.5)

  const move = (clientX) => {
    const rect = el.getBoundingClientRect()
    if (rect.width <= 0) return
    applyRatio((clientX - rect.left) / rect.width)
  }

  el.addEventListener('pointerdown', (ev) => {
    dragging = true
    el.setPointerCapture(ev.pointerId)
    move(ev.clientX)
  })
  el.addEventListener('pointermove', (ev) => {
    if (dragging) move(ev.clientX)
  })
  el.addEventListener('pointerup', () => { dragging = false })
  el.addEventListener('pointercancel', () => { dragging = false })
}

function renderCompare(r0Url, curUrl, curVersionLabel) {
  const hasWebComponent = Boolean(window.customElements && window.customElements.get('img-comparison-slider'))
  if (hasWebComponent) {
    return `
      <div class="compare-stage">
        <div class="compare-caption">
          <span>初始原稿</span>
          <span class="after-label">${esc(curVersionLabel)}</span>
        </div>
        <img-comparison-slider value="50">
          <img slot="first" src="${esc(r0Url)}" alt="初始原稿页图" />
          <img slot="second" src="${esc(curUrl)}" alt="${esc(curVersionLabel)} 页图" />
        </img-comparison-slider>
      </div>
    `
  }
  return `
    <div class="compare-stage">
      <div class="compare-caption">
        <span>初始原稿</span>
        <span class="after-label">${esc(curVersionLabel)}</span>
      </div>
      <div class="native-curtain" aria-label="左右拖动对比修改前后页图">
        <img src="${esc(curUrl)}" alt="${esc(curVersionLabel)} 页图" />
        <div class="native-curtain-top">
          <img src="${esc(r0Url)}" alt="初始原稿页图" />
        </div>
        <div class="native-curtain-line"></div>
        <div class="native-curtain-knob">⇄</div>
      </div>
    </div>
  `
}

export function render(
  container,
  state,
  roundIndex,
  { busy = false, onSelectVersion, onRollback } = {}
) {
  const rounds = state?.rounds || []
  const round = rounds[roundIndex] || null
  const r0 = rounds[0] || null
  const pages = round?.pages || []
  if (pageIdx >= pages.length) pageIdx = 0

  const canCompare = Boolean(round && r0 && roundIndex > 0 && pages[pageIdx] && r0.pages?.[pageIdx])
  if (!canCompare && viewMode === 'compare') viewMode = 'single'

  const verTitle = roundIndex === 0 ? '初始版本 v0' : `修订版本 v${roundIndex}`

  let canvasBody = ''
  if (!round) {
    canvasBody = `
      <div class="quiet-empty">
        <h3>尚未编译</h3>
        点击右上角「编译 PDF」，或在右侧「DSH 对话」中直接提出修改要求，编译后的论文页面将实时显示在这里。
      </div>
    `
  } else if (pages.length === 0) {
    canvasBody = `
      <div class="quiet-empty">
        <h3>当前版本暂无 PDF 页图</h3>
        ${round.compile?.ok ? '请点击右上角「编译 PDF」生成本地预览。' : '当前源码存在编译错误，请查看右侧「诊断与门禁」或直接让 DSH 协助修复。'}
      </div>
    `
  } else if (viewMode === 'compare' && canCompare) {
    canvasBody = renderCompare(r0.pages[pageIdx], pages[pageIdx], verTitle)
  } else {
    canvasBody = `
      <div class="proof-sheet">
        <img src="${esc(pages[pageIdx])}" alt="${esc(verTitle)} 第 ${pageIdx + 1} 页" />
      </div>
    `
  }

  const engineMeta = round?.compile
    ? [
        round.compile.engine || 'pdflatex',
        round.compile.durationMs ? `${(round.compile.durationMs / 1000).toFixed(1)}s` : null,
      ]
        .filter(Boolean)
        .join(' · ')
    : ''

  const hasHistory = rounds.length > 1
  const isOlderVersion = hasHistory && roundIndex < rounds.length - 1
  const versionPickerHtml = hasHistory
    ? `
      <span class="dot-sep" aria-hidden="true">·</span>
      <select class="colophon-select tabular" data-version-select aria-label="切换历史版本" ${busy ? 'disabled' : ''}>
        ${rounds
          .map((r, idx) => {
            const label = idx === 0 ? `v0 原稿 (${r.score?.total ?? 0}分)` : `v${idx} (${r.score?.total ?? 0}分)`
            return `<option value="${idx}" ${idx === roundIndex ? 'selected' : ''}>${esc(label)}</option>`
          })
          .join('')}
      </select>
      ${
        isOlderVersion
          ? `<button class="colophon-btn warn-text" data-rollback-btn type="button" ${busy ? 'disabled' : ''} title="将磁盘源码恢复至此历史版本">${icons.undo(11)}<span>恢复此版</span></button>`
          : ''
      }
    `
    : ''

  container.innerHTML = `
    <div class="proof-canvas">
      ${canvasBody}
    </div>
    <footer class="proof-colophon">
      <div class="colophon-group">
        ${
          pages.length > 0
            ? pages
                .map(
                  (_u, idx) =>
                    `<button class="colophon-btn tabular ${idx === pageIdx ? 'active' : ''}" data-page="${idx}" type="button">P${idx + 1}</button>`
                )
                .join('')
            : '<span class="tabular">0 页</span>'
        }
        ${versionPickerHtml}
      </div>

      <div class="colophon-group">
        <button class="colophon-btn ${viewMode === 'single' ? 'active' : ''}" data-mode="single" type="button">
          ${icons.page(12)}<span>单页</span>
        </button>
        <button class="colophon-btn ${viewMode === 'compare' ? 'active' : ''}" data-mode="compare" type="button" ${canCompare ? '' : 'disabled title="产生新版本后可与原稿左右卷帘对比"'}>
          ${icons.columns(12)}<span>对比原稿</span>
        </button>
      </div>

      <div class="colophon-group">
        ${engineMeta ? `<span class="tabular">${esc(engineMeta)}</span>` : ''}
        ${
          round?.pdfUrl
            ? `${engineMeta ? '<span class="dot-sep" aria-hidden="true">·</span>' : ''}<a class="colophon-link" href="${esc(exportPdfUrl(state.sample, round.round))}" download title="下载当前版本编译生成的真实 PDF">${icons.download(12)}<span>导出 PDF</span></a>`
            : ''
        }
      </div>
    </footer>
  `

  container.querySelectorAll('[data-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (btn.disabled) return
      viewMode = btn.dataset.mode
      render(container, state, roundIndex, { busy, onSelectVersion, onRollback })
    })
  })

  container.querySelectorAll('[data-page]').forEach((btn) => {
    btn.addEventListener('click', () => {
      pageIdx = Number(btn.dataset.page) || 0
      render(container, state, roundIndex, { busy, onSelectVersion, onRollback })
    })
  })

  const verSel = container.querySelector('[data-version-select]')
  if (verSel && typeof onSelectVersion === 'function') {
    verSel.addEventListener('change', () => onSelectVersion(Number(verSel.value) || 0))
  }

  const rbBtn = container.querySelector('[data-rollback-btn]')
  if (rbBtn && typeof onRollback === 'function') {
    rbBtn.addEventListener('click', () => onRollback())
  }

  if (viewMode === 'compare') wireNativeCurtain(container)
}
