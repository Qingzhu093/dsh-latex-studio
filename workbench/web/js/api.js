/**
 * 前端 HTTP API 封装（WS-4）。
 * 支持 URL 参数 `?mock=1` 脱离后端读取假数据预览界面。
 */

const isMockMode = () => new URLSearchParams(window.location.search).get('mock') === '1'

async function requestJson(url, options = {}) {
  const resp = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  const text = await resp.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    data = { error: text || `HTTP ${resp.status}` }
  }
  if (!resp.ok) {
    throw new Error(data?.error || data?.detail || `请求失败（HTTP ${resp.status}）`)
  }
  return data
}

export async function getSamples() {
  if (isMockMode()) {
    return [
      {
        id: 'wide_table',
        name: '表格太宽 + 公式太长（Mock）',
        description: '假数据预览模式',
      },
    ]
  }
  return requestJson('/api/samples')
}

export async function getState(sample) {
  if (isMockMode()) {
    return requestJson('/fixtures/mock_state.json')
  }
  return requestJson('/api/state?sample=' + encodeURIComponent(sample))
}

export async function compileSample(sample) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，请去掉地址栏参数以调用真实 MiKTeX 编译。')
  }
  return requestJson('/api/compile', {
    method: 'POST',
    body: JSON.stringify({ sample }),
  })
}

export async function fixSample(sample, mode = 'dsh', instruction = '') {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，请去掉地址栏参数以执行真实修复。')
  }
  return requestJson('/api/fix', {
    method: 'POST',
    body: JSON.stringify({ sample, mode, instruction }),
  })
}

export async function getProgress(sample) {
  if (isMockMode()) {
    return { active: false, stage: '', detail: '', elapsedSec: 0, steps: [] }
  }
  return requestJson('/api/progress/' + encodeURIComponent(sample))
}

export async function rollbackSample(sample, round) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法写入回滚。')
  }
  return requestJson('/api/rollback', {
    method: 'POST',
    body: JSON.stringify({ sample, round }),
  })
}

export async function editSample(sample, tex, label = '手动修订') {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法提交源码修改。')
  }
  return requestJson('/api/edit', {
    method: 'POST',
    body: JSON.stringify({ sample, tex, label }),
  })
}

export async function getTemplates() {
  if (isMockMode()) {
    return { starters: [], kernelTemplates: [] }
  }
  return requestJson('/api/templates')
}

export async function createFromTemplate({ templateId, title = '', author = '', autoCompile = true }) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法新建模板项目。')
  }
  return requestJson('/api/projects/from-template', {
    method: 'POST',
    body: JSON.stringify({ templateId, title, author, autoCompile }),
  })
}

export async function importProject({ name = '', filename, contentBase64, autoCompile = true }) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法导入本地项目。')
  }
  return requestJson('/api/projects/import', {
    method: 'POST',
    body: JSON.stringify({ name, filename, contentBase64, autoCompile }),
  })
}

export async function deleteProject(projectId) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法删除项目。')
  }
  return requestJson('/api/projects/' + encodeURIComponent(projectId), {
    method: 'DELETE',
  })
}

export async function attachLocalDir({ dirPath, entry = '', name = '', autoCompile = true }) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法挂载本地目录。')
  }
  return requestJson('/api/projects/attach-dir', {
    method: 'POST',
    body: JSON.stringify({ dirPath, entry, name, autoCompile }),
  })
}

export async function startLiveDsh(sample, instruction = '') {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法启动实时 DSH 会话。')
  }
  return requestJson('/api/live/start', {
    method: 'POST',
    body: JSON.stringify({ sample, instruction }),
  })
}

export async function stopLiveDsh(sample) {
  if (isMockMode()) return { ok: true, stopped: false }
  return requestJson('/api/live/stop/' + encodeURIComponent(sample), {
    method: 'POST',
  })
}

export async function getLiveStatus(sample) {
  if (isMockMode()) return { running: false, trace: [] }
  return requestJson('/api/live/status/' + encodeURIComponent(sample))
}

export function liveStreamUrl(sample) {
  return '/api/live/stream/' + encodeURIComponent(sample)
}

export async function getChatHistory(sample) {
  if (isMockMode()) return { sample, running: false, sessionId: null, messages: [], activeTrace: [], activeText: '' }
  return requestJson('/api/chat/history/' + encodeURIComponent(sample))
}

export async function sendChatMessage(sample, message) {
  if (isMockMode()) {
    throw new Error('当前处于 ?mock=1 假数据模式，无法调用本机 DSH 对话。')
  }
  return requestJson('/api/chat/send', {
    method: 'POST',
    body: JSON.stringify({ sample, message }),
  })
}

export async function stopChat(sample) {
  if (isMockMode()) return { ok: true, stopped: false }
  return requestJson('/api/chat/stop/' + encodeURIComponent(sample), {
    method: 'POST',
  })
}

export async function resetChat(sample) {
  if (isMockMode()) return { sample, running: false, sessionId: null, messages: [], activeTrace: [], activeText: '' }
  return requestJson('/api/chat/reset/' + encodeURIComponent(sample), {
    method: 'POST',
  })
}

export function chatStreamUrl(sample) {
  return '/api/chat/stream/' + encodeURIComponent(sample)
}

export function watchStreamUrl(sample) {
  return '/api/watch/stream/' + encodeURIComponent(sample)
}

export async function syncWatchDir(sample) {
  return requestJson('/api/watch/sync/' + encodeURIComponent(sample), {
    method: 'POST',
  })
}

export function exportPdfUrl(sample, round) {
  const q = round != null ? '?round=' + encodeURIComponent(round) : ''
  return `/api/export/${encodeURIComponent(sample)}/pdf${q}`
}

export function exportTexUrl(sample, round) {
  const q = round != null ? '?round=' + encodeURIComponent(round) : ''
  return `/api/export/${encodeURIComponent(sample)}/tex${q}`
}

export async function getDoctor() {
  if (isMockMode()) {
    return {
      ok: true,
      latex: { isMiKTeX: true, version: 'MiKTeX (Mock)', latexmk: { usable: true, version: 'Latexmk 4.88' } },
      poppler: { pdftoppm: 'pdftoppm.exe' },
      templates: ['ICLR2025', 'IEEE', 'CVPR2024', 'article', 'report', 'book', 'ctexart'],
    }
  }
  return requestJson('/api/doctor')
}
