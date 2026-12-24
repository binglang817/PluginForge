const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require('electron')
const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')

let mainWindow = null
let backendProcess = null
let backendInfo = null
let backendError = ''
let shuttingDown = false
const verifyWindows = new Set()

const APP_NAME = 'PluginForge 插件工坊'

function firstExisting(candidates) {
  for (const item of candidates) {
    try {
      if (item && fs.existsSync(item)) return item
    } catch (_) {}
  }
  return ''
}

// 插件页面/后端都在 plugins/<目录>：目录不存在就不显示；改 ui.js / backend.py 可热加载。
function resolvePluginsDir() {
  const candidates = [
    process.env.PF_PLUGINS_DIR,
    path.join(path.dirname(app.getPath('exe')), 'plugins'),
    app.getAppPath() ? path.join(app.getAppPath(), '..', 'plugin-forge', 'plugins') : '',
    app.getAppPath() ? path.join(app.getAppPath(), '..', '..', 'plugins') : '',
    path.join(__dirname, '..', '..', 'plugin-forge', 'plugins'),
  ]
  for (const dir of candidates) {
    try {
      if (dir && fs.statSync(dir).isDirectory()) return dir
    } catch (_) {}
  }
  return ''
}

function listPluginDirs() {
  const dir = resolvePluginsDir()
  if (!dir) return []
  try {
    return fs.readdirSync(dir, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name)
  } catch (_) {
    return []
  }
}

function listPluginManifests() {
  const dir = resolvePluginsDir()
  if (!dir) return []
  try {
    return fs.readdirSync(dir, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => {
        try {
          const raw = fs.readFileSync(path.join(dir, entry.name, 'manifest.json'), 'utf8').replace(/^\uFEFF/, '')
          const manifest = { ...JSON.parse(raw), dir: entry.name }
          if (!manifest.ui && fs.existsSync(path.join(dir, entry.name, 'ui.js'))) manifest.ui = 'ui.js'
          if (!manifest.style && fs.existsSync(path.join(dir, entry.name, 'style.css'))) manifest.style = 'style.css'
          return manifest
        } catch (_) {
          return null
        }
      })
      .filter((item) => item && item.id)
  } catch (_) {
    return []
  }
}

function readPluginSource(dir, file) {
  const rawRoot = resolvePluginsDir()
  if (!rawRoot) throw new Error('未找到 plugins 目录')
  const root = path.resolve(rawRoot)
  const base = path.resolve(root, String(dir || ''))
  const target = path.resolve(base, String(file || ''))
  if (!base.startsWith(root + path.sep) || !(target === base || target.startsWith(base + path.sep))) {
    throw new Error('非法插件文件路径')
  }
  return fs.readFileSync(target, 'utf8').replace(/^\uFEFF/, '')
}

function resolveRuntimeDir() {
  const candidates = [
    process.env.PF_RUNTIME,
    path.join(path.dirname(process.execPath), 'runtime'),
    process.resourcesPath ? path.join(process.resourcesPath, 'runtime') : '',
    process.resourcesPath ? path.join(process.resourcesPath, '..', 'runtime') : '',
    app.getAppPath() ? path.join(app.getAppPath(), '..', 'plugin-forge', 'runtime') : '',
    app.getAppPath() ? path.join(app.getAppPath(), '..', '..', 'runtime') : '',
    path.join(__dirname, '..', 'runtime'),
  ]
  for (const dir of candidates) {
    if (dir && fs.existsSync(path.join(dir, 'demucs', 'venv', 'Scripts', 'python.exe'))) return dir
  }
  return ''
}

