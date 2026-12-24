<template>
  <div class="page">
    <div class="card">
      <div class="card-head"><div><h3>书籍链接</h3><p>支持书名 / pathWord / linovelib 链接 / CopyManga 链接</p></div></div>
      <div class="row">
        <z-input size="small" v-model="url" class="flex" placeholder="输入书名、pathWord，或粘贴 linovelib / CopyManga 链接" @keyup.enter="parse"></z-input>
        <z-button type="warning" size="small" :disabled="busy" @click="parse">解析目录</z-button>
      </div>
    </div>

    <div class="two-col">
      <div class="col">
        <div class="card">
          <div class="card-head"><div><h3>书籍信息</h3><p>解析后选择分卷</p></div></div>
          <div v-if="!book" class="empty-line">尚未解析</div>
          <template v-else>
            <div class="book-title">《{{ book.title }}》</div>
            <div class="meta">{{ book.author || '作者未知' }} · {{ book.site }} · {{ book.volume_count }} 卷 / {{ book.chapter_count }} 章</div>
           <div v-if="book.description" class="desc-wrap" :class="{ 'is-clamped': book.description.length > 90 && !descExpanded }">
            <div class="desc" :class="{ open: descExpanded }">{{ book.description }}</div>
            <z-button v-if="book.description.length > 90" size="small" class="desc-toggle" @click="descExpanded = !descExpanded">{{ descExpanded ? '收起简介' : '展开简介' }}</z-button>
          </div>
            <div class="volume-head">
              <span class="muted small">已选 {{ selectedCount }} 卷 · {{ selectedChapters }} 章</span>
              <span class="row"><z-button size="small" @click="setAll(true)">全选</z-button><z-button size="small" @click="setAll(false)">全不选</z-button></span>
            </div>
            <z-scrollbar :fixed="false" class="volumes-scroll">
              <div class="volumes">
                <div v-for="v in book.volumes" :key="v.index" class="volume-row">
                  <z-checkbox v-model="picked[v.index]" :disabled="busy" size="mini"></z-checkbox>
                  <span class="volume-name">{{ v.name }}</span><span class="muted small">{{ v.chapters }} 章</span>
                </div>
              </div>
            </z-scrollbar>
          </template>
        </div>

        <div class="card">
          <div class="card-head"><div><h3>生成设置</h3><p>每卷生成一个 DOCX，正文黑体、图片内嵌</p></div></div>
          <label class="field"><span>输出目录</span><div class="row"><z-input size="small" v-model="output" class="flex" :disabled="busy"></z-input><z-button size="small" :disabled="busy" @click="pickOutput">浏览…</z-button></div></label>
          <div class="grid3">
            <label class="field"><span>字号 (pt)</span><z-input size="small" type="number" v-model="fontSize" :disabled="busy"></z-input></label>
          </div>
        </div>
      </div>

      <div class="col">
        <div class="card task-card">
          <div class="card-head"><div><h3>下载任务</h3><p>逐章抓取并生成 DOCX</p></div></div>
          <z-progress :percent="progress" :size="10" />
          <div class="stage">{{ stage }}</div>
          <div class="row">
            <z-button v-if="!busy" type="warning" size="small" :disabled="!book || !selectedCount" @click="download">开始生成</z-button>
            <z-button v-if="!busy && resumePayload" size="small" @click="resumeDownload">继续（重试）</z-button>
            <z-button v-if="busy" type="danger" size="small" @click="cancel">停止</z-button>
            <z-button size="small" :disabled="busy" @click="openOutput">打开输出</z-button>
          </div>
          <div v-if="!busy && resumePayload" class="muted small">从断点继续，已完成的卷和章节不会重下</div>
          <div v-if="resultText" class="muted small">{{ resultText }}</div>
        </div>
        <div class="card log-card">
          <div class="card-head"><div><h3>日志</h3><p>逐章抓取与生成过程</p></div></div>
          <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\n') || '运行日志会显示在这里…' }}</pre></z-scrollbar>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { cancelJob, dataDir, joinPath, runJob, saveLocal, useLocal } from '../api'
import { notifyError } from '../errors'

const url = ref(useLocal('novel3.last_url', ''))
const output = ref(useLocal('novel3.output_dir', joinPath(dataDir(), 'output', 'novel-v3')))
const fontSize = ref(useLocal('novel3.font_size', 12))
const book = ref(null)
const descExpanded = ref(false)
const picked = ref({})
const busy = ref(false)
const progress = ref(0)
const stage = ref('等待解析')
const logs = ref([])
const jobId = ref('')
const resultText = ref('')
const resumePayload = ref(null)
const verifyCookie = ref('')
let stopRequested = false
const selectedCount = computed(() => book.value ? book.value.volumes.filter((v) => picked.value[v.index]).length : 0)
const selectedChapters = computed(() => book.value ? book.value.volumes.filter((v) => picked.value[v.index]).reduce((a, v) => a + v.chapters, 0) : 0)
for (const [k, v] of Object.entries({ 'novel3.last_url': url, 'novel3.output_dir': output, 'novel3.font_size': fontSize })) watch(v, (val) => saveLocal(k, val))

