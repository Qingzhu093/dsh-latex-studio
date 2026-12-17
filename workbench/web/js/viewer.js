/**
 * 绝对视觉主角：校样台（#F4F2EC 暖纸底 + 完整展示的 PDF 页图 + R0 前后卷帘对比）。
 */

import { icons } from './icons.js'
import { exportPdfUrl } from './api.js'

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

function renderCompare(r0Url, curUrl, curLabel) {
  const hasWebComponent = Boolean(window.customElements && window.customElements.get('img-comparison-slider'))
  if (hasWebComponent) {
    return `
      <div class="compare-stage">
        <div class="compare-caption">
          <span>R0 原稿</span>
          <span class="after-label">${esc(curLabel)}</span>
        </div>
        <img-comparison-slider value="50">
          <img slot="first" src="${esc(r0Url)}" alt="R0 原稿页图" />
          <img slot="second" src="${esc(curUrl)}" alt="${esc(curLabel)} 页图" />
        </img-comparison-slider>
      </div>
    `
  }
  return `
    <div class="compare-stage">
      <div class="compare-caption">
        <span>R0 原稿</span>
        <span class="after-label">${esc(curLabel)}</span>
      </div>
      <div class="native-curtain" aria-label="左右拖动对比修复前后页图">
        <img src="${esc(curUrl)}" alt="${esc(curLabel)} 页图" />
        <div class="native-curtain-top">
          <img src="${esc(r0Url)}" alt="R0 原稿页图" />
        </div>
        <div class="native-curtain-line"></div>
        <div class="native-curtain-knob">⇄</div>
      </div>
    </div>
  `
}

export function render(container, state, roundIndex) {
  const rounds = state?.rounds || []
  const round = rounds[roundIndex] || null
  const r0 = rounds[0] || null
  const pages = round?.pages || []
  if (pageIdx >= pages.length) pageIdx = 0

  const canCompare = Boolean(round && r0 && roundIndex > 0 && pages[pageIdx] && r0.pages?.[pageIdx])
  if (!canCompare && viewMode === 'compare') viewMode = 'single'

  let canvasBody = ''
  if (!round) {
    canvasBody = `
      <div class="quiet-empty">
        <h3>校样台已就绪</h3>
        点击右上角「编译原稿」，后台将调用本机 MiKTeX 与 Poppler 完成真实编译，并在此处呈现完整纸面校样。
      </div>
    `
  } else if (pages.length === 0) {
    canvasBody = `
      <div class="quiet-empty">
        <h3>当前轮次暂无渲染页图</h3>
        ${round.compile?.ok ? '当前为假数据预览模式；去掉地址栏 ?mock=1 并点击编译即可查看真实渲染页图。' : '请先处理编译报错后重新生成页图。'}
      </div>
    `
  } else if (viewMode === 'compare' && canCompare) {
    canvasBody = renderCompare(r0.pages[pageIdx], pages[pageIdx], round.label)
  } else {
    canvasBody = `
      <div class="proof-sheet">
        <img src="${esc(pages[pageIdx])}" alt="${esc(round.label)} 第 ${pageIdx + 1} 页" />
      </div>
    `
  }

  const engineMeta = round?.compile
    ? [
        round.compile.engine || 'pdflatex',
        round.compile.via ? round.compile.via : null,
        round.compile.renderBackend || null,
        round.compile.durationMs ? `${(round.compile.durationMs / 1000).toFixed(1)}s` : null,
      ]
        .filter(Boolean)
        .join(' · ')
    : '本地零上传渲染'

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
      </div>

      <div class="colophon-group">
        <button class="colophon-btn ${viewMode === 'single' ? 'active' : ''}" data-mode="single" type="button">
          ${icons.page(12)}<span>单页</span>
        </button>
        <button class="colophon-btn ${viewMode === 'compare' ? 'active' : ''}" data-mode="compare" type="button" ${canCompare ? '' : 'disabled title="完成第 1 轮修复后即可与 R0 原稿卷帘对比"'}>
          ${icons.columns(12)}<span>卷帘对比</span>
        </button>
      </div>

      <div class="colophon-group">
        <span class="tabular">${esc(engineMeta)}</span>
        ${
          round?.pdfUrl
            ? `<span class="dot-sep" aria-hidden="true">·</span><a class="colophon-link" href="${esc(exportPdfUrl(state.sample, round.round))}" download title="下载当前轮次编译生成的真实 PDF">${icons.download(12)}<span>导出 PDF</span></a>`
            : ''
        }
      </div>
    </footer>
  `

  container.querySelectorAll('[data-mode]').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (btn.disabled) return
      viewMode = btn.dataset.mode
      render(container, state, roundIndex)
    })
  })

  container.querySelectorAll('[data-page]').forEach((btn) => {
    btn.addEventListener('click', () => {
      pageIdx = Number(btn.dataset.page) || 0
      render(container, state, roundIndex)
    })
  })

  if (viewMode === 'compare') wireNativeCurtain(container)
}
