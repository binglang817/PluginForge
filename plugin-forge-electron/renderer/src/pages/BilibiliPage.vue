<template>
  <div class="page">
    <div class="card">
      <div class="card-head"><div><h3>视频链接</h3><p>支持 bilibili.com 的视频 / 番剧 / 分P / 合集，以及 b23.tv 短链</p></div></div>
      <div class="row">
        <z-input size="small" v-model="url" class="flex" placeholder="粘贴 Bilibili 链接或 BV 号，例如 https://www.bilibili.com/video/BV1GJ411x7h7" @keyup.enter="parse"></z-input>
        <z-button size="small" :disabled="busy" @click="paste">粘贴</z-button>
        <z-button type="warning" size="small" :disabled="busy" @click="parse">解析</z-button>
      </div>
    </div>

    <div class="two-col">
      <div class="col">
        <div class="card result-card">
          <div class="card-head"><div><h3>解析结果</h3><p>粘贴链接后点击「解析」</p></div></div>
          <div v-if="!info" class="empty-line">尚未解析</div>
          <template v-else>
            <div class="result-title">{{ info.title }}</div>
            <div class="meta">{{ [info.uploader, fmtDuration(info.duration), info.id].filter(Boolean).join('  ·  ') }}</div>
            <z-scrollbar :fixed="false" v-if="info.description" class="desc-scroll">
              <div class="desc">{{ info.description }}</div>
            </z-scrollbar>
            <z-scrollbar :fixed="false" v-if="info.is_playlist" class="parts-scroll">
              <div class="parts">
                <div class="muted small">分P / 条目（{{ info.entries.length }}）</div>
                <div v-for="(e, i) in info.entries" :key="i" class="part-row">
                  <z-checkbox v-model="picked[i]" :disabled="busy" size="mini"></z-checkbox>
                  <span class="part-index">{{ String(i + 1).padStart(2, '0') }}</span>
                  <span class="part-title">{{ e.title }}</span>
                  <span class="muted small">{{ fmtDuration(e.duration) }}</span>
                </div>
              </div>
            </z-scrollbar>
          </template>
        </div>

        <div class="card">
          <div class="card-head"><div><h3>下载设置</h3><p>yt-dlp + 内置 ffmpeg</p></div></div>
          <label class="field"><span>输出目录</span>
            <div class="row"><z-input size="small" v-model="output" class="flex" :disabled="busy"></z-input><z-button size="small" :disabled="busy" @click="pickOutput">浏览…</z-button></div>
          </label>
          <div class="grid2">
            <label class="field"><span>清晰度</span>
              <z-select size="small" v-model="quality" :disabled="busy">
                <z-option v-for="q in qualities" :key="q[1]" :value="q[1]" :label="q[0]"></z-option>
              </z-select>
            </label>
            <label class="field"><span>封装格式</span>
              <z-select size="small" v-model="container" :disabled="busy || quality === 'bestaudio/best'">
                <z-option value="MP4" label="MP4"></z-option><z-option value="MKV" label="MKV"></z-option>
              </z-select>
            </label>
          </div>
          <label class="field"><span>Cookie（用于登录后才能看的高画质）</span>
            <z-select size="small" v-model="cookie" :disabled="busy">
              <z-option value="none" label="不使用（匿名清晰度）"></z-option>
              <z-option value="edge" label="从 Edge 读取"></z-option>
              <z-option value="chrome" label="从 Chrome 读取"></z-option>
              <z-option value="firefox" label="从 Firefox 读取"></z-option>
              <z-option value="file" label="Cookies 文件（Netscape 格式）"></z-option>
            </z-select>
          </label>
          <div v-if="browserName" class="cookie-hint">使用 {{ browserName }} Cookie 时不必关闭浏览器；如果 Cookie 数据库被占用而读取失败，程序会自动改用匿名下载（可能无法获得登录后的高画质）。需要登录后的高画质时，建议改用 cookies.txt 文件。</div>
          <div v-if="cookie === 'file'" class="row cookie-file-row">
            <z-input size="small" v-model="cookieFile" class="flex" placeholder="cookies.txt 路径" :disabled="busy"></z-input>
            <z-button size="small" :disabled="busy" @click="pickCookie">导入 cookies.txt</z-button>
          </div>
          <div v-if="cookie === 'file' && cookieFile" class="cookie-saved">已记住此 Cookie 文件，下次启动自动使用。</div>
          <div class="row checks">
            <div class="check-line"><z-switch v-model="subtitles" :disabled="busy"></z-switch><span>下载字幕（转为 SRT）</span></div>
            <div class="check-line"><z-switch v-model="cover" :disabled="busy"></z-switch><span>保存封面图</span></div>
          </div>
        </div>
      </div>

      <div class="col">
        <div class="card">
          <div class="card-head"><div><h3>下载任务</h3><p>解析完成后开始下载</p></div></div>
          <z-progress :percent="progress" :size="10" />
          <div class="stage">{{ stage }}</div>
          <div class="row">
            <z-button v-if="!busy" type="warning" size="small" :disabled="!canStart" @click="download">开始下载</z-button>
            <z-button v-else type="danger" size="small" @click="cancel">停止</z-button>
            <z-button size="small" :disabled="busy" @click="openOutput">打开目录</z-button>
          </div>
          <div v-if="resultText" class="muted small">{{ resultText }}</div>
        </div>
        <div class="card log-card">
          <div class="card-head"><div><h3>日志</h3><p>解析、下载与合并过程</p></div></div>
          <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\n') || '运行日志会显示在这里…' }}</pre></z-scrollbar>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api, basename, cancelJob, dataDir, fmtDuration, joinPath, runJob, saveLocal, useLocal } from '../api'
