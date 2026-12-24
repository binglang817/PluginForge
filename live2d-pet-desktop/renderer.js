// 大肥鱼 Live2D 桌宠 lite —— 渲染进程（全新实现）
// 用 pixi.js + untitled-pixi-live2d-engine + Cubism Core 直接渲染大肥鱼模型；
// 状态来自 DSH 桥接插件写的 ~/.dsh/live2d/status.json。
import * as PIXI from 'pixi.js'
import { Live2DPlugin, Live2DModel } from 'untitled-pixi-live2d-engine/cubism'

PIXI.extensions.add(Live2DPlugin)

const bubbleEl = document.getElementById('bubble')
const fxEl = document.getElementById('fx')

// ---------- 台词表（沿用大肥鱼的性格） ----------
const PHRASES = {
  idle: ['在的呀。', '嗯？叫我吗？', '我在这儿哦。', '咦，你来了呀。', '今天也要加油鸭。', '有点困了…'],
  thinking: ['让我想想……', '嗯…脑袋转一下。', '唔，先理一理。', '等一下下，在想呢。', '这个…有点绕。', '再给我两秒。', '脑子在转呢。', '先别催呀。'],
  working: ['在做了在做了。', '手上正忙着呢。', '这一步交给我。', '马上就好哦。', '嘿咻…', '交给我，别看着啦。', '正在敲敲打打。', '进度条在动哦。', '快好了快好了。', '两只手都占着呢。'],
  waiting: ['要你点个头才行呀。', '这里得你确认一下。', '你看这样可以吗？', '等你一下下。', '唔…卡在这里了。', '你确认一下嘛。', '点头我就继续。', '这个要你拍板。'],
  success: ['做好啦！', '搞定～', '收工收工。', '你看，完成啦。', '嘿嘿，拿下。', '成了成了！', '完美收工。', '快夸我。'],
  error: ['呜…出了点状况。', '这里卡住了呢。', '要重来一次吗？', '坏了坏了。', '刚才那步出错啦。', '要不要再试一次？', '哪里不对呢…', '先停下看看。'],
  result: ['这一步完事啦。', '嗯，有结果了。'],
  head: ['头发要乱啦。', '摸头会变笨的。', '别一直摸呀…', '嘿嘿，舒服。', '再摸就咬你哦。'],
  chest: ['衣服要皱了啦。', '别一直戳这里…', '这里不行哦。'],
  skirt: ['裙子！裙子！', '风、风要吹起来了——', '快放下来啦。'],
  legs: ['痒…别摸腿。', '腿腿不是玩具哦。', '再摸就踢你了。'],
  tail: ['尾巴……别拉呀。', '尾巴不是玩具哦！', '唔…别碰尾巴。', '尾巴滑溜溜的，别乱摸。', '再摸尾巴就拍你哦！'],
  foot: ['鞋子会掉的！', '脚、脚底不行…', '凉凉的。'],
  hand: ['手在这里哦。', '要牵手吗？', '别捏啦。'],
}
const lastPhrase = {}
function pickPhrase(key) {
  const list = PHRASES[key] || PHRASES.idle
  let s = list[Math.floor(Math.random() * list.length)]
  if (list.length > 1 && s === lastPhrase[key]) s = list[(list.indexOf(s) + 1) % list.length]
  lastPhrase[key] = s
  return s
}

// ---------- 启动 pixi ----------
const app = new PIXI.Application()
await app.init({
  backgroundAlpha: 0,
  antialias: true,
  autoDensity: true,
  resolution: Math.min(window.devicePixelRatio || 1, 2),
  width: window.innerWidth,
  height: window.innerHeight,
})
document.getElementById('stage').appendChild(app.canvas)

const cfg = await window.petAPI.getConfig()

let model
try {
  model = await Live2DModel.from(cfg.modelUrl, { autoHitTest: false, autoFocus: false })
} catch (e) {
  showBubble('模型加载失败：' + ((e && e.message) || e), 0)
  throw e
}
app.stage.addChild(model)
model.anchor.set(0.5, 0.5)

