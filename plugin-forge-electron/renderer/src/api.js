let backend = null
let appDataDir = ''

export class JobCancelled extends Error {
  constructor(message = '已停止') {
    super(message)
    this.name = 'JobCancelled'
  }
}

export async function initBackend() {
  if (backend) return backend
  backend = await window.pf.backend()
  if (!backend || !backend.base) {
    throw new Error((backend && backend.error) || '无法连接 Python 后端')
  }
  try {
    const health = await api('/api/health')
    appDataDir = health.data_dir || ''
    if (appDataDir) globalThis.__PF_DATA_DIR = appDataDir
  } catch (_) {}
  return backend
}

export function dataDir() {
  // 数据目录以 /api/health 返回值为准；不要在渲染层写死任一安装位置。
  return appDataDir || globalThis.__PF_DATA_DIR || ''
}

export function joinPath(...parts) {
  return parts.filter(Boolean).join('\\').replace(/\\+/g, '\\')
}

export async function api(path, options = {}) {
  if (!backend) await initBackend()
  const headers = { 'Content-Type': 'application/json', 'X-PF-Token': backend.token }
  const response = await fetch(backend.base + path, {
    method: options.method || 'GET',
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  })
  let data = null
  try {
    data = await response.json()
  } catch (_) {}
  if (!response.ok) throw new Error((data && data.error) || `请求失败：${response.status}`)
  return data
}

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

export async function cancelJob(jobId) {
  if (!jobId) return
  try {
    await api(`/api/job/${jobId}/cancel`, { method: 'POST', body: {} })
  } catch (_) {}
}

export async function runJob(path, body, onTick) {
  const { job } = await api(path, { method: 'POST', body })
  for (let i = 0; i < 100000; i += 1) {
    const state = await api(`/api/job/${job}`)
    if (onTick) onTick(state)
    if (state.state === 'done') return state.result
    if (state.state === 'error') throw new Error(state.error || '任务失败')
    if (state.state === 'cancelled') throw new JobCancelled('已停止')
    await sleep(250)
  }
  throw new Error('任务等待超时')
}

export async function loadSettings() {
  try {
    return await api('/api/settings')
  } catch (_) {
    return {}
  }
}

export async function saveSetting(key, value) {
  try {
    await api('/api/settings', { method: 'POST', body: { [key]: value } })
  } catch (_) {}
}

export function fmtSize(value) {
  let size = Number(value || 0)
  if (size <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let unit = 0
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024
    unit += 1
  }
  return unit === 0 ? `${Math.round(size)} B` : `${size.toFixed(2)} ${units[unit]}`
}

export function fmtDuration(seconds) {
  const total = Math.floor(Number(seconds || 0))
  if (!total || total < 0) return '--:--'
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`
}

export function basename(path) {
  return String(path || '').split(/[\\/]/).filter(Boolean).pop() || ''
}

export function useLocal(key, fallback) {
  try {
    const raw = localStorage.getItem('pf.' + key)
    return raw === null ? fallback : JSON.parse(raw)
  } catch (_) {
    return fallback
  }
}

export function saveLocal(key, value) {
  try {
    localStorage.setItem('pf.' + key, JSON.stringify(value))
  } catch (_) {}
}