function backendSpec() {
  const override = process.env.PF_BACKEND_EXE
  const exe = firstExisting([
    override,
    process.resourcesPath ? path.join(process.resourcesPath, 'backend', 'PluginForge.exe') : '',
    process.resourcesPath ? path.join(process.resourcesPath, '..', 'PluginForgeBackend.exe') : '',
    process.resourcesPath ? path.join(process.resourcesPath, '..', 'PluginForge.exe') : '',
    path.join(app.getAppPath(), 'backend', 'PluginForge.exe'),
    path.join(__dirname, '..', 'backend', 'PluginForge.exe'),
  ])
  if (exe) return { command: exe, args: ['--backend', '--port', '0'], cwd: path.dirname(exe) }

  // 开发模式：使用源码 Python 后端。
  const script = firstExisting([
    process.env.PF_BACKEND_SCRIPT,
    path.join(__dirname, '..', '..', 'plugin-forge', 'main.py'),
  ])
  if (script) {
    return {
      command: process.env.PF_PYTHON || 'python',
      args: [script, '--backend', '--port', '0'],
      cwd: path.dirname(script),
    }
  }
  return null
}

function startBackend() {
  return new Promise((resolve) => {
    const spec = backendSpec()
    if (!spec) {
      backendError = '找不到 Python 后端（PluginForge.exe --backend）'
      return resolve(null)
    }
    const runtime = resolveRuntimeDir()
    const env = { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUNBUFFERED: '1' }
    if (runtime) {
      env.PLUGINFORGE_DEMUCS_PYTHON = path.join(runtime, 'demucs', 'venv', 'Scripts', 'python.exe')
      env.TORCH_HOME = path.join(runtime, 'demucs', 'models', 'torch')
      env.PF_RUNTIME = runtime
    } else {
      env.PF_RUNTIME = ''
    }
    let proc
    try {
      proc = spawn(spec.command, spec.args, { cwd: spec.cwd, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] })
    } catch (error) {
      backendError = String(error && error.message ? error.message : error)
      return resolve(null)
    }
    backendProcess = proc
    let buffer = ''
    let settled = false
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true
        backendError = 'Python 后端启动超时'
        resolve(null)
      }
    }, 45000)
    proc.stdout.on('data', (chunk) => {
      buffer += chunk.toString('utf8')
      const lines = buffer.split(/\r?\n/)
      buffer = lines.pop() || ''
      for (const line of lines) {
        try {
          const info = JSON.parse(line)
          if (info.event === 'ready' && info.port) {
            backendInfo = { base: `http://127.0.0.1:${info.port}`, token: info.token }
            env.PF_BACKEND_INFO = JSON.stringify(backendInfo)
            if (!settled) {
              settled = true
              clearTimeout(timer)
              resolve(backendInfo)
            }
          }
        } catch (_) {}
      }
    })
    proc.stderr.on('data', (chunk) => {
      const text = chunk.toString('utf8').trim()
      if (text) console.error('[PluginForge backend]', text)
    })
    proc.on('exit', (code) => {
      backendProcess = null
      if (!shuttingDown && !backendInfo && !settled) {
        settled = true
        clearTimeout(timer)
        backendError = `Python 后端提前退出（${code}）`
        resolve(null)
      }
    })
    proc.on('error', (error) => {
      backendError = String(error && error.message ? error.message : error)
      if (!settled) {
        settled = true
        clearTimeout(timer)
        resolve(null)
      }
    })
  })
}