const im = model.internalModel
const core = im.coreModel

const csmText = (h) => {
  if (h == null) return ''
  if (typeof h === 'string') return h
  const s = typeof h.getString === 'function' ? h.getString() : h
  if (typeof s === 'string') return s
  return (s && s.s) || ''
}

// ---------- 参数表 ----------
const paramIdx = new Map()
for (let i = 0; i < core.getParameterCount(); i++) paramIdx.set(csmText(core.getParameterId(i)), i)
const pget = (id) => { const i = paramIdx.get(id); return i == null ? null : core.getParameterValueByIndex(i) }
const pset = (id, v) => { const i = paramIdx.get(id); if (i != null) core.setParameterValueByIndex(i, v) }

// ---------- 适配窗口大小（可自由缩放：监听 resize 重算） ----------
const ow = im.originalWidth || 1000
const oh = im.originalHeight || 2000
let baseScale = 1
function fitToWindow() {
  const w = Math.max(1, window.innerWidth)
  const h = Math.max(1, window.innerHeight)
  if (app.screen.width !== w || app.screen.height !== h) app.renderer.resize(w, h)
  baseScale = Math.min(w / ow, h / oh) * 0.97
  model.scale.set(baseScale)
  model.x = w / 2
  model.y = h / 2
}
fitToWindow()
window.addEventListener('resize', () => { fitToWindow() })
// 点击分区用：模型当前屏幕包围盒（调试 / 校准也用它）
window.__petBounds = () => { const b = model.getBounds(); return { x: b.x, y: b.y, w: b.width, h: b.height, iw: window.innerWidth, ih: window.innerHeight } }

// ---------- 表情（exp3.json）手工叠加层 ----------
// 模型3.json 由本地 server 注入 Expressions 列表；这里拿 /api/meta 的清单，自己读取 exp3 的 Parameters。
const meta = await (await fetch('/api/meta')).json()
const exprDefs = new Map()
await Promise.all(Object.entries(meta.expressions || {}).map(async ([name, file]) => {
  try {
    const url = '/model/' + String(file).split('/').map(encodeURIComponent).join('/')
    const j = await (await fetch(url)).json()
    exprDefs.set(name, j.Parameters || [])
  } catch (e) { console.warn('expression load failed', name, e) }
}))

/** 常驻表情层：由 DSH 状态驱动 */
let stateExprs = []
/** 临时表情层：[{ name, params, until }] */
let tmpExprs = []

function applyExprLayers() {
  const now = performance.now()
  if (tmpExprs.length) tmpExprs = tmpExprs.filter((l) => l.until > now)
  for (const name of stateExprs) applyExpr(exprDefs.get(name))
  for (const l of tmpExprs) applyExpr(l.params)
}
function applyExpr(params) {
  if (!params || !params.length) return
  for (const p of params) {
    const i = paramIdx.get(p.Id)
    if (i == null) continue
    let cur = core.getParameterValueByIndex(i)
    if (p.Blend === 'Add') cur += p.Value ?? 0
    else if (p.Blend === 'Multiply') cur *= p.Value ?? 1
    else cur = p.Value ?? 0
    core.setParameterValueByIndex(i, cur)
  }
}
function addTmpExpression(name, ms = 1600) {
  const params = exprDefs.get(name)
  if (!params) return
  tmpExprs.push({ name, params, until: performance.now() + ms })
}
function setStateExpressions(names) { stateExprs = (names || []).filter((n) => exprDefs.has(n)) }