import { notifyError } from '../errors'

const qualities = [
  ['最佳画质', 'bestvideo*+bestaudio/best'], ['2160P', 'bestvideo*[height<=2160]+bestaudio/best[height<=2160]'],
  ['1080P', 'bestvideo*[height<=1080]+bestaudio/best[height<=1080]'], ['720P', 'bestvideo*[height<=720]+bestaudio/best[height<=720]'],
  ['480P', 'bestvideo*[height<=480]+bestaudio/best[height<=480]'], ['360P', 'bestvideo*[height<=360]+bestaudio/best[height<=360]'],
  ['仅音频（M4A）', 'bestaudio/best'],
]
const url = ref(useLocal('bili.last_url', ''))
const output = ref(useLocal('bili.output_dir', joinPath(dataDir(), 'output', 'bilibili')))
const quality = ref(useLocal('bili.quality', 'bestvideo*+bestaudio/best'))
const container = ref(useLocal('bili.container', 'MP4'))
const cookie = ref(useLocal('bili.cookie', 'none'))
const cookieFile = ref(useLocal('bili.cookie_file', ''))
const subtitles = ref(useLocal('bili.subtitles', true))
const cover = ref(useLocal('bili.cover', false))
const info = ref(null)
const picked = ref([])
const busy = ref(false)
const progress = ref(0)
const stage = ref('等待解析')
const logs = ref([])
const jobId = ref('')
const resultText = ref('')
const canStart = computed(() => !!info.value && (!info.value.is_playlist || picked.value.some(Boolean)))
const browserName = computed(() => ({ edge: 'Edge', chrome: 'Chrome', firefox: 'Firefox' }[cookie.value] || ''))
for (const [k, v] of Object.entries({ 'bili.last_url': url, 'bili.output_dir': output, 'bili.quality': quality, 'bili.container': container, 'bili.cookie': cookie, 'bili.cookie_file': cookieFile, 'bili.subtitles': subtitles, 'bili.cover': cover })) watch(v, (val) => saveLocal(k, val))

