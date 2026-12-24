// live2d-pet-bridge —— 观察 DSH 会话事件，把「现在在干什么」压成一份状态文件。
//
// 输出：~/.dsh/live2d/status.json（原子写：tmp → rename）
// 桌面小窗（DafeiyuPetLite）每 500ms 读这个文件，驱动气泡 / 表情 / 姿势。
//
// 状态：thinking / working / result / waiting / success / error，null = 空闲。
//   turn/start → thinking    tool/call → working（ask_user_question → waiting）
//   tool/result → result     turn/end: completed → success，error/max-tokens/timeout → error，blocked → waiting
//   终态保留 60 秒后清除。
// 只观察，不改流程：任何异常都在本插件内部吞掉。

import { mkdirSync, renameSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

export const name = 'live2d-pet-bridge'
// 只监听事件，不注入服务
export const inject = []

const DIR = join(homedir(), '.dsh', 'live2d')
const FILE = join(DIR, 'status.json')
const TMP = join(DIR, 'status.json.tmp')
const STATES = ['thinking', 'working', 'result', 'waiting', 'success', 'error']
const PRIORITY = { waiting: 60, error: 50, working: 40, thinking: 30, result: 25, success: 20 }
const TERMINAL_KEEP_MS = 60 * 1000

function sidOf(session) {
  return String(session?.header?.id || session?.id || 'unknown')
}

function turnEndState(kind) {
  if (kind === 'completed') return 'success'
  if (kind === 'error' || kind === 'max-tokens' || kind === 'timeout') return 'error'
  if (kind === 'blocked') return 'waiting'
  return null
}

export function apply(ctx) {
  /** sid → { state, seq, task, tool, ts } */
  const sessions = new Map()
  const timers = new Map()
  let writeTimer = 0
  let lastPayload = ''

  function writeNow() {
    writeTimer = 0
    try {
      let pick = null
      for (const [sid, e] of sessions) {
        if (!pick || PRIORITY[e.state] > PRIORITY[pick.state] ||
          (PRIORITY[e.state] === PRIORITY[pick.state] && e.ts > pick.ts)) {
          pick = { ...e, sid }
        }
      }
      const payload = {
        ok: true,
        v: 2,
        at: Date.now(),
        state: pick ? pick.state : null,
        task: pick ? pick.task : null,
        tool: pick ? pick.tool : null,
        session: pick ? pick.sid : null,
        states: STATES,
      }
      const json = JSON.stringify(payload)
      if (json === lastPayload) return
      lastPayload = json
      mkdirSync(DIR, { recursive: true })
      writeFileSync(TMP, json, 'utf8')
      renameSync(TMP, FILE)
    } catch (e) {
      try { console.log('[live2d-pet-bridge] 写状态失败：' + (e && e.message)) } catch {}
    }
  }

  function scheduleWrite() {
    if (writeTimer) return
    writeTimer = setTimeout(writeNow, 80)
    if (writeTimer.unref) writeTimer.unref()
  }

  function clearTerminalTimer(sid) {
    const t = timers.get(sid)
    if (t) { clearTimeout(t); timers.delete(sid) }
  }

  function scheduleTerminalCleanup(sid) {
    if (timers.has(sid)) return
    const t = setTimeout(() => {
      timers.delete(sid)
      const e = sessions.get(sid)
      if (e && (e.state === 'success' || e.state === 'error')) {
        sessions.delete(sid)
        scheduleWrite()
      }
    }, TERMINAL_KEEP_MS)
    if (t.unref) t.unref()
    timers.set(sid, t)
  }

  function onEvent(session, event) {
    if (!event || !event.type) return
    const sid = sidOf(session)
    const type = event.type
    const seq = Number(event.seq || 0)
    let next = null
    let tool

    switch (type) {
      case 'turn/start':
        next = 'thinking'
        break
      case 'tool/call': {
        const name = String(event?.data?.name || event?.data?.toolName || '')
        next = name === 'ask_user_question' ? 'waiting' : 'working'
        tool = name || null
        break
      }
      case 'tool/result':
        next = 'result'
        break
      case 'turn/end':
        next = turnEndState(String(event?.data?.reason?.kind || ''))
        break
      default:
        return
    }

    if (!next) {
      clearTerminalTimer(sid)
      if (sessions.delete(sid)) scheduleWrite()
      return
    }

    const prev = sessions.get(sid)
    sessions.set(sid, {
      state: next,
      seq,
      task: prev ? prev.task : null,
      tool: tool !== undefined ? tool : (prev ? prev.tool : null),
      ts: Date.now(),
    })
    if (next === 'success' || next === 'error') scheduleTerminalCleanup(sid)
    else clearTerminalTimer(sid)
    scheduleWrite()
  }

  ctx.on('session/event', (session, event) => {
    try { onEvent(session, event) } catch (e) {
      try { console.log('[live2d-pet-bridge] 事件处理异常：' + (e && e.message)) } catch {}
    }
  })

  ctx.on('session/disposed', (session) => {
    try {
      const sid = sidOf(session)
      clearTerminalTimer(sid)
      if (sessions.delete(sid)) scheduleWrite()
    } catch {}
  })

  // ---------- 余额：用 DSH 的 deepseekAccount 服务取钱包，写 balance.json 给桌宠看 ----------
  let balanceTimer = 0
  async function refreshBalance() {
    try {
      const acc = typeof ctx.get === 'function' ? ctx.get('deepseekAccount') : undefined
      if (!acc || typeof acc.getBalance !== 'function') return
      // 与 DSH 前端 accountClientMetadata 一致：timezoneOffsetSeconds = -getTimezoneOffset()*60（东八区为 +28800）
      const tz = -new Date().getTimezoneOffset() * 60
      const client = { version: '0.3.0-rc.3', locale: 'zh-CN', timezoneOffsetSeconds: tz }
      const out = { ok: false, at: Date.now() }
      const res = await acc.getBalance(client)
      if (res && res.status === 'ready') {
        out.ok = true
        out.wallets = res.value || []
        out.bonusWallets = res.bonusWallets || []
      } else {
        out.raw = res === null ? 'null' : (res && res.status) || typeof res
      }
      mkdirSync(DIR, { recursive: true })
      writeFileSync(join(DIR, 'balance.json'), JSON.stringify(out), 'utf8')
    } catch (e) {
      try { console.log('[live2d-pet-bridge] 查余额失败：' + (e && e.message)) } catch {}
    }
  }
  refreshBalance()
  balanceTimer = setInterval(refreshBalance, 5 * 60 * 1000)
  if (balanceTimer.unref) balanceTimer.unref()

  ctx.on('dispose', () => {
    try {
      for (const t of timers.values()) clearTimeout(t)
      timers.clear()
      if (writeTimer) clearTimeout(writeTimer)
      if (balanceTimer) clearInterval(balanceTimer)
      sessions.clear()
    } catch {}
  })
}
