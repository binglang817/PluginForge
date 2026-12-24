<template>
  <div class="page pet-page">
    <div class="card pet-hero">
      <div class="pet-hero-row">
        <div class="pet-main-toggle">
          <z-switch :model-value="st.running" @update:model-value="toggleSwitch"></z-switch>
          <div class="pet-status-copy">
            <div class="pet-status-title">{{ st.running ? '桌宠已开启' : '桌宠已关闭' }}</div>
            <div v-if="dshAvailable" class="pet-status-sub">DSH 状态：<b>{{ statusLabel }}</b></div>
          </div>
        </div>
        <div class="pet-hero-side">
          <span class="pet-live-dot" :class="{ on: st.running }"></span>
          <span class="muted small">{{ st.running ? '运行中' : '未运行' }}</span>
          <z-button size="small" @click="refresh">刷新</z-button>
        </div>
      </div>
      <div class="pet-kv" :class="{ 'no-dsh': !dshAvailable }">
        <div v-if="dshAvailable" class="pet-kv-cell"><span class="muted small">余额</span><b>{{ balanceLabel }}</b></div>
        <div class="pet-kv-cell"><span class="muted small">窗口</span><b>{{ sizeLabel }}</b></div>
        <div class="pet-kv-cell"><span class="muted small">模型</span><b class="pet-ellipsis" :title="modelPath">{{ modelName }}</b></div>
      </div>
    </div>

    <div class="pet-grid">
      <div class="card pet-panel">
        <div class="card-head">
          <div><h3>窗口控制</h3><p>管理桌宠窗口、大小与模型</p></div>
        </div>
        <div class="pet-actions">
          <z-button size="small" @click="cmd({ type: 'reset-position' })">回到右下角</z-button>
          <z-button size="small" @click="cmd({ type: 'hide' })">隐藏</z-button>
          <z-button size="small" @click="cmd({ type: 'show' })">显示</z-button>
          <div class="pet-overlay-toggle">
            <z-switch :model-value="hitOverlayOn" :disabled="!st.running" @update:model-value="toggleHitOverlay"></z-switch>
            <span>判定框高亮</span>
          </div>
        </div>
        <div class="pet-size-head"><span>大小</span><b>{{ widthPx }} × {{ heightPx }}</b></div>
        <z-slider
          v-model="widthPx"
          class="pet-slider"
          :min="90"
          :max="420"
          :step="1"
          tooltip
          @input="onSlider"
        ></z-slider>
        <z-radio-group v-model="widthPx" class="pet-size-group" @change="onSlider">
          <z-radio-button v-for="s in SIZES" :key="s.label" :value="s.width">
            {{ s.label }} {{ s.width }}×{{ s.height }}
          </z-radio-button>
        </z-radio-group>
        <div class="pet-model-line">
          <span class="muted small pet-ellipsis" :title="modelPath">模型：{{ modelName }}</span>
          <z-button size="small" @click="pickModel">换个模型…</z-button>
        </div>
      </div>

      <div class="card pet-panel">
        <div class="card-head">
          <div><h3>跟她说 / 做动作</h3><p>发送气泡文字、表情与姿势</p></div>
        </div>
        <div class="pet-say-row" @keyup.enter="doSay">
          <z-input size="small" v-model="sayText" class="flex" placeholder="输入要她说的话…（回车发送）"></z-input>
          <z-button type="warning" size="small" @click="doSay">说</z-button>
        </div>
        <div class="pet-select-grid">
          <div class="pet-select-item">
            <span class="pet-label">表情</span>
            <z-select size="small" v-model="expr" class="pet-select" placeholder="选择表情">
              <z-option v-for="e in EXPRS" :key="e" :value="e" :label="e"></z-option>
            </z-select>
            <z-button size="small" @click="doExpr">应用</z-button>
          </div>
          <div class="pet-select-item">
            <span class="pet-label">姿势</span>
            <z-select size="small" v-model="pose" class="pet-select" placeholder="选择姿势">
              <z-option v-for="p in POSES" :key="p" :value="p" :label="p"></z-option>
            </z-select>
            <z-button size="small" @click="doPose">应用</z-button>
          </div>
        </div>
      </div>
    </div>

    <div class="card pet-dsh-card">
      <div class="card-head">
        <div><h3>DSH 路径</h3><p>可选。填写 .dsh 目录或其 live2d 子目录；留空或找不到数据时，DSH 状态、余额等联动内容会隐藏。</p></div>
      </div>
      <div class="pet-dsh-row">
        <z-input size="small" v-model="dshPath" class="flex" placeholder="例如 C:\Users\你的用户名\.dsh"></z-input>
        <z-button size="small" @click="pickDsh">浏览…</z-button>
        <z-button type="warning" size="small" @click="saveDsh">应用路径</z-button>
      </div>
    </div>

    <div v-if="msg" class="notice">{{ msg }}</div>
    <div v-if="dshAvailable" class="muted small">
      提示：桌宠在 DSH 会话的状态会驱动气泡与表情（由 live2d-pet-bridge 写 DSH 数据目录下的 status.json）。
      这个面板通过 pet-command.json 给桌宠发命令。
    </div>
    <div class="muted small pet-credit">
      Live2D 资源：模型「大肥鱼 / DeepSeek-chan」 · 原画与拆分：神宫凉子 · Live2D 建模：霓虹猫_NeonNeko ·
      <a href="https://www.bilibili.com/video/BV1KmxY66EZ3" @click.prevent="openModelSource">原始发布页（Bilibili BV1KmxY66EZ3）</a>
      · 人设出处：@上善无形、@ZipZipPipe · Live2D Cubism Core © Live2D Inc.
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const SIZES = [
  { label: '小', width: 120, height: 224 },
  { label: '中', width: 240, height: 448 },
  { label: '大', width: 300, height: 560 },
]
const EXPRS = ['爱心眼', '黑框眼镜', '＞＜', '脸红', '兔牙', '流冷汗', '圈圈眼', '单片眼镜', '钢盆', '黑脸', '流泪', '屑屑眼', '加载']
const POSES = ['竖手指', '举手', '狗尾草']