function stopBackend() {
  if (!backendProcess) return
  const proc = backendProcess
  backendProcess = null
  try {
    proc.kill()
  } catch (_) {}
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1180,
    height: 790,
    minWidth: 1040,
    minHeight: 680,
    center: true,
    backgroundColor: '#000000',
    title: APP_NAME,
    icon: path.join(__dirname, '..', 'assets', 'app.ico'),
    show: false,
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  })
  Menu.setApplicationMenu(null)
  mainWindow.once('ready-to-show', () => mainWindow.show())
  mainWindow.loadFile(path.join(__dirname, '..', 'renderer_dist', 'index.html'))
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url)
    return { action: 'deny' }
  })
  mainWindow.webContents.on('did-finish-load', () => {
    if (process.env.PF_SCREENSHOT) {
      setTimeout(async () => {
        try {
          const image = await mainWindow.webContents.capturePage()
          fs.writeFileSync(process.env.PF_SCREENSHOT, image.toPNG())
          console.log('PF_SCREENSHOT_SAVED ' + process.env.PF_SCREENSHOT)
        } catch (error) {
          console.log('PF_SCREENSHOT_ERROR ' + String(error))
        }
      }, Number(process.env.PF_DEBUG_DELAY || 3500))
    }
    if (process.env.PF_DEBUG_JS || process.env.PF_DEBUG_JS_FILE) {
      setTimeout(async () => {
        try {
          const code = process.env.PF_DEBUG_JS_FILE ? fs.readFileSync(process.env.PF_DEBUG_JS_FILE, 'utf8') : process.env.PF_DEBUG_JS
          const result = await mainWindow.webContents.executeJavaScript(code)
          console.log('PF_DEBUG_RESULT ' + JSON.stringify(result))
          if (process.env.PF_SCREENSHOT_AFTER) {
            await new Promise((resolve) => setTimeout(resolve, Number(process.env.PF_SCREENSHOT_AFTER_DELAY || 1500)))
            const image = await mainWindow.webContents.capturePage()
            fs.writeFileSync(process.env.PF_SCREENSHOT_AFTER, image.toPNG())
            console.log('PF_SCREENSHOT_AFTER_SAVED ' + process.env.PF_SCREENSHOT_AFTER)
          }
        } catch (error) {
          console.log('PF_DEBUG_ERROR ' + String(error))
        }
      }, Number(process.env.PF_DEBUG_DELAY || 3500))
    }
  })
  mainWindow.webContents.on('before-input-event', (event, input) => {
    if (input.key === 'F12') {
      mainWindow.webContents.toggleDevTools()
      event.preventDefault()
    }
  })
  mainWindow.on('closed', () => {
    mainWindow = null
  })
}