function opts() {
  return { cookie: cookie.value, cookie_file: cookieFile.value }
}
async function paste() { try { url.value = await navigator.clipboard.readText() } catch (_) {} }
async function pickOutput() { const p = await window.pf.openDirectory({ title: '选择保存目录', defaultPath: output.value }); if (p) output.value = p }
async function pickCookie() {
  const p = await window.pf.openFile({ title: '选择 cookies.txt', filters: [{ name: 'Cookies', extensions: ['txt'] }] })
  if (!p.length) return
  try {
    const saved = await api('/api/cookies/import', { method: 'POST', body: { path: p[0] } })
    cookieFile.value = saved.path
    cookie.value = 'file'
  } catch (e) {
    notifyError(e.message)
  }
}
function openOutput() { if (output.value) window.pf.openPath(output.value) }
async function parse() {
  if (busy.value || !url.value.trim()) return
  busy.value = true; progress.value = 0; stage.value = '正在读取视频信息…'; info.value = null; logs.value = [`解析：${url.value}`]; resultText.value = ''
  try {
    const result = await runJob('/api/bili/parse', { url: url.value, ...opts() }, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; if (s.logs.length) logs.value = s.logs })
    info.value = result.info; url.value = result.url
    picked.value = (result.info.entries || []).map(() => true)
    stage.value = '解析完成，可以开始下载'; progress.value = 100
  } catch (e) { stage.value = e.message; notifyError(e.message) }
  finally { busy.value = false; jobId.value = '' }
}
function items() {
  if (!info.value) return []
  if (info.value.is_playlist) return info.value.entries.filter((_, i) => picked.value[i])
  return [{ title: info.value.title, url: info.value.url }]
}
async function download() {
  if (busy.value || !info.value) return
  busy.value = true; progress.value = 0; stage.value = '准备下载…'; logs.value = [`开始下载 ${items().length} 个条目`]; resultText.value = ''
  try {
    const result = await runJob('/api/bili/download', { url: url.value, items: items(), output_dir: output.value, quality: quality.value, container: container.value.toLowerCase(), subtitles: subtitles.value, cover: cover.value, ...opts() }, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; if (s.logs.length) logs.value = s.logs })
    stage.value = `完成 ${result.count} / ${result.items} 个条目`; progress.value = 100; resultText.value = `保存目录：${result.dir}`
  } catch (e) {
    if (e.message === '已停止') stage.value = '已停止'
    else { stage.value = e.message; notifyError(e.message) }
  }
  finally { busy.value = false; jobId.value = '' }
}
function cancel() { cancelJob(jobId.value) }
onMounted(async () => {
  try {
    const saved = await api('/api/cookies/bilibili')
    if (saved.exists) {
      cookieFile.value = saved.path
      cookie.value = 'file'
    }
  } catch (_) {}
})
</script>

<style scoped>
.two-col { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr); gap: 14px; flex: 1; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.result-card { min-height: 150px; }
.empty-line { color: #777; padding: 8px 0; }
.result-title { font-size: 19px; font-weight: 800; margin-bottom: 4px; }
.meta { color: #999; font-size: 12px; margin-bottom: 6px; }
.desc-scroll { max-height: 132px; height: auto; }
.parts-scroll { margin-top: 12px; border-top: 1px solid #333; padding-top: 8px; max-height: 220px; height: auto; }
.desc {
  padding-right: 24px;
  color: #aaa;
  font-size: 12px;
  line-height: 1.5;
  white-space: pre-wrap;
  overscroll-behavior: contain;
}
.parts { padding-right: 24px; }
.part-row { display: flex; gap: 8px; align-items: center; padding: 6px 4px; border-bottom: 1px solid #242424; cursor: pointer; }
.part-index { color: #ffde00; font-family: "Cascadia Mono", Consolas, monospace; font-size: 11px; }
.part-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.checks { flex-wrap: wrap; gap: 14px 22px; margin-top: 16px; padding-top: 14px; border-top: 1px solid #343434; }
.cookie-hint { margin-top: 10px; padding: 7px 10px; border-left: 3px solid #ffde00; background: #191919; color: #cfcfcf; font-size: 11px; line-height: 1.55; }
.cookie-file-row { margin-top: 10px; }
.cookie-saved { margin-top: 8px; color: #91bc00; font-size: 11px; font-weight: 700; }
.log-card { display: flex; flex-direction: column; flex: 1; min-height: 260px; }
.stage { min-height: 20px; margin: 4px 0 10px; color: #aaa; font-size: 12px; }
</style>
