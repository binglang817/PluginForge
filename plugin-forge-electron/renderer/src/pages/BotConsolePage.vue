<template>
  <div class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h3>Bot 控制台</h3>
          <p>AstrBot 面板、SnowCat QQ 客户端、OneBot 链路与守护进程的状态与控制</p>
        </div>
        <div class="row">
          <span class="muted small">{{ checkedAt ? `更新于 ${checkedAt}` : '' }}</span>
          <z-button size="small" @click="refresh">刷新</z-button>
        </div>
      </div>

      <div class="stats">
        <div v-for="item in stats" :key="item.key" class="stat" :class="item.ok ? 'ok' : 'bad'">
          <span class="dot"></span>
          <div class="stat-body">
            <div class="stat-name">{{ item.name }}</div>
            <div class="stat-val">{{ item.value }}</div>
            <div class="muted small">{{ item.sub }}</div>
          </div>
        </div>
      </div>

      <div class="row action-row">
        <z-button type="warning" size="small" :disabled="busy" @click="doAction('start')">一键启动</z-button>
        <z-button size="small" :disabled="busy" @click="ask('stop')">全部停止</z-button>
        <z-button size="small" :disabled="busy" @click="ask('restart')">重启</z-button>
        <span class="spacer"></span>
        <z-button size="small" @click="openPanel">打开 AstrBot 面板</z-button>
        <z-button size="small" @click="openQQ">打开 QQ 控制台</z-button>
      </div>

      <div v-if="notice" class="notice" :class="{ error: noticeError }">{{ notice }}</div>
      <div class="muted small hint">
        状态每 5 秒刷新。重启 / 停止会强制结束 QQ，可能丢失登录态（需要重新扫码）；机器人正常在线时请谨慎操作。
      </div>
    </div>

    <div class="card log-card">
      <div class="card-head">
        <div>
          <h3>日志</h3>
          <p>{{ logPath || '选择要查看的日志' }}</p>
        </div>
        <div class="row">
          <select class="inp log-kind" v-model="logKind" @change="loadLog">
            <option value="astrbot">AstrBot 日志</option>
            <option value="qq">QQ (SnowCat) 日志</option>
            <option value="watchdog">守护日志</option>
          </select>
          <z-button size="small" :disabled="loadingLog" @click="loadLog">刷新日志</z-button>
        </div>
      </div>
      <z-scrollbar :fixed="false" class="log-scroll">
        <pre class="log">{{ logText || '加载中…' }}</pre>
      </z-scrollbar>
    </div>

    <z-modal v-model="confirmOpen" title="确认操作" :width="480">
      <p>{{ confirmText }}</p>
      <p v-if="confirmAction === 'restart'" class="muted small">
        重启会先结束 QQ，再走一遍启动流程；快速登录可用时不需要扫码。
      </p>
      <template #footer>
        <div class="row">
          <z-button size="small" @click="confirmOpen = false">取消</z-button>
          <z-button type="danger" size="small" :disabled="busy" @click="confirmGo">{{ confirmLabel }}</z-button>
        </div>
      </template>
    </z-modal>
  </div>
</template>

<script setup>
import { computed, onActivated, onDeactivated, onMounted, onUnmounted, ref } from 'vue'
import { api, runJob } from '../api'
import { notifyError } from '../errors'

const st = ref(null)
const checkedAt = ref('')
const busy = ref(false)
const notice = ref('')
const noticeError = ref(false)
const logKind = ref('astrbot')
const logText = ref('')
const logPath = ref('')
const loadingLog = ref(false)
const confirmOpen = ref(false)
const confirmAction = ref('stop')

let timer = null

const stats = computed(() => {
  const s = st.value || {}
  const link = s.link || {}
  const guard = s.guard || {}
  return [
    { key: 'astrbot', name: 'AstrBot 面板', ok: !!(s.astrbot && s.astrbot.ok), value: s.astrbot && s.astrbot.ok ? '运行中' : '已停止', sub: '127.0.0.1:6185' },
    { key: 'qq', name: 'QQ 客户端', ok: !!(s.qq && s.qq.ok), value: s.qq && s.qq.ok ? '运行中' : '已停止', sub: '127.0.0.1:6099' },
    { key: 'link', name: 'QQ 链路', ok: !!link.ok, value: link.ok ? '已连接' : '未连接', sub: `6199${link.count ? ' · ' + link.count + ' 条' : ''}` },
    { key: 'guard', name: '守护进程', ok: !!guard.ok, value: guard.ok ? '运行中' : '未运行', sub: guard.count > 0 ? `watchdog · ${guard.count} 个` : 'watchdog.ps1' },
  ]
})