function registerIpc() {
  ipcMain.handle('pf:backend', () => ({ ...(backendInfo || { base: '', token: '' }), error: backendError }))
  ipcMain.handle('pf:open-file', async (_event, options = {}) => {
    const filters = Array.isArray(options.filters) ? options.filters : []
    const result = await dialog.showOpenDialog(mainWindow, {
      title: options.title || '选择文件',
      defaultPath: options.defaultPath || undefined,
      filters,
      properties: options.multiple ? ['openFile', 'multiSelections'] : ['openFile'],
    })
    return result.canceled ? [] : result.filePaths
  })
  ipcMain.handle('pf:open-directory', async (_event, options = {}) => {
    const result = await dialog.showOpenDialog(mainWindow, {
      title: options.title || '选择文件夹',
      defaultPath: options.defaultPath || undefined,
      properties: ['openDirectory', 'createDirectory'],
    })
    return result.canceled ? '' : result.filePaths[0] || ''
  })
  ipcMain.handle('pf:open-path', async (_event, target) => {
    if (!target) return '路径为空'
    return shell.openPath(String(target))
  })
  ipcMain.handle('pf:reveal-path', async (_event, target) => {
    if (target) shell.showItemInFolder(String(target))
  })
  ipcMain.handle('pf:open-external', async (_event, url) => {
    if (/^https?:\/\//i.test(String(url))) await shell.openExternal(String(url))
    return true
  })
  ipcMain.handle('pf:open-verify', async (_event, url) => {
    const target = String(url || '').trim()
    if (!/^https?:\/\//i.test(target)) return { ok: false, error: '验证地址无效', cookie: '' }
    return await new Promise((resolve) => {
      let settled = false
      const win = new BrowserWindow({
        width: 1120,
        height: 860,
        parent: mainWindow || undefined,
        autoHideMenuBar: true,
        title: '人机验证 · 完成验证后请关闭此窗口',
        webPreferences: {
          contextIsolation: true,
          nodeIntegration: false,
          sandbox: true,
          partition: 'persist:pf-verify',
        },
      })
      const ses = win.webContents.session
      let rateReloadTimer = null
      verifyWindows.add(win)
      const finish = async () => {
        if (settled) return
        settled = true
        if (rateReloadTimer) { clearTimeout(rateReloadTimer); rateReloadTimer = null }
        verifyWindows.delete(win)
        try {
          const cookies = await ses.cookies.get({})
          const cookie = cookies
            .filter((item) => item.value && /(^|\.)linovelib\.com$/i.test(item.domain || ''))
            .map((item) => `${item.name}=${item.value}`)
            .join('; ')
          resolve({ ok: true, cookie })
        } catch (err) {
          resolve({ ok: false, cookie: '', error: String(err && err.message ? err.message : err) })
        }
      }
      win.on('closed', finish)
      win.webContents.setWindowOpenHandler(({ url: nextUrl }) => {
        if (/^https?:\/\//i.test(nextUrl)) win.loadURL(nextUrl)
        return { action: 'deny' }
      })
      win.webContents.on('did-finish-load', async () => {
        if (win.isDestroyed()) return
        try {
          const text = await win.webContents.executeJavaScript(
            "document.title + '\\n' + (document.body ? document.body.innerText.slice(0, 4000) : '')"
          )
          if (/错误\s*1015|速率限制|rate\s*limit/i.test(String(text || ''))) {
            if (rateReloadTimer) clearTimeout(rateReloadTimer)
            rateReloadTimer = setTimeout(() => {
              rateReloadTimer = null
              if (!win.isDestroyed()) win.webContents.reload()
            }, 30000)
          }
        } catch (_) {}
      })
      win.loadURL(target).catch(() => {})
    })
  })
  ipcMain.handle('pf:close-verify', () => {
    for (const win of [...verifyWindows]) {
      if (!win.isDestroyed()) win.close()
    }
    return true
  })
  ipcMain.handle('pf:app-info', () => ({
    name: APP_NAME,
    version: app.getVersion(),
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
    packaged: app.isPackaged,
    pluginDirs: listPluginDirs(),
    pluginManifests: listPluginManifests(),
  }))
  ipcMain.handle('pf:plugin-source', (_e, dir, file) => {
    try { return { ok: true, text: readPluginSource(dir, file) } }
    catch (e) { return { ok: false, error: String((e && e.message) || e) } }
  })

  // ---------- 大肥鱼 Live2D 桌宠（DafeiyuPetLite）控制 ----------
  const petHomeDir = () => path.join(app.getPath('home'), '.dsh', 'live2d')
  const petDirCandidates = [
    process.env.PF_PET_DIR,
    path.join(path.dirname(app.getPath('exe')), 'plugins', 'live2d_pet'),
    app.getAppPath() ? path.join(app.getAppPath(), '..', '..', 'plugins', 'live2d_pet') : '',
    app.getAppPath() ? path.join(app.getAppPath(), '..', 'plugin-forge', 'plugins', 'live2d_pet') : '',
  ]
  const PET_DIR = petDirCandidates.find((dir) => {
    try { return !!dir && fs.existsSync(path.join(dir, 'DafeiyuPetLite.exe')) } catch (_) { return false }
  }) || ''
  const PET_EXE = PET_DIR ? path.join(PET_DIR, 'DafeiyuPetLite.exe') : ''
  const readJsonFile = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')) } catch (_) { return null } }
  const petDataRoot = () => path.join(app.getPath('appData'), 'dafeiyu-pet-lite')
  const petConfigFile = () => path.join(petDataRoot(), 'config.json')
  const petMessageFile = (name) => path.join(petHomeDir(), name)
  const resolvePetDsh = (config) => {
    const hasExplicit = Object.prototype.hasOwnProperty.call(config || {}, 'dshDir')
    const raw = hasExplicit ? String(config.dshDir || '').trim() : ''
    if (hasExplicit && !raw) return { path: '', dataDir: '', available: false, explicit: true }
    const displayPath = raw || String(process.env.DSH_HOME || '').trim() || path.join(app.getPath('home'), '.dsh')
    const clean = displayPath.replace(/[\\/]+$/, '')
    const dataDir = path.basename(clean).toLowerCase() === 'live2d' ? clean : path.join(clean, 'live2d')
    const available = hasExplicit
      ? fs.existsSync(dataDir)
      : (fs.existsSync(path.join(dataDir, 'status.json')) || fs.existsSync(path.join(dataDir, 'balance.json')))
    return { path: displayPath, dataDir, available, explicit: hasExplicit }
  }
  const writePetCommand = (cmd) => {
    const dir = petHomeDir()
    fs.mkdirSync(dir, { recursive: true })
    const id = Date.now() + '-' + Math.random().toString(36).slice(2, 8)
    fs.writeFileSync(petMessageFile('pet-command.json'), JSON.stringify({ id, at: Date.now(), ...(cmd || {}) }), 'utf8')
    return { ok: true, id }
  }
  const isPetRunning = () => {
    try {
      const out = require('node:child_process').execFileSync('tasklist', ['/FI', 'IMAGENAME eq DafeiyuPetLite.exe', '/NH'], { encoding: 'utf8', windowsHide: true })
      return /DafeiyuPetLite\.exe/i.test(out)
    } catch (_) { return false }
  }
  ipcMain.handle('pf:pet-state', () => {
    const config = readJsonFile(petConfigFile()) || {}
    const dsh = resolvePetDsh(config)
    return {
      running: isPetRunning(),
      status: dsh.available ? readJsonFile(path.join(dsh.dataDir, 'status.json')) : null,
      balance: dsh.available ? readJsonFile(path.join(dsh.dataDir, 'balance.json')) : null,
      info: readJsonFile(petMessageFile('pet-info.json')),
      config,
      dsh,
    }
  })
  ipcMain.handle('pf:pet-command', (_e, cmd) => {
    try {
      return writePetCommand(cmd)
    } catch (e) { return { ok: false, error: String((e && e.message) || e) } }
  })
  ipcMain.handle('pf:pet-set-dsh', (_e, value) => {
    try {
      const dir = String(value || '').trim()
      const config = readJsonFile(petConfigFile()) || {}
      config.dshDir = dir
      fs.mkdirSync(petDataRoot(), { recursive: true })
      fs.writeFileSync(petConfigFile(), JSON.stringify(config, null, 2), 'utf8')
      const dsh = resolvePetDsh(config)
      if (isPetRunning()) writePetCommand({ type: 'dsh-path', path: dir })
      return { ok: true, dsh }
    } catch (e) { return { ok: false, error: String((e && e.message) || e) } }
  })
  ipcMain.handle('pf:pet-pick-dsh', async () => {
    const r = await dialog.showOpenDialog(mainWindow, {
      title: '选择 DSH 数据目录（.dsh 或其 live2d 子目录）',
      properties: ['openDirectory'],
    })
    return r.canceled ? '' : (r.filePaths && r.filePaths[0]) || ''
  })
  ipcMain.handle('pf:pet-launch', () => {
    try {
      if (!PET_EXE || !fs.existsSync(PET_EXE)) return { ok: false, error: '找不到 Live2D 桌宠插件（plugins\\live2d_pet）' }
      require('node:child_process').spawn(PET_EXE, [], { cwd: PET_DIR, detached: true, stdio: 'ignore' }).unref()
      return { ok: true }
    } catch (e) { return { ok: false, error: String((e && e.message) || e) } }
  })
  ipcMain.handle('pf:pet-pick-model', async () => {
    const r = await dialog.showOpenDialog(mainWindow, {
      title: '选择 Live2D 模型（.model3.json）',
      properties: ['openFile'],
      filters: [{ name: 'Live2D model3.json', extensions: ['json'] }],
    })
    return r.canceled ? '' : (r.filePaths && r.filePaths[0]) || ''
  })
}

app.setAppUserModelId('PluginForge.Electron')
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion')
// 发布版把 Chromium 的 localStorage、缓存和 WebEngine 数据全部放到安装目录的 data，
// 不再写入 C:\Users\...\AppData。
if (app.isPackaged) {
  try {
    const portableData = path.join(path.dirname(process.execPath), 'data', 'electron-profile')
    fs.mkdirSync(portableData, { recursive: true })
    app.setPath('userData', portableData)
  } catch (_) {}
}
const gotLock = app.requestSingleInstanceLock()
if (!gotLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore()
      mainWindow.focus()
    }
  })
  app.whenReady().then(async () => {
    app.setAppUserModelId('PluginForge.Electron')
    registerIpc()
    await startBackend()
    createWindow()
  })
  app.on('window-all-closed', () => {
    app.quit()
  })
  app.on('before-quit', () => {
    shuttingDown = true
    stopBackend()
  })
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
}
