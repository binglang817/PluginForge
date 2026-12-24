// 大肥鱼 Live2D 桌宠 lite —— Electron 主进程
// 只做三件事：开透明的桌面小窗、本地静态文件服务（含 model3.json 的动作/表情注入）、窗口拖动/甩抛物理。
import { app, BrowserWindow, ipcMain, screen, Menu, dialog } from 'electron'
import path from 'node:path'
import fs from 'node:fs'
import http from 'node:http'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

// 插件自带的模型位于 live2d_pet/model；兼容仍在使用旧外部目录的配置。
const BUNDLED_MODEL = path.resolve(__dirname, '..', '..', 'model', '大肥鱼.model3.json')
const DEFAULT_MODEL = BUNDLED_MODEL
const DEFAULTS = { width: 240, height: 448, x: null, y: null } // 缩小版（原 300×560）

let win = null
let cfg = null
let cfgFile = ''
let server = null
let port = 0
let dragState = null
let dragTimer = null
let inertiaTimer = null

function loadCfg() {
  cfgFile = path.join(app.getPath('userData'), 'config.json')
  let raw = {}
  try { raw = JSON.parse(fs.readFileSync(cfgFile, 'utf8')) } catch {}
  cfg = { ...DEFAULTS, model: DEFAULT_MODEL, ...raw }
  // (原先 300×560 → 240×448 的迁移会误伤 '大' 预设，已去掉)
  if (!fs.existsSync(cfg.model)) cfg.model = DEFAULT_MODEL
  if (!Number.isFinite(cfg.width) || cfg.width < 60) cfg.width = DEFAULTS.width
  if (!Number.isFinite(cfg.height) || cfg.height < 100) cfg.height = DEFAULTS.height
  return cfg
}
function saveCfg() {
  try {
    fs.mkdirSync(path.dirname(cfgFile), { recursive: true })
    fs.writeFileSync(cfgFile, JSON.stringify(cfg, null, 2), 'utf8')
  } catch {}
}

// DSH 是可选的：路径可由插件面板配置（.dsh 目录或其 live2d 子目录）。
function getDshDataDir() {
  if (!cfg) return ''
  const hasExplicit = Object.prototype.hasOwnProperty.call(cfg, 'dshDir')
  const raw = hasExplicit ? String(cfg.dshDir || '').trim() : ''
  let root = raw
  if (!hasExplicit) root = String(process.env.DSH_HOME || '').trim() || path.join(app.getPath('home'), '.dsh')
  if (!root) return ''
  const clean = root.replace(/[\\/]+$/, '')
  return path.basename(clean).toLowerCase() === 'live2d' ? clean : path.join(clean, 'live2d')
}
function dshAvailable() {
  const dir = getDshDataDir()
  if (!dir) return false
  return fs.existsSync(path.join(dir, 'status.json')) || fs.existsSync(path.join(dir, 'balance.json'))
}
function readDshJson(name) {
  const dir = getDshDataDir()
  if (!dir) return null
  try { return JSON.parse(fs.readFileSync(path.join(dir, name), 'utf8')) } catch { return null }
}

// ---------- 模型文件：读原 model3.json，把 Animation 的动作、Exp3 的表情注入 FileReferences ----------
// 原始 公皮 model3.json 没有 Motions/Expressions 段（VTube Studio 按目录扫描），这里按老桌宠同样的规则补上。
function patchedModelObject() {
  const raw = JSON.parse(fs.readFileSync(cfg.model, 'utf8'))
  const dir = path.dirname(cfg.model)
  const fr = raw.FileReferences || (raw.FileReferences = {})
  const expressions = []
  for (const sub of ['Exp3', 'Expressions', 'expressions']) {
    let files
    try { files = fs.readdirSync(path.join(dir, sub)).filter((f) => f.endsWith('.exp3.json')).sort() } catch { continue }
    for (const f of files) expressions.push({ Name: f.replace('.exp3.json', ''), File: `${sub}/${f}` })
  }
  if (expressions.length) fr.Expressions = expressions
  const motions = {}
  for (const sub of ['Animation', 'Motions', 'motions']) {
    let files
    try { files = fs.readdirSync(path.join(dir, sub)).filter((f) => f.endsWith('.motion3.json')).sort() } catch { continue }
    for (const f of files) {
      const group = /^idle/i.test(f) ? 'Idle' : 'Action'
      ;(motions[group] ||= []).push({ File: `${sub}/${f}`, FadeInTime: 0.4, FadeOutTime: 0.4 })
    }
  }
  if (Object.keys(motions).length) fr.Motions = motions
  return raw
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
  '.wasm': 'application/wasm',
  '.motion3.json': 'application/json; charset=utf-8',
}