const confirmLabel = computed(() => (confirmAction.value === 'stop' ? '确认停止' : '确认重启'))
const confirmText = computed(() =>
  confirmAction.value === 'stop'
    ? '将停止 AstrBot、QQ (SnowCat) 与守护进程，机器人会离线。'
    : '将停止并重新启动 AstrBot、QQ 与守护进程。'
)

async function refresh() {
  try {
    const r = await api('/api/bot-console/state')
    st.value = r
    checkedAt.value = (r.checked_at || '').slice(11)
  } catch (e) {
    noticeError.value = true
    notice.value = `获取状态失败：${e.message}`
  }
}

async function loadLog() {
  loadingLog.value = true
  try {
    const r = await api(`/api/bot-console/log?kind=${encodeURIComponent(logKind.value)}&lines=200`)
    logText.value = r.text || '（空）'
    logPath.value = r.path || ''
  } catch (e) {
    logText.value = `读取日志失败：${e.message}`
  } finally {
    loadingLog.value = false
  }
}

function ask(action) {
  confirmAction.value = action
  confirmOpen.value = true
}

async function confirmGo() {
  confirmOpen.value = false
  await doAction(confirmAction.value)
}

async function doAction(action) {
  if (busy.value) return
  busy.value = true
  noticeError.value = false
  notice.value = action === 'start' ? '正在启动…' : action === 'stop' ? '正在停止…' : '正在重启…'
  try {
    const res = await runJob('/api/bot-console/action', { action })
    notice.value = (res && res.message) || '操作完成'
  } catch (e) {
    noticeError.value = true
    notice.value = e.message
    notifyError(e.message)
  } finally {
    busy.value = false
    refresh()
    loadLog()
  }
}

async function openPanel() {
  const url = (st.value && st.value.urls && st.value.urls.astrbot) || 'http://127.0.0.1:6185'
  await window.pf.openExternal(url)
}

async function openQQ() {
  const url = (st.value && st.value.urls && st.value.urls.qq) || 'http://127.0.0.1:6099/webui'
  await window.pf.openExternal(url)
}

function startTimer() {
  stopTimer()
  timer = setInterval(refresh, 5000)
}

function stopTimer() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

onMounted(() => {
  refresh()
  loadLog()
  startTimer()
})
onActivated(() => {
  refresh()
  startTimer()
})
onDeactivated(stopTimer)
onUnmounted(stopTimer)
</script>

<style scoped>
.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.stat {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 12px 14px;
  background: #1a1a1a;
  border: 1px solid #333;
  border-radius: 10px;
  min-width: 0;
}
.dot {
  width: 10px;
  height: 10px;
  margin-top: 5px;
  border-radius: 50%;
  flex: none;
  background: #f85149;
  box-shadow: 0 0 8px rgba(248, 81, 73, 0.6);
}
.stat.ok .dot {
  background: #3fb950;
  box-shadow: 0 0 8px rgba(63, 185, 80, 0.6);
}
.stat-body {
  min-width: 0;
}
.stat-name {
  color: #a6a6a6;
  font-size: 12px;
}
.stat-val {
  font-size: 18px;
  font-weight: 800;
  line-height: 1.35;
}
.stat.ok .stat-val {
  color: #3fb950;
}
.stat.bad .stat-val {
  color: #f85149;
}
.action-row {
  flex-wrap: wrap;
  margin-top: 12px;
}
.spacer {
  flex: 1 1 auto;
}
.hint {
  margin-top: 10px;
}
.notice {
  margin-top: 10px;
}
.log-kind {
  width: 190px;
  min-height: 30px;
  padding: 4px 8px;
  font-size: 12px;
}
.log-card {
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  min-height: 300px;
}
.log-card .log-scroll {
  flex: 1 1 auto;
  max-height: none;
}
@media (max-width: 1100px) {
  .stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