function setAll(v) { if (book.value) for (const item of book.value.volumes) picked.value[item.index] = v }
async function pickOutput() { const p = await window.pf.openDirectory({ title: '选择输出目录', defaultPath: output.value }); if (p) output.value = p }
function openOutput() { if (output.value) window.pf.openPath(output.value) }
function isChallengeError(message) {
  return /人机验证|人機驗證|人机阅读|人機閱讀|cloudflare|challenge/i.test(String(message || ''))
}
function verifyUrlFor(message) {
  const found = String(message || '').match(/https?:\/\/[^\s，。；）)】"'<>]+/)
  if (found) return found[0].replace(/[),.;]+$/, '')
  return url.value.trim() || 'https://www.linovelib.com/'
}
async function askHumanVerify(message) {
  if (!window.pf?.openVerify) return false
  stage.value = '检测到人机验证，请在弹出的窗口中亲自完成验证，完成后关闭该窗口…'
  try {
    const result = await window.pf.openVerify(verifyUrlFor(message))
    if (result && result.ok && result.cookie) { verifyCookie.value = result.cookie; return true }
  } catch (e) { notifyError(String(e?.message || e)) }
  return false
}
async function parse() {
  if (busy.value || !url.value.trim()) return
  busy.value = true; progress.value = 0; stage.value = '正在获取书籍信息…'; book.value = null; logs.value = [`解析：${url.value}`]; resultText.value = ''; resumePayload.value = null
  try {
    let verifyAttempts = 0
    while (true) {
      try {
        const result = await runJob('/api/novel3/parse', { url: url.value, output_dir: output.value, font_size: fontSize.value, cookie: verifyCookie.value || undefined }, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs })
        book.value = result; const p = {}; for (const v of result.volumes) p[v.index] = true; picked.value = p
        descExpanded.value = false
        stage.value = '解析完成，请选择分卷后开始生成'; progress.value = 100
        return
      } catch (e) {
        if (isChallengeError(e.message) && verifyAttempts < 3) {
          verifyAttempts += 1
          if (await askHumanVerify(e.message)) continue
        }
        throw e
      }
    }
  } catch (e) { stage.value = e.message; notifyError(e.message) }
  finally { busy.value = false; jobId.value = '' }
}
function downloadPayload() {
  return {
    token: book.value.token, url: url.value,
    volumes: book.value.volumes.filter((v) => picked.value[v.index]).map((v) => v.index),
    output_dir: output.value, font_size: fontSize.value,
  }
}
async function runDownload(payload) {
  stopRequested = false
  busy.value = true; progress.value = 0
  stage.value = payload.resume ? '从断点继续…' : `准备生成 ${selectedCount.value} 卷…`
  logs.value = []; resultText.value = ''
  try {
    let current = payload
    let verifyAttempts = 0
    while (true) {
      try {
        const result = await runJob('/api/novel3/download', current, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs })
        stage.value = `完成 · ${result.volumes} 卷 · ${result.chapter_count} 章 · ${result.image_count} 张插图`
        resultText.value = result.paths.length ? `保存位置：${result.paths[0]}` : ''; progress.value = 100
        resumePayload.value = null
        return
      } catch (e) {
        if (isChallengeError(e.message) && verifyAttempts < 3) {
          verifyAttempts += 1
          if (await askHumanVerify(e.message)) {
            if (stopRequested) throw new Error('已停止')
            current = { ...current, cookie: verifyCookie.value, resume: true }
            resumePayload.value = current
            progress.value = 0; logs.value = []; stage.value = '人机验证完成，正在从断点继续…'
            continue
          }
        }
        if (stopRequested) throw new Error('已停止')
        throw e
      }
    }
  } catch (e) {
    if (e.message === '已停止' || stopRequested) stage.value = '已停止，可点击「继续（重试）」从断点继续'
    else {
      stage.value = e.message
      notifyError(e.message)
      if (e.message.includes('已失效')) resumePayload.value = null
    }
  }
  finally { busy.value = false; jobId.value = '' }
}
async function download() {
  if (busy.value || !book.value || !selectedCount.value) return
  const payload = downloadPayload()
  resumePayload.value = payload
  await runDownload(payload)
}
async function resumeDownload() {
  if (busy.value || !resumePayload.value) return
  await runDownload({ ...resumePayload.value, resume: true })
}
function cancel() {
  stopRequested = true
  stage.value = '正在停止…'
  window.pf.closeVerify?.()
  cancelJob(jobId.value)
}
</script>

<style scoped>
.two-col { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr); gap: 14px; flex: 1; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.empty-line { color: #777; padding: 8px 0; }
.book-title { font-size: 19px; font-weight: 800; margin-bottom: 4px; }
.meta { color: #999; font-size: 12px; margin-bottom: 6px; }
.desc-wrap { position: relative; }
.desc { color: #aaa; font-size: 12px; line-height: 1.5; white-space: pre-wrap; max-height: 90px; overflow: hidden; }
.desc.open { max-height: none; }
.desc-wrap.is-clamped::after { content: ''; position: absolute; left: 0; right: 0; bottom: 26px; height: 22px; background: linear-gradient(transparent, #222); pointer-events: none; }
.desc-toggle { margin-top: 4px; }
.volume-head { display: flex; justify-content: space-between; align-items: center; margin-top: 12px; border-top: 1px solid #333; padding-top: 8px; }
.volumes-scroll { max-height: 190px; height: auto; margin-top: 6px; }
.volumes { padding-right: 24px; }
.volume-row { display: flex; gap: 8px; align-items: center; padding: 6px 4px; border-bottom: 1px solid #242424; cursor: pointer; }
.volume-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.grid3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.grid3 + .row { margin-top: 18px; }
.task-card { flex: none; }
.log-card { display: flex; flex-direction: column; flex: 1; min-height: 320px; }
.stage { min-height: 20px; margin: 4px 0 10px; color: #aaa; font-size: 12px; }
</style>
