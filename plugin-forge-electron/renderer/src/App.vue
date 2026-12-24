<template>
  <div class="pf-app">
    <z-marquee fixed class="pf-marquee" />

    <aside class="pf-side">
      <div class="pf-brand">
        <div class="pf-mark">PF</div>
        <div class="pf-brand-text">
          <span class="pf-brand-name">PLUGIN/FORGE</span>
          <span class="pf-brand-sub">POWERED BY ZUI · ELECTRON</span>
        </div>
      </div>
      <div class="pf-nav-label">插件</div>
      <z-menu v-model="current" align="left" class="pf-menu">
        <z-menu-item v-for="p in enabledPlugins" :key="p.id" :name="p.id">{{ p.name }}</z-menu-item>
      </z-menu>
      <div class="pf-side-actions">
        <z-button size="small" @click="showManager = true">插件管理</z-button>
        <z-button size="small" @click="openData">数据目录</z-button>
        <z-button size="small" @click="reload">重新加载</z-button>
      </div>
      <div class="pf-side-foot">v{{ appInfo.version || '…' }} // ELECTRON {{ appInfo.electron || '…' }}</div>
    </aside>

    <main class="pf-main">
      <header class="pf-header">
        <div class="pf-header-bar"></div>
        <div class="pf-heading">
          <div class="pf-eyebrow">PLUGIN // {{ active?.category || '插件管理' }}</div>
          <h1 class="pf-title">{{ active?.name || '没有启用的插件' }}</h1>
          <p class="pf-subtitle">{{ active?.description || '打开「插件管理」，启用至少一个插件。' }}</p>
        </div>
        <div class="pf-header-right">
          <span class="pf-count">{{ availablePlugins.length }} 个插件</span>
        </div>
      </header>

      <div class="pf-content">
        <z-scrollbar :fixed="false" class="pf-content-scrollbar">
          <div v-if="bootError" class="card error-card">
            <h3>无法连接 Python 后端</h3>
            <p class="muted">{{ bootError }}</p>
            <p class="muted small">Electron 会启动 PluginForgeBackend.exe --backend；请确认后端文件存在。</p>
          </div>
          <div v-else-if="!appReady" class="card empty-plugins">正在连接 Python 后端…</div>
          <keep-alive v-else-if="active">
            <component :is="active.component" :key="`${active.id}-${reloadKey}`" />
          </keep-alive>
          <div v-else class="card empty-plugins">没有启用的插件，请在「插件管理」中打开至少一个插件的开关。</div>
        </z-scrollbar>
      </div>

      <footer class="pf-foot">
        <span class="foot-dot"></span>
        <span>{{ bootError ? '后端未连接' : 'Python 后端已连接' }} · {{ availablePlugins.length }} 个插件</span>
        <span class="foot-right">Electron {{ appInfo.electron || '—' }} · Chromium {{ appInfo.chrome || '—' }} · Vue 3 + zui</span>
      </footer>
    </main>

    <z-modal v-model="showManager" title="插件管理" :width="900">
      <p class="muted small manager-tip">按住面板标题栏拖动即可调整顺序（拖动时自动滚动）；右侧开关控制插件是否启用。</p>
      <div
        class="manager-collapse-wrap"
        @pointerdown="onManagerPointerDown"
        @click.capture="onManagerClickCapture"
        @dragstart.prevent
      >
        <z-collapse v-model="openPanels">
          <div
            v-for="(p, idx) in orderedPlugins"
            :key="p.id"
            class="manager-item"
            :data-plugin-id="p.id"
            :class="{
              'is-dragging': draggingId === p.id,
              'is-disabled': disabledPlugins.includes(p.id),
              'insert-before': insertBeforeId === p.id,
              'insert-after': insertAfterId === p.id,
            }"
          >
            <z-collapse-item :name="p.id" icon="info">
              <template #title>
                <span class="mgr-title">{{ p.name }}</span>
                <span class="manager-cat">{{ p.category }}</span>
                <span v-if="p.id === current" class="mgr-current">当前</span>
              </template>
              <template #extra>
                <z-switch
                  :model-value="!disabledPlugins.includes(p.id)"
                  @update:model-value="(value) => setEnabled(p.id, value)"
                ></z-switch>
              </template>
              <div class="manager-desc">{{ p.description }}</div>
            </z-collapse-item>
          </div>
        </z-collapse>
      </div>
      <template #footer>
        <div class="row manager-actions">
          <z-button size="small" @click="openData">打开数据目录</z-button>
          <z-button size="small" @click="openFolder('plugins')">用户插件目录</z-button>
          <z-button size="small" @click="reload">重新加载界面</z-button>
          <z-button size="small" @click="showManager = false">完成</z-button>
        </div>
      </template>
    </z-modal>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onMounted, ref, watch } from 'vue'