// ---------- 姿势保持（来自模型自带 motion3 末帧） ----------
const REST = {
  Movement1: 0, Movement2: 0, Movement3: 0,
  Param56: 1, Param57: 0,
  Param36: 0, Param39: 0, Param40: 0, Param41: 0, Param42: 0, Param43: 0,
  Param59: 0, Param60: 0, Param61: 0, Param62: 0,
}
const POSES = {
  '竖手指': { Movement1: 0, Movement3: 1, Param40: 1, Param36: 0, Param39: 0.322, Param41: 0.702, Param42: 0 },
  '举手': { Movement2: 1, Param62: 0.034, Param59: 0.476, Param60: 0.86, Param61: 0.022 },
  '狗尾草': { Movement1: 1, Param36: 0.04, Param39: 0.2, Param41: -0.732, Param42: 0 },
}
let pose = null // { name, params, until }
function setPose(name, ms = 3000) {
  const p = POSES[name]
  if (!p) return
  pose = { name, params: { ...REST, ...p }, until: performance.now() + ms }
}
function releasePose() { pose = null }

// ---------- 视线 / 眨眼 ----------
let gaze = { x: 0, y: 0 }
let gazeTarget = { x: 0, y: 0 }
function setGazeFromPoint(px, py, w, h) {
  gazeTarget.x = Math.max(-1, Math.min(1, (px / w) * 2 - 1))
  gazeTarget.y = Math.max(-1, Math.min(1, (py / h) * 2 - 1))
}
window.addEventListener('pointermove', (e) => setGazeFromPoint(e.clientX, e.clientY, window.innerWidth, window.innerHeight))
// 主进程每 ~50ms 广播全局光标位置：鼠标离开窗口也继续追
window.petAPI.onCursor((p) => {
  if (p && p.w > 0 && p.h > 0) setGazeFromPoint(p.x, p.y, p.w, p.h)
})
let nextBlink = performance.now() + 2200
let blinkUntil = 0

// ---------- 每帧钩子：在 coreModel.update 之前写参数 ----------
im.on('beforeModelUpdate', () => {
  const now = performance.now()
  // 视线平滑
  gaze.x += (gazeTarget.x - gaze.x) * 0.12
  gaze.y += (gazeTarget.y - gaze.y) * 0.12
  pset('ParamEyeBallX', gaze.x)
  pset('ParamEyeBallY', gaze.y)
  pset('ParamAngleX', gaze.x * 30)
  pset('ParamAngleY', -gaze.y * 30)
  // 身体跟随（旧 posture 链的简化版）：胸腔 / 腰 / 肩跟着视线一起转
  pset('ParamBodyAngleX', gaze.x * 14)
  pset('ParamBodyAngleY', -gaze.y * 14 * 0.5)
  pset('ParamBodyAngleZ', -gaze.x * 8.4)
  pset('HipAngleZ', -gaze.x * 4.95)
  pset('ShoulderY', -gaze.y * 14 * 0.22)
  pset('HipZ1', -gaze.x * 4.95 * 0.04)
  pset('HipZ2', -gaze.x * 4.95 * 0.04)
  // 眨眼
  if (now > nextBlink) { blinkUntil = now + 130; nextBlink = now + 2200 + Math.random() * 3400 }
  if (now < blinkUntil) { pset('ParamEyeLOpen', 0); pset('ParamEyeROpen', 0) }
  // 姿势
  const active = (pose && now < pose.until) ? pose.params : REST
  for (const id in active) pset(id, active[id])
  // 表情层（在姿势之后叠加）
  applyExprLayers()
})

// ---------- 待机小动作 ----------
let nextIdle = performance.now() + 7000 + Math.random() * 5000
function idleTick() {
  const now = performance.now()
  if (now > nextIdle) {
    nextIdle = now + 9000 + Math.random() * 8000
    if (!pose) {
      const names = Object.keys(POSES)
      setPose(names[Math.floor(Math.random() * names.length)], 2800 + Math.random() * 1200)
    }
  }
  requestAnimationFrame(idleTick)
}
requestAnimationFrame(idleTick)

// ---------- 气泡 ----------
let bubbleTimer = 0
function showBubble(text, ms = 0) {
  if (!text) return
  clearTimeout(bubbleTimer)
  bubbleEl.textContent = text
  bubbleEl.classList.remove('hidden')
  requestAnimationFrame(() => bubbleEl.classList.add('show'))
  if (ms > 0) bubbleTimer = setTimeout(hideBubble, ms)
}
function hideBubble() {
  clearTimeout(bubbleTimer)
  bubbleEl.classList.remove('show')
  bubbleTimer = setTimeout(() => bubbleEl.classList.add('hidden'), 200)
}