const st = ref({ running: false, status: null, balance: null, info: null, config: {}, dsh: null })
const msg = ref('')
const sayText = ref('')
const expr = ref('脸红')
const pose = ref('竖手指')
const hitOverlayOn = ref(false)
const dshPath = ref('')
let dshLoaded = false
let timer = 0
const widthPx = ref(240)
const heightPx = computed(() => Math.round((widthPx.value * 448) / 240))
let sliderAt = 0
function onSlider(value) {
  if (typeof value === 'number') widthPx.value = value
  sliderAt = Date.now()
  cmd({ type: 'size', width: widthPx.value, height: heightPx.value })
}

const dshAvailable = computed(() => !!(st.value && st.value.dsh && st.value.dsh.available))
const statusLabel = computed(() => {
  const s = st.value.status && st.value.status.state
  const map = { thinking: '思考中', working: '干活中', waiting: '等你确认', success: '成功', error: '出错', result: '有结果' }
  return s ? (map[s] || s) : '空闲'
})
const balanceLabel = computed(() => {
  const b = st.value.balance
  if (!b || !b.ok) return '未取到'
  const f = (arr) => (arr || []).map((w) => (w.currency === 'CNY' ? '¥' : '$') + w.balance).join(' / ')
  const parts = []
  if (b.wallets && b.wallets.length) parts.push(f(b.wallets))
  if (b.bonusWallets && b.bonusWallets.length) parts.push('赠金 ' + f(b.bonusWallets))
  return parts.join(' · ') || '—'
})
const sizeLabel = computed(() => {
  const c = st.value.config || {}
  return c.width && c.height ? `${c.width} × ${c.height}` : '—'
})
const modelPath = computed(() => (st.value.config && st.value.config.model) || '')
const modelName = computed(() => modelPath.value.split(/[\\/]/).pop() || '—')