import { useWipe } from '@kawayilab/zui'
import { api, dataDir, initBackend, joinPath, useLocal, saveLocal } from './api'
import { notifyError } from './errors'

// 所有插件都从 plugins/<dir> 动态加载；这里只保留默认排序。
const defaultOrder = [
  'live2d-pet',
  'bilibili-downloader',
  'disk-cleaner',
  'markdown-reader',
  'ncm-converter',
  'novel-downloader-v2',
  'novel-downloader-v3',
  'manga-downloader',
  'stem-separator',
]
const savedOrder = useLocal('plugin_order', defaultOrder)
const pluginOrder = ref([
  ...(Array.isArray(savedOrder) ? savedOrder : []),
  ...defaultOrder.filter((id) => !(Array.isArray(savedOrder) ? savedOrder : []).includes(id)),
])
const disabledPlugins = ref(
  Array.isArray(useLocal('disabled_plugins', [])) ? useLocal('disabled_plugins', []) : [],
)
// 所有插件都是动态插件：页面、样式和元数据都来自 plugins/<dir>。
const availablePlugins = computed(() => dynamicPlugins.value)
const orderedPlugins = computed(() =>
  pluginOrder.value.map((id) => availablePlugins.value.find((p) => p.id === id)).filter(Boolean),
)
const enabledPlugins = computed(() =>
  orderedPlugins.value.filter((p) => !disabledPlugins.value.includes(p.id)),
)
const current = ref(useLocal('current_plugin', 'ncm-converter'))
const active = computed(() =>
  enabledPlugins.value.find((p) => p.id === current.value) || enabledPlugins.value[0] || null,
)
const openPanels = ref([])
const draggingId = ref('')
const dropGap = ref(-1)
const showManager = ref(false)
const bootError = ref('')
const appReady = ref(false)
const appInfo = ref({})
const dynamicPlugins = ref([])
const dataPath = ref('')
const reloadKey = ref(0)
const reloading = ref(false)
const wipe = useWipe()
const wipeColors = ['#d94a2b', '#2b7fd9', '#3fae5a', '#8e5bd9']
const saveWatch = () => saveLocal('current_plugin', current.value)

function dynamicPluginComponent(meta) {
  return defineAsyncComponent(async () => {
    const file = String(meta.ui || 'ui.js')
    const res = await window.pf.pluginSource(meta.dir, file)
    if (!res || !res.ok || !res.text) throw new Error((res && res.error) || `插件 ${meta.name || meta.id} 缺少 ${file}`)
    if (meta.style) {
      const css = await window.pf.pluginSource(meta.dir, String(meta.style))
      if (!css || !css.ok) throw new Error((css && css.error) || `插件 ${meta.name || meta.id} 样式读取失败`)
      let el = document.querySelector(`style[data-pf-plugin="${CSS.escape(String(meta.id))}"]`)
      if (!el) {
        el = document.createElement('style')
        el.dataset.pfPlugin = String(meta.id)
        document.head.appendChild(el)
      }
      el.textContent = css.text
    }
    const url = URL.createObjectURL(new Blob([res.text], { type: 'text/javascript' }))
    try {
      const mod = await import(/* @vite-ignore */ url)
      return mod.default || mod
    } finally {
      URL.revokeObjectURL(url)
    }
  })
}