// ---------- DSH 状态联动 ----------
const STATE_EXPR = {
  thinking: ['屑屑眼'],
  working: ['加载'],
  waiting: ['＞＜'],
  error: ['流冷汗'],
  success: ['兔牙', '黑框眼镜'],
}
const STATE_HIDE_MS = { success: 4600, error: 6000, result: 2200 }

let lastState = '__init__'
let lastAt = 0
let stateHideTimer = 0
let busyState = null
let sayUntil = 0

function onStateSnapshot(s) {
  const state = s && s.state ? s.state : null
  const at = Number(s && s.at) || 0
  if (state === lastState && at === lastAt) return
  lastState = state
  lastAt = at
  clearTimeout(stateHideTimer)
  if (!state) {
    setStateExpressions([])
    busyState = null
    stateHideTimer = setTimeout(() => { if (!busyState) hideBubble() }, 1200)
    return
  }
  busyState = state
  setStateExpressions(STATE_EXPR[state] || [])
  const line = pickPhrase(state)
  const task = s && s.task ? ` · ${String(s.task).slice(0, 40)}` : ''
  if (performance.now() >= sayUntil) showBubble(line + task)
  const hideAfter = STATE_HIDE_MS[state] || 0
  if (hideAfter) {
    stateHideTimer = setTimeout(() => {
      if (busyState === state) { hideBubble(); busyState = null; setStateExpressions([]) }
    }, hideAfter)
  }
  if (state === 'success') setPose('竖手指', 2400)
}

async function pollStatus() {
  try {
    const s = await window.petAPI.readStatus()
    onStateSnapshot(s)
  } catch {}
  setTimeout(pollStatus, 500)
}
setTimeout(pollStatus, 400)

// ---------- 互动：点按（由主进程判定单击后发 pet:click） ----------
// ---------- 点击分区：按用户红框标定的部位 ----------
// 坐标以「窗口宽度」为单位：u = x/宽, v = y/宽（窗口固定 240:448 比例，任意尺寸通用）
const HIT_BOXES = [
  { part: 'head', u0: 0.313, u1: 0.667, v0: 0.200, v1: 0.500 },
  { part: 'chest', u0: 0.390, u1: 0.620, v0: 0.500, v1: 0.787 },
  { part: 'legs', u0: 0.363, u1: 0.630, v0: 1.030, v1: 1.540 },
  { part: 'foot', u0: 0.370, u1: 0.627, v0: 1.540, v1: 1.780 },
  { part: 'tail', u0: 0.143, u1: 0.363, v0: 1.013, v1: 1.570 }, // 腿左侧 → 尾巴
  { part: 'tail', u0: 0.663, u1: 0.917, v0: 1.160, v1: 1.557 }, // 腿右侧 → 尾巴
]
// 裙子：实际是上窄下宽的梯形（腰宽、下摆宽）→ 用多边形，不用矩形
const HIT_POLYS = [
  { part: 'skirt', pts: [[0.410, 0.787], [0.633, 0.787], [0.777, 1.045], [0.200, 1.045]] },
]
function hitInPoly(u, v, pts) {
  let inside = false
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const xi = pts[i][0], yi = pts[i][1]
    const xj = pts[j][0], yj = pts[j][1]
    if (((yi > v) !== (yj > v)) && (u < ((xj - xi) * (v - yi)) / (yj - yi) + xi)) inside = !inside
  }
  return inside
}
// 手臂：用户画的两条斜线（肩 → 手），点在线附近算「手」
const HIT_ARMS = [
  [0.340, 0.600, 0.283, 0.873],
  [0.657, 0.590, 0.717, 0.850],
]
const HIT_ARM_RADIUS = 0.05