async function refresh() {
  try { st.value = await window.pf.petState() } catch (_) {}
  if (!st.value || !st.value.running) hitOverlayOn.value = false
  const c = st.value && st.value.config
  if (c && c.width && Date.now() - sliderAt > 1200) widthPx.value = c.width
  const dsh = st.value && st.value.dsh
  if (dsh && !dshLoaded) { dshPath.value = dsh.path || ''; dshLoaded = true }
}
async function cmd(payload) {
  try {
    const r = await window.pf.petCommand(payload)
    if (r && r.ok) { msg.value = ''; setTimeout(refresh, 350) } else { msg.value = (r && r.error) || '命令失败' }
  } catch (e) { msg.value = String(e) }
}
async function launch() {
  try {
    const r = await window.pf.petLaunch()
    if (!r || !r.ok) msg.value = (r && r.error) || '启动失败'
    setTimeout(refresh, 700)
  } catch (e) { msg.value = String(e) }
}
async function toggleSwitch() {
  try {
    if (st.value.running) {
      await window.pf.petCommand({ type: 'quit' })
      msg.value = ''
      setTimeout(refresh, 800)
    } else {
      await window.pf.petLaunch()
      msg.value = ''
      setTimeout(refresh, 800)
    }
  } catch (e) { msg.value = String(e) }
}
function resize(s) { cmd({ type: 'size', width: s.width, height: s.height }) }
async function toggleHitOverlay(value) {
  if (!st.value.running) {
    msg.value = '请先开启桌宠，再显示判定框。'
    return
  }
  const next = typeof value === 'boolean' ? value : !hitOverlayOn.value
  try {
    const r = await window.pf.petCommand({ type: 'hit-overlay', on: next })
    if (r && r.ok) {
      hitOverlayOn.value = next
      msg.value = ''
    } else {
      msg.value = (r && r.error) || '命令失败'
    }
  } catch (e) { msg.value = String(e) }
}
async function pickDsh() {
  try {
    const p = await window.pf.petPickDsh()
    if (p) dshPath.value = p
  } catch (e) { msg.value = String(e) }
}
async function saveDsh() {
  try {
    const r = await window.pf.petSetDsh(dshPath.value.trim())
    if (!r || !r.ok) { msg.value = (r && r.error) || '保存失败'; return }
    dshLoaded = false
    msg.value = r.dsh && r.dsh.available ? 'DSH 路径已更新' : 'DSH 数据未找到，相关内容已隐藏'
    await refresh()
  } catch (e) { msg.value = String(e) }
}
async function pickModel() {
  try {
    const p = await window.pf.petPickModel()
    if (p) cmd({ type: 'model', path: p })
  } catch (e) { msg.value = String(e) }
}
function doSay() {
  const text = sayText.value.trim()
  if (!text) return
  cmd({ type: 'say', text })
  sayText.value = ''
}
function doExpr() { cmd({ type: 'expression', name: expr.value }) }
function doPose() { cmd({ type: 'pose', name: pose.value }) }
function openModelSource() { window.pf.openExternal('https://www.bilibili.com/video/BV1KmxY66EZ3') }

onMounted(() => { refresh(); timer = setInterval(refresh, 1500) })
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.pet-page { display: flex; flex-direction: column; gap: 14px; }
.pet-hero { padding: 20px 22px 18px; }
.pet-hero-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.pet-main-toggle { display: flex; align-items: center; gap: 14px; }
.pet-status-copy { display: flex; flex-direction: column; gap: 4px; }
.pet-status-title { font-size: 21px; font-weight: 800; line-height: 1.2; }
.pet-status-sub { color: #aaa; font-size: 12px; }
.pet-status-sub b { color: #ffde00; }
.pet-hero-side { display: flex; align-items: center; gap: 8px; }
.pet-live-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #666; }
.pet-live-dot.on { background: #35d07f; box-shadow: 0 0 8px #35d07f; }
.pet-kv { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 16px; padding-top: 14px; border-top: 1px solid #343434; }
.pet-kv.no-dsh { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.pet-kv-cell { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.pet-kv-cell b { font-size: 14px; }
.pet-ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pet-grid { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 14px; }
.pet-panel { min-height: 238px; }
.pet-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pet-overlay-toggle { display: flex; align-items: center; gap: 8px; color: #d8d8d8; font-size: 12px; font-weight: 600; }
.pet-size-head { display: flex; align-items: center; justify-content: space-between; margin-top: 18px; padding-top: 13px; border-top: 1px solid #343434; color: #ddd; font-size: 13px; font-weight: 700; }
.pet-size-head b { color: #ffde00; font-size: 13px; }
.pet-slider { display: block; width: 100%; margin: 16px 0 12px; }
.pet-presets { margin-top: 0; }
.pet-size-group { max-width: 100%; margin-top: 4px; }
.pet-model-line { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 15px; padding-top: 12px; border-top: 1px solid #343434; }
.pet-model-line .pet-ellipsis { flex: 1; min-width: 0; }
.pet-say-row { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
.pet-select-grid { display: flex; flex-direction: column; gap: 12px; margin-top: 16px; padding-top: 14px; border-top: 1px solid #343434; }
.pet-select-item { display: flex; align-items: center; gap: 8px; }
.pet-label { width: 32px; flex: none; color: #d8d8d8; font-size: 12px; font-weight: 700; }
.pet-select { flex: 1; min-width: 0; }
.pet-dsh-card { padding: 16px 18px 18px; }
.pet-dsh-row { display: flex; align-items: center; gap: 8px; }
.pet-dsh-row .flex { flex: 1; min-width: 0; }
.pet-credit { line-height: 1.7; }
.pet-credit a { color: #ffde00; cursor: pointer; text-decoration: underline; }
</style>