function sendJson(res, obj) {
  const body = Buffer.from(JSON.stringify(obj), 'utf8')
  res.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'content-length': body.length })
  res.end(body)
}
function sendFile(res, file) {
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); res.end('not found'); return }
    const ext = path.extname(file).toLowerCase()
    res.writeHead(200, { 'content-type': MIME[ext] || 'application/octet-stream', 'cache-control': 'no-cache' })
    res.end(data)
  })
}

function startServer() {
  return new Promise((resolve) => {
    server = http.createServer((req, res) => {
      try {
        const u = new URL(req.url, 'http://127.0.0.1')
        let p
        try { p = decodeURIComponent(u.pathname) } catch { p = u.pathname }
        if (p === '/api/meta') {
          const m = patchedModelObject()
          const exps = {}
          for (const e of (m.FileReferences.Expressions || [])) exps[e.Name] = e.File
          const motions = {}
          for (const [g, arr] of Object.entries(m.FileReferences.Motions || {})) motions[g] = arr.map((x) => x.File)
          sendJson(res, { expressions: exps, motions, model: path.basename(cfg.model) })
          return
        }
        if (p === '/api/status') {
          sendJson(res, readDshJson('status.json'))
          return
        }
        if (p === '/' || p === '') { res.writeHead(302, { location: '/app/index.html' }); res.end(); return }
        let file = null
        if (p === '/model/' + path.basename(cfg.model)) {
          const body = Buffer.from(JSON.stringify(patchedModelObject()), 'utf8')
          res.writeHead(200, { 'content-type': 'application/json; charset=utf-8', 'content-length': body.length })
          res.end(body)
          return
        }
        if (p.startsWith('/model/')) file = path.join(path.dirname(cfg.model), p.slice('/model/'.length))
        else if (p.startsWith('/vendor/')) file = path.join(__dirname, 'vendor', p.slice('/vendor/'.length))
        else if (p.startsWith('/app/')) file = path.join(__dirname, p.slice('/app/'.length))
        if (!file) { res.writeHead(404); res.end('not found'); return }
        const root = p.startsWith('/model/') ? path.dirname(cfg.model) : __dirname
        const abs = path.resolve(file)
        if (!abs.startsWith(path.resolve(root))) { res.writeHead(403); res.end('forbidden'); return }
        sendFile(res, abs)
      } catch (e) {
        res.writeHead(500); res.end(String(e && e.message))
      }
    })
    server.listen(0, '127.0.0.1', () => {
      port = server.address().port
      resolve(port)
    })
  })
}

function defaultPos() {
  const wa = screen.getPrimaryDisplay().workArea
  return { x: wa.x + wa.width - cfg.width - 24, y: wa.y + wa.height - cfg.height - 8 }
}