function applyAppInfo(info) {
  appInfo.value = info || {}
  const manifests = Array.isArray(appInfo.value.pluginManifests) ? appInfo.value.pluginManifests : []
  const seenIds = new Set()
  dynamicPlugins.value = manifests
    .filter((m) => {
      if (!m || !m.id || !m.ui || seenIds.has(String(m.id))) return false
      seenIds.add(String(m.id))
      return true
    })
    .map((m) => ({
      id: String(m.id),
      name: String(m.name || m.id),
      category: String(m.category || '插件'),
      description: String(m.description || ''),
      component: dynamicPluginComponent(m),
    }))
  for (const id of dynamicPlugins.value.map((p) => p.id)) {
    if (!pluginOrder.value.includes(id)) pluginOrder.value.push(id)
  }
  if (enabledPlugins.value.length && !enabledPlugins.value.some((p) => p.id === current.value)) {
    current.value = enabledPlugins.value[0].id
  }
}

watch(current, saveWatch)
watch(pluginOrder, (value) => saveLocal('plugin_order', value), { deep: true })
watch(disabledPlugins, (value) => saveLocal('disabled_plugins', value), { deep: true })
watch(
  enabledPlugins,
  (list) => {
    if (!list.length) return
    if (!list.some((p) => p.id === current.value)) current.value = list[0].id
  },
)

function setEnabled(pluginId, enabled) {
  if (enabled) {
    disabledPlugins.value = disabledPlugins.value.filter((id) => id !== pluginId)
  } else if (!disabledPlugins.value.includes(pluginId)) {
    disabledPlugins.value = [...disabledPlugins.value, pluginId]
  }
}

const insertBeforeId = computed(() => {
  if (!draggingId.value || dropGap.value < 0) return ''
  const ids = pluginOrder.value.filter((id) => id !== draggingId.value)
  return dropGap.value >= ids.length ? '__end__' : ids[dropGap.value]
})
const insertAfterId = computed(() => {
  if (!draggingId.value || dropGap.value < 0) return ''
  const ids = pluginOrder.value.filter((id) => id !== draggingId.value)
  return dropGap.value >= ids.length ? ids[ids.length - 1] : ''
})

let managerDrag = null
let managerScroller = null
let managerPointerY = 0
let managerScrollFrame = 0
let suppressManagerClick = false
let managerClickTimer = 0

function findManagerScroller() {
  const modal = document.querySelector('.z-modal.is-visible')
  if (!modal) return null
  const candidates = [modal.querySelector('.z-modal__body'), ...modal.querySelectorAll('.z-modal__body *')].filter(Boolean)
  return candidates.find((el) => {
    if (el.scrollHeight <= el.clientHeight + 4) return false
    const overflow = getComputedStyle(el).overflowY
    return overflow === 'auto' || overflow === 'scroll'
  }) || null
}

function updateManagerDropGap() {
  if (!draggingId.value) return
  const siblings = [...document.querySelectorAll('.z-modal.is-visible .manager-item')]
    .filter((el) => el.dataset.pluginId !== draggingId.value)
  let gap = siblings.length
  for (let i = 0; i < siblings.length; i += 1) {
    const rect = siblings[i].getBoundingClientRect()
    if (managerPointerY < rect.top + rect.height / 2) {
      gap = i
      break
    }
  }
  dropGap.value = gap
}

function managerAutoScrollTick() {
  managerScrollFrame = 0
  if (!managerDrag?.active) return
  if (managerScroller) {
    const rect = managerScroller.getBoundingClientRect()
    const edge = 56
    let delta = 0
    if (managerPointerY < rect.top + edge) {
      delta = -Math.ceil((rect.top + edge - managerPointerY) / edge * 14)
    } else if (managerPointerY > rect.bottom - edge) {
      delta = Math.ceil((managerPointerY - (rect.bottom - edge)) / edge * 14)
    }
    if (delta) {
      const before = managerScroller.scrollTop
      managerScroller.scrollTop = before + delta
      if (managerScroller.scrollTop !== before) updateManagerDropGap()
    }
  }
  managerScrollFrame = requestAnimationFrame(managerAutoScrollTick)
}