function hitPart(x, y) {
  const W = window.innerWidth
  const u = x / W
  const v = y / W
  for (const [x1, y1, x2, y2] of HIT_ARMS) {
    const dx = x2 - x1
    const dy = y2 - y1
    const t = Math.max(0, Math.min(1, ((u - x1) * dx + (v - y1) * dy) / (dx * dx + dy * dy)))
    const d = Math.hypot(u - (x1 + t * dx), v - (y1 + t * dy))
    if (d <= HIT_ARM_RADIUS) return 'hand'
  }
  for (const p of HIT_POLYS) {
    if (hitInPoly(u, v, p.pts)) return p.part
  }
  for (const b of HIT_BOXES) {
    if (u >= b.u0 && u <= b.u1 && v >= b.v0 && v <= b.v1) return b.part
  }
  return 'idle'
}
window.__petHitPart = hitPart

// ---------- 调试：命中区高亮（window.__petHitOverlay(true) 打开 / false 关闭） ----------
let hitOverlayCanvas = null
function drawHitOverlay() {
  const cv = hitOverlayCanvas
  if (!cv) return
  const W = window.innerWidth
  cv.width = W
  cv.height = window.innerHeight
  const c = cv.getContext('2d')
  c.clearRect(0, 0, cv.width, cv.height)
  for (const b of HIT_BOXES) {
    const x = b.u0 * W, y = b.v0 * W, w = (b.u1 - b.u0) * W, h = (b.v1 - b.v0) * W
    c.fillStyle = 'rgba(0,255,0,0.20)'
    c.fillRect(x, y, w, h)
    c.strokeStyle = '#00ff66'
    c.lineWidth = 2
    c.strokeRect(x, y, w, h)
    c.fillStyle = '#003300'
    c.font = 'bold 11px sans-serif'
    c.fillText(b.part, x + 3, y + 12)
  }
  for (const p of HIT_POLYS) {
    c.beginPath()
    p.pts.forEach(([uu, vv], i) => { if (i === 0) c.moveTo(uu * W, vv * W); else c.lineTo(uu * W, vv * W) })
    c.closePath()
    c.fillStyle = 'rgba(0,255,0,0.20)'
    c.fill()
    c.strokeStyle = '#00ff66'
    c.lineWidth = 2
    c.stroke()
    c.fillStyle = '#003300'
    c.font = 'bold 11px sans-serif'
    c.fillText(p.part, p.pts[0][0] * W + 3, p.pts[0][1] * W + 12)
  }
  c.strokeStyle = 'rgba(255,220,0,0.45)'
  c.lineWidth = HIT_ARM_RADIUS * 2 * W
  c.lineCap = 'round'
  for (const s of HIT_ARMS) {
    c.beginPath()
    c.moveTo(s[0] * W, s[1] * W)
    c.lineTo(s[2] * W, s[3] * W)
    c.stroke()
  }
  c.strokeStyle = '#ffb000'
  c.lineWidth = 2
  c.font = 'bold 11px sans-serif'
  c.fillStyle = '#6b3d00'
  for (const s of HIT_ARMS) {
    c.beginPath()
    c.moveTo(s[0] * W, s[1] * W)
    c.lineTo(s[2] * W, s[3] * W)
    c.stroke()
    c.fillText('hand', ((s[0] + s[2]) / 2) * W - 12, ((s[1] + s[3]) / 2) * W)
  }
}
window.__petHitOverlay = (on) => {
  if (on) {
    if (!hitOverlayCanvas) {
      hitOverlayCanvas = document.createElement('canvas')
      hitOverlayCanvas.id = 'hit-overlay'
      hitOverlayCanvas.style.cssText = 'position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:99;'
      document.body.appendChild(hitOverlayCanvas)
      window.addEventListener('resize', () => { if (hitOverlayCanvas && hitOverlayCanvas.style.display !== 'none') drawHitOverlay() })
    }
    hitOverlayCanvas.style.display = 'block'
    drawHitOverlay()
  } else if (hitOverlayCanvas) {
    hitOverlayCanvas.style.display = 'none'
  }
}
const CLICK_REACT = {
  head: { ms: 2200, expr: '脸红', exprMs: 1500, pose: '竖手指', poseMs: 2400 },
  chest: { ms: 2200, expr: '＞＜', exprMs: 1200 },
  skirt: { ms: 2200, expr: '流冷汗', exprMs: 1500 },
  legs: { ms: 2000, expr: '＞＜', exprMs: 1200 },
  foot: { ms: 2000, expr: '圈圈眼', exprMs: 1400 },
  tail: { ms: 2000, expr: '＞＜', exprMs: 1200 },
  hand: { ms: 2000, expr: '爱心眼', exprMs: 1400 },
  idle: { ms: 2000, expr: '爱心眼', exprMs: 1400 },
}
window.petAPI.onClick(({ x, y }) => {
  const part = hitPart(x, y)
  window.__lastClick = { x, y, part, w: window.innerWidth, h: window.innerHeight, at: Date.now() }
  const r = CLICK_REACT[part] || CLICK_REACT.idle
  showBubble(pickPhrase(part), r.ms)
  addTmpExpression(r.expr, r.exprMs)
  if (r.pose) setPose(r.pose, r.poseMs)
})
window.petAPI.onBalance((text) => showBubble(text, 6000))
window.petAPI.onSay((text) => { sayUntil = performance.now() + 5000; showBubble(text, 5000) })
window.petAPI.onExpression((name) => addTmpExpression(name, 2500))
window.petAPI.onPose((name) => setPose(name, 3000))
window.petAPI.onHitOverlay((on) => window.__petHitOverlay(!!on))