function createWindow() {
  const wa = screen.getPrimaryDisplay().workArea
  let x = Number.isFinite(cfg.x) ? cfg.x : null
  let y = Number.isFinite(cfg.y) ? cfg.y : null
  if (x === null || y === null) { const d = defaultPos(); x = d.x; y = d.y }
  // 把窗口夹回可见范围内，避免上次拖出屏幕
  x = Math.min(Math.max(x, wa.x - cfg.width + 60), wa.x + wa.width - 60)
  y = Math.min(Math.max(y, wa.y - cfg.height + 60), wa.y + wa.height - 60)
  win = new BrowserWindow({
    width: cfg.width, height: cfg.height, x: Math.round(x), y: Math.round(y),
    transparent: true, frame: false, resizable: false, hasShadow: false,
    alwaysOnTop: true, skipTaskbar: true, focusable: true, show: false,
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: false },
  })
  win.setAlwaysOnTop(true, 'screen-saver')
  win.setMenuBarVisibility(false)
  win.once('ready-to-show', () => { win.show(); win.setAlwaysOnTop(true, 'screen-saver') })
  win.on('closed', () => { win = null })
  win.webContents.on('did-finish-load', () => {
    if (hitOverlayOn && win && !win.isDestroyed()) win.webContents.send('pet:hit-overlay', true)
  })
  win.loadURL(`http://127.0.0.1:${port}/app/index.html`)
  return win
}

function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }

// ---------- 窗口拖动 + 甩抛惯性 ----------
function stopInertia() { if (inertiaTimer) { clearInterval(inertiaTimer); inertiaTimer = null } }

function startInertia(vx, vy) {
  stopInertia()
  let last = Date.now()
  inertiaTimer = setInterval(() => {
    if (!win || win.isDestroyed()) { stopInertia(); return }
    const now = Date.now()
    const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000))
    last = now
    const [wx, wy] = win.getPosition()
    let x = wx + vx * dt
    let y = wy + vy * dt
    const disp = screen.getDisplayNearestPoint({ x: Math.round(x + cfg.width / 2), y: Math.round(y + cfg.height / 2) })
    const wa = disp.workArea
    let hit = 0
    if (x < wa.x) { x = wa.x; if (vx < 0) { hit = Math.max(hit, Math.abs(vx)); vx = -vx * 0.55 } }
    if (x + cfg.width > wa.x + wa.width) { x = wa.x + wa.width - cfg.width; if (vx > 0) { hit = Math.max(hit, Math.abs(vx)); vx = -vx * 0.55 } }
    if (y < wa.y) { y = wa.y; if (vy < 0) { hit = Math.max(hit, Math.abs(vy)); vy = -vy * 0.55 } }
    if (y + cfg.height > wa.y + wa.height) { y = wa.y + wa.height - cfg.height; if (vy > 0) { hit = Math.max(hit, Math.abs(vy)); vy = -vy * 0.55 } }
    vx *= Math.pow(0.985, dt * 60)
    vy *= Math.pow(0.985, dt * 60)
    win.setPosition(Math.round(x), Math.round(y))
    if (hit > 80 && win.webContents && !win.webContents.isDestroyed()) {
      win.webContents.send('pet:bounce', { strength: Math.min(1, hit / 1600) })
    }
    if (Math.abs(vx) < 25 && Math.abs(vy) < 25) { stopInertia(); saveWinPos() }
  }, 16)
}

function saveWinPos() {
  if (!win || win.isDestroyed()) return
  const [x, y] = win.getPosition()
  cfg.x = x; cfg.y = y
  saveCfg()
}

async function chooseModel() {
  if (!win) return
  const r = await dialog.showOpenDialog(win, {
    title: '选择一个 Live2D 模型（.model3.json）',
    properties: ['openFile'],
    filters: [{ name: 'Live2D model3.json', extensions: ['json'] }],
  })
  if (!r.canceled && r.filePaths && r.filePaths[0]) {
    cfg.model = r.filePaths[0]
    saveCfg()
    win.webContents.reload()
  }
}

function spawnAnother() {
  // 再开一只：用独立 userData 目录起一个新进程，单实例锁互不影响
  const dir = app.getPath('userData') + '-2'
  try {
    spawn(process.execPath, ['--user-data-dir=' + dir], { detached: true, stdio: 'ignore' }).unref()
  } catch {}
}