function onManagerPointerDown(event) {
  if (event.button !== 0 || !event.isPrimary) return
  const header = event.target.closest('.z-collapse-item__header')
  if (!header) return
  if (event.target.closest('.z-switch, .z-collapse-item__fold, button, input, label')) return
  const item = header.closest('.manager-item')
  if (!item?.dataset.pluginId) return
  managerDrag = {
    id: item.dataset.pluginId,
    pointerId: event.pointerId,
    startX: event.clientX,
    startY: event.clientY,
    active: false,
  }
  window.addEventListener('pointermove', onManagerPointerMove)
  window.addEventListener('pointerup', onManagerPointerUp)
  window.addEventListener('pointercancel', onManagerPointerUp)
}

function onManagerPointerMove(event) {
  if (!managerDrag || event.pointerId !== managerDrag.pointerId) return
  if (!managerDrag.active) {
    if (Math.hypot(event.clientX - managerDrag.startX, event.clientY - managerDrag.startY) < 6) return
    managerDrag.active = true
    draggingId.value = managerDrag.id
    managerScroller = findManagerScroller()
    managerPointerY = event.clientY
    document.body.classList.add('manager-sorting')
    window.addEventListener('resize', updateManagerDropGap)
    managerScrollFrame = requestAnimationFrame(managerAutoScrollTick)
  }
  event.preventDefault()
  managerPointerY = event.clientY
  updateManagerDropGap()
}

function onManagerPointerUp(event) {
  if (!managerDrag || (event.pointerId !== undefined && event.pointerId !== managerDrag.pointerId)) return
  const drag = managerDrag
  if (drag.active && event.type !== 'pointercancel') {
    const next = pluginOrder.value.filter((id) => id !== drag.id)
    const gap = Math.max(0, Math.min(dropGap.value, next.length))
    next.splice(gap, 0, drag.id)
    pluginOrder.value = next
    suppressManagerClick = true
    clearTimeout(managerClickTimer)
    managerClickTimer = setTimeout(() => { suppressManagerClick = false }, 160)
  }
  if (managerScrollFrame) cancelAnimationFrame(managerScrollFrame)
  managerScrollFrame = 0
  managerDrag = null
  managerScroller = null
  draggingId.value = ''
  dropGap.value = -1
  document.body.classList.remove('manager-sorting')
  window.removeEventListener('pointermove', onManagerPointerMove)
  window.removeEventListener('pointerup', onManagerPointerUp)
  window.removeEventListener('pointercancel', onManagerPointerUp)
  window.removeEventListener('resize', updateManagerDropGap)
}

function onManagerClickCapture(event) {
  if (!suppressManagerClick) return
  event.stopPropagation()
  event.preventDefault()
  suppressManagerClick = false
}

function openData() { if (dataPath.value) window.pf.openPath(dataPath.value) }
function openFolder(sub) { if (dataPath.value) window.pf.openPath(joinPath(dataPath.value, sub)) }
async function reload() {
  if (reloading.value) return
  reloading.value = true
  const color = wipeColors[Math.floor(Math.random() * wipeColors.length)]
  try {
    // 使用 zui 官方 useWipe：转场盖住屏幕后在 onCovered 中重新挂载当前插件页面，
    // 再播放揭开动画；颜色随机取自 zui Wipe 示例的四种颜色。
    await wipe({
      text: 'RELOADING',
      color,
      onCovered: async () => {
        await new Promise((resolve) => setTimeout(resolve, 180))
        try { await api('/api/plugins/reload', { method: 'POST', body: {} }) } catch (_) {}
        try { applyAppInfo(await window.pf.appInfo()) } catch (_) {}
        reloadKey.value += 1
        await nextTick()
      },
    })
  } catch (_) {
    reloadKey.value += 1
  } finally {
    reloading.value = false
  }
}

onMounted(async () => {
  try {
    await initBackend()
    dataPath.value = dataDir()
    applyAppInfo(await window.pf.appInfo())
  } catch (e) {
    bootError.value = e.message || String(e)
    notifyError(bootError.value)
  } finally {
    appReady.value = true
  }
})
</script>