// ---------- 碎碎念（空闲时偶尔自言自语） ----------
let nextChatter = performance.now() + 25000 + Math.random() * 25000
setInterval(() => {
  if (busyState) return
  if (performance.now() < nextChatter) return
  nextChatter = performance.now() + 40000 + Math.random() * 40000
  showBubble(pickPhrase('idle'), 3200)
}, 4000)

// ---------- 甩抛反弹的挤压 + 粒子 ----------
let squash = 0
window.petAPI.onBounce(({ strength }) => {
  squash = Math.max(squash, Math.min(1, strength))
  burst(strength)
})
function burst(strength) {
  const n = 6 + Math.round(strength * 8)
  for (let i = 0; i < n; i++) {
    const el = document.createElement('span')
    el.className = 'spark'
    el.textContent = Math.random() < 0.5 ? '✦' : '✧'
    const x = window.innerWidth * (0.2 + Math.random() * 0.6)
    const y = window.innerHeight * (0.55 + Math.random() * 0.35)
    el.style.left = x + 'px'
    el.style.top = y + 'px'
    fxEl.appendChild(el)
    const dx = (Math.random() - 0.5) * 120 * (0.4 + strength)
    const dy = -(20 + Math.random() * 60)
    el.animate(
      [{ transform: 'translate(0,0) scale(1)', opacity: 1 }, { transform: `translate(${dx}px,${dy}px) scale(0.4)`, opacity: 0 }],
      { duration: 420 + Math.random() * 300, easing: 'cubic-bezier(.2,.7,.4,1)' }
    ).onfinish = () => el.remove()
  }
}
app.ticker.add(() => {
  if (squash > 0.001) {
    squash *= 0.86
    model.scale.set(baseScale * (1 + 0.09 * squash), baseScale * (1 - 0.11 * squash))
  } else if (model.scale.x !== baseScale) {
    model.scale.set(baseScale, baseScale)
  }
})

// ---------- 指针事件 → 主进程（拖动 / 甩抛 / 右键菜单） ----------
window.addEventListener('pointerdown', (e) => {
  if (e.button === 2) { window.petAPI.contextMenu(); return }
  if (e.button !== 0) return
  document.body.classList.add('dragging')
  window.petAPI.pointerDown(e.screenX, e.screenY, e.button)
})
window.addEventListener('pointerup', (e) => {
  document.body.classList.remove('dragging')
  window.petAPI.pointerUp()
})
window.addEventListener('blur', () => {
  document.body.classList.remove('dragging')
})
window.addEventListener('contextmenu', (e) => e.preventDefault())