function showBalance() {
  if (!win) return
  try {
    const b = readDshJson('balance.json')
    if (!b || !b.ok) throw new Error('no data')
    const fmt = (arr) => (arr || []).map((w) => `${w.currency === 'CNY' ? '¥' : '$'}${w.balance}`).join(' / ')
    const parts = []
    if (b.wallets && b.wallets.length) parts.push('余额 ' + fmt(b.wallets))
    if (b.bonusWallets && b.bonusWallets.length) parts.push('赠金 ' + fmt(b.bonusWallets))
    win.webContents.send('pet:balance', parts.join('，') || '余额为空')
  } catch {
    win.webContents.send('pet:balance', '余额还没取到…')
  }
}

function showMenu() {
  if (!win) return
  const items = [
    { label: '回到右下角', click: () => { stopInertia(); const d = defaultPos(); win.setPosition(d.x, d.y); saveWinPos() } },
    { label: '再来一只', click: () => spawnAnother() },
    { label: '换个模型…', click: () => chooseModel() },
  ]
  if (dshAvailable()) items.push({ label: '看看余额', click: () => showBalance() })
  items.push({ type: 'separator' }, { label: '退出桌宠', click: () => app.quit() })
  const menu = Menu.buildFromTemplate(items)
  menu.popup({ window: win })
}

function setupIpc() {
  ipcMain.handle('pet:get-config', () => ({
    modelUrl: '/model/' + encodeURIComponent(path.basename(cfg.model)),
    width: cfg.width, height: cfg.height,
  }))
  ipcMain.handle('pet:read-status', () => {
    return readDshJson('status.json')
  })

  ipcMain.on('pet:pointer-down', (_e, p) => {
    if (!win || win.isDestroyed()) return
    if (p && p.button === 2) { showMenu(); return }
    stopInertia()
    const cur = screen.getCursorScreenPoint()
    const [wx, wy] = win.getPosition()
    dragState = { offX: cur.x - wx, offY: cur.y - wy, startX: cur.x, startY: cur.y, startAt: Date.now(), samples: [{ t: Date.now(), x: cur.x, y: cur.y }] }
    if (dragTimer) clearInterval(dragTimer)
    dragTimer = setInterval(() => {
      if (!dragState || !win || win.isDestroyed()) return
      const c = screen.getCursorScreenPoint()
      win.setPosition(Math.round(c.x - dragState.offX), Math.round(c.y - dragState.offY))
      const t = Date.now()
      dragState.samples.push({ t, x: c.x, y: c.y })
      if (dragState.samples.length > 40) dragState.samples.shift()
      const n = dragState.samples.length
      if (n >= 2) {
        const a = dragState.samples[n - 2], b = dragState.samples[n - 1]
        const dt = Math.max(1, b.t - a.t)
        const vx0 = ((b.x - a.x) / dt) * 1000
        const vy0 = ((b.y - a.y) / dt) * 1000
        // 记住最近一次「真的在动」的速度：松手事件可能晚到几十到几百毫秒
        if (Math.hypot(vx0, vy0) > 60) { dragState.flickVx = vx0; dragState.flickVy = vy0; dragState.flickAt = t }
      }
    }, 16)
  })

  ipcMain.on('pet:pointer-up', () => {
    if (dragTimer) { clearInterval(dragTimer); dragTimer = null }
    const d = dragState
    dragState = null
    if (!d || !win || win.isDestroyed()) return
    const c = screen.getCursorScreenPoint()
    const dist = Math.hypot(c.x - d.startX, c.y - d.startY)
    const held = Date.now() - d.startAt
    if (dist < 5 && held < 400) {
      const [wx, wy] = win.getPosition()
      if (win.webContents) win.webContents.send('pet:click', { x: c.x - wx, y: c.y - wy })
      return
    }
    // 松手即停：不做惯性 / 甩抛
    saveWinPos()
  })

  ipcMain.on('pet:context-menu', () => showMenu())
}

// ---------- 控制面板（PluginForge 插件）的「命令文件」轮询 ----------
const CMD_FILE = path.join(app.getPath('home'), '.dsh', 'live2d', 'pet-command.json')
const INFO_FILE = path.join(app.getPath('home'), '.dsh', 'live2d', 'pet-info.json')
let lastCmdId = ''
let hitOverlayOn = false

function writePetInfo() {
  try {
    fs.mkdirSync(path.dirname(INFO_FILE), { recursive: true })
    fs.writeFileSync(INFO_FILE, JSON.stringify({ pid: process.pid, model: cfg.model, width: cfg.width, height: cfg.height, at: Date.now() }), 'utf8')
  } catch {}
}

function handlePetCommand(c) {
  if (!c || !c.type) return
  switch (c.type) {
    case 'say': if (win && c.text) win.webContents.send('pet:say', String(c.text)); break
    case 'expression': if (win && c.name) win.webContents.send('pet:expression', String(c.name)); break
    case 'pose': if (win && c.name) win.webContents.send('pet:pose', String(c.name)); break
    case 'reset-position': { stopInertia(); if (win) { const d = defaultPos(); win.setPosition(d.x, d.y); saveWinPos() } break }
    case 'hide': if (win) win.hide(); break
    case 'show': if (win) win.show(); break
    case 'quit': app.quit(); break
    case 'hit-overlay': {
      hitOverlayOn = !!c.on
      if (win && !win.isDestroyed()) win.webContents.send('pet:hit-overlay', hitOverlayOn)
      break
    }
    case 'size': {
      const w = Number(c.width), h = Number(c.height)
      if (Number.isFinite(w) && Number.isFinite(h) && w >= 80 && h >= 120) {
        cfg.width = Math.round(w); cfg.height = Math.round(h); saveCfg()
        // 不 reload：渲染进程监听 resize，自己重算适配
        if (win) {
          try { win.setResizable(true); win.setMinimumSize(80, 120); win.setSize(cfg.width, cfg.height) } catch {}
        }
        writePetInfo()
      }
      break
    }
    case 'model': {
      if (c.path && fs.existsSync(c.path)) {
        cfg.model = String(c.path); saveCfg(); writePetInfo()
        if (win) win.webContents.reload()
      }
      break
    }
    case 'dsh-path': {
      cfg.dshDir = String(c.path || '').trim()
      saveCfg()
      break
    }
  }
}

function startCommandLoop() {
  writePetInfo()
  // 跳过上次遗留的命令（否则刚启动就会重放 quit / size 等旧命令）
  try { const c = JSON.parse(fs.readFileSync(CMD_FILE, 'utf8')); if (c && c.id) lastCmdId = c.id } catch {}
  setInterval(() => {
    try {
      const c = JSON.parse(fs.readFileSync(CMD_FILE, 'utf8'))
      if (!c || !c.id || c.id === lastCmdId) return
      lastCmdId = c.id
      handlePetCommand(c)
    } catch {}
  }, 400)
}

// 全局光标广播：窗口外的鼠标位置也要能驱动视线（渲染器的 pointermove 只在窗口内有事件）
function startCursorLoop() {
  setInterval(() => {
    try {
      if (!win || win.isDestroyed() || !win.isVisible()) return
      const c = screen.getCursorScreenPoint()
      const b = win.getBounds()
      win.webContents.send('pet:cursor', { x: c.x - b.x, y: c.y - b.y, w: b.width, h: b.height })
    } catch {}
  }, 50)
}

// ---------- 启动 ----------
const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => { if (win) { win.show(); win.focus() } })
  app.whenReady().then(async () => {
    loadCfg()
    await startServer()
    createWindow()
    setupIpc()
    startCommandLoop()
    startCursorLoop()
  })
  app.on('window-all-closed', () => app.quit())
}
