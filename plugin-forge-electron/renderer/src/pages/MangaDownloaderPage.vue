<template>
  <div class="page manga-page">
    <div class="card">
      <div class="card-head">
        <div>
          <h3>漫画下载</h3>
          <p>支持瓜子漫画（guazimanhua.com）与包子漫画（cn.cnbzmg.com / baozimh.com）；可直接粘贴作品链接或章节链接。</p>
        </div>
        <div class="source-picker">
          <span class="muted small">搜索来源</span>
          <z-radio-group v-model="source">
            <z-radio-button value="guazi">瓜子漫画</z-radio-button>
            <z-radio-button value="bzmg">包子漫画</z-radio-button>
          </z-radio-group>
        </div>
      </div>

      <div class="row">
        <z-input
          size="small"
          v-model="url"
          class="flex"
          :disabled="busy"
          placeholder="粘贴漫画主页或章节链接，例如 https://www.guazimanhua.com/comic.php?id=..."
          @keyup.enter="loadByUrl()"
        ></z-input>
        <z-button type="warning" size="small" :disabled="busy || !url.trim()" @click="loadByUrl()">解析链接</z-button>
      </div>

      <div class="row search-row">
        <z-input
          size="small"
          v-model="keyword"
          class="flex"
          :disabled="busy"
          placeholder="或输入漫画名 / 作者名搜索"
          @keyup.enter="search"
        ></z-input>
        <z-button size="small" :disabled="busy || !keyword.trim()" @click="search">搜索</z-button>
      </div>

      <div v-if="lastSearchSource || searchResults.length" class="search-summary muted small">
        <template v-if="searchResults.length">
          搜索结果 · {{ lastSearchSource }} · 显示 {{ searchResults.length }} / {{ searchTotal }} 个
          <span v-if="searchTotal > searchResults.length">（仅显示第一页；可直接粘贴作品链接）</span>
        </template>
        <template v-else>没有找到「{{ lastSearchQuery }}」相关的漫画，请换个关键词或直接粘贴作品链接。</template>
      </div>

      <div v-if="searchResults.length" class="search-results">
        <button
          v-for="item in searchResults"
          :key="item.url"
          type="button"
          class="search-result"
          :disabled="busy"
          @click="openSearchResult(item)"
        >
          <span class="sr-title">{{ item.title }}</span>
          <span class="sr-meta muted small">
            {{ item.author || '作者未知' }}
            <template v-if="item.tags && item.tags.length"> · {{ item.tags.join(' / ') }}</template>
            <template v-if="item.status"> · {{ item.status }}</template>
            <template v-if="item.score"> · {{ item.score }} 分</template>
          </span>
          <span class="sr-source muted small">{{ item.source_name }}</span>
        </button>
      </div>
    </div>

    <div class="two-col">
      <div class="col">
        <div class="card">
          <div class="card-head">
            <div><h3>作品与章节</h3><p>解析后选择要下载的章节</p></div>
          </div>
          <div v-if="!comic" class="empty-line">尚未解析。粘贴链接后点「解析链接」，或先搜索作品。</div>
          <template v-else>
            <div class="comic-top">
              <img v-if="comic.cover" class="comic-cover" :src="comic.cover" alt="" referrerpolicy="no-referrer" />
              <div class="comic-info">
                <div class="book-title">《{{ comic.title }}》</div>
                <div class="meta">
                  {{ comic.author || '作者未知' }} · {{ comic.source_name }}
                  <template v-if="comic.status"> · {{ comic.status }}</template>
                  · 共 {{ comic.chapter_count }} 话
                </div>
                <div v-if="comic.tags && comic.tags.length" class="tag-line muted small">{{ comic.tags.join(' / ') }}</div>
                <div
                  v-if="comic.description"
                  class="desc-wrap"
                  :class="{ 'is-clamped': comic.description.length > 110 && !descExpanded }"
                >
                  <div class="desc" :class="{ open: descExpanded }">{{ comic.description }}</div>
                  <z-button
                    v-if="comic.description.length > 110"
                    size="small"
                    class="desc-toggle"
                    @click="descExpanded = !descExpanded"
                  >{{ descExpanded ? '收起简介' : '展开简介' }}</z-button>
                </div>
              </div>
            </div>

            <div class="chapter-head">
              <span class="muted small">已选 {{ selectedCount }} 话 / 共 {{ comic.chapter_count }} 话</span>
              <span class="row chapter-buttons">
                <z-button size="small" :disabled="busy" @click="setAll(true)">全选</z-button>
                <z-button size="small" :disabled="busy" @click="setAll(false)">全不选</z-button>
              </span>
            </div>
            <div class="row range-row">
              <span class="muted small">按范围选择</span>
              <z-input size="small" type="number" v-model="rangeStart" class="range-input" :disabled="busy"></z-input>
              <span class="muted small">到</span>
              <z-input size="small" type="number" v-model="rangeEnd" class="range-input" :disabled="busy"></z-input>
              <z-button size="small" :disabled="busy" @click="selectRange">应用范围</z-button>
            </div>
            <z-scrollbar :fixed="false" class="chapters-scroll">
              <div class="chapters">
                <label v-for="c in comic.chapters" :key="c.index" class="chapter-row">
                  <input type="checkbox" class="chk" v-model="picked[c.index]" :disabled="busy" />
                  <span class="chapter-number">{{ String(c.index).padStart(3, '0') }}</span>
                  <span class="chapter-title">{{ c.title }}</span>
                </label>
              </div>
            </z-scrollbar>
          </template>
        </div>

        <div class="card">
          <div class="card-head"><div><h3>下载设置</h3><p>文件名：漫画名 起-止话（单话为 漫画名 N话）；PDF 可合并多话，已有文件自动跳过</p></div></div>
          <div class="field">
            <span>输出目录</span>
            <div class="row">
              <z-input size="small" v-model="output" class="flex" :disabled="busy"></z-input>
              <z-button size="small" :disabled="busy" @click="pickOutput">浏览…</z-button>
            </div>
          </div>
          <div class="field">
            <span>输出格式</span>
            <z-radio-group v-model="format" :disabled="busy">
              <z-radio-button value="cbz">CBZ 漫画包</z-radio-button>
              <z-radio-button value="pdf">PDF</z-radio-button>
            </z-radio-group>
            <span class="muted small">{{ formatHint }}</span>
          </div>
          <div v-if="format === 'pdf'" class="field">
            <div class="row">
              <z-input size="small" type="number" v-model="groupSize" class="group-input" :min="1" :max="50" :disabled="busy"></z-input>
              <span class="muted small">话 / PDF（1 = 每话单独一个；最多 50）</span>
            </div>
          </div>
        </div>

      </div>

      <div class="col">
        <div class="card task-card">
          <div class="card-head"><div><h3>下载任务</h3><p>抓取章节图片并生成文件</p></div></div>
          <z-progress :percent="progress" :size="10"></z-progress>
          <div class="stage">{{ stage }}</div>
          <div class="row">
            <z-button v-if="!busy" type="warning" size="small" :disabled="!comic || !selectedCount" @click="startDownload">开始下载</z-button>
            <z-button v-if="busy" type="danger" size="small" @click="stop">停止</z-button>
            <z-button size="small" :disabled="busy" @click="openOutput">打开输出</z-button>
          </div>
          <div v-if="resultText" class="muted small result-text">{{ resultText }}</div>
          <div class="muted small legal-note">请仅下载你有权保存的漫画，支持原作者与正版平台。</div>
        </div>

        <div class="card log-card">
          <div class="card-head"><div><h3>日志</h3><p>搜索、解析与下载过程</p></div></div>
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

const url = ref(useLocal('manga.last_url', ''))
const keyword = ref('')
const source = ref(useLocal('manga.source', 'guazi'))
const format = ref(useLocal('manga.format', 'cbz'))
const groupSize = ref(useLocal('manga.pdf_group_size', 1))
const output = ref(useLocal('manga.output_dir', joinPath(dataDir(), 'output', 'manga')))
const comic = ref(null)
const descExpanded = ref(false)
const picked = ref({})
const rangeStart = ref(1)
const rangeEnd = ref(1)
const searchResults = ref([])
const searchTotal = ref(0)
const lastSearchSource = ref('')
const lastSearchQuery = ref('')
const busy = ref(false)
const progress = ref(0)
const stage = ref('等待解析')
const logs = ref([])
const jobId = ref('')
const resultText = ref('')
const lastFolder = ref('')

const sourceLabel = { guazi: '瓜子漫画', bzmg: '包子漫画' }
const selectedChapters = computed(() => {
  if (!comic.value) return []
  return comic.value.chapters.filter((c) => picked.value[c.index])
})
const selectedCount = computed(() => selectedChapters.value.length)
const formatHint = computed(() => (
  format.value === 'pdf'
    ? `PDF 可直接用浏览器或 PDF 阅读器打开；当前每 ${Math.max(1, Number(groupSize.value) || 1)} 话合并一个 PDF。`
    : 'CBZ 是图片 ZIP 漫画包，可用漫画阅读器或解压软件打开；保留站点原图格式。'
))

for (const [key, item] of Object.entries({
  'manga.last_url': url,
  'manga.source': source,
  'manga.format': format,
  'manga.pdf_group_size': groupSize,
  'manga.output_dir': output,
})) watch(item, (value) => saveLocal(key, value))

function fail(error) {
  if (error && error.name === 'JobCancelled') {
    stage.value = '已停止'
    return
  }
  const message = String((error && error.message) || error || '操作失败')
  stage.value = message
  notifyError(message)
}

function resetState() {
  progress.value = 0
  logs.value = []
  resultText.value = ''
  lastFolder.value = ''
}

async function search() {
  const query = keyword.value.trim()
  if (busy.value || !query) return
  busy.value = true
  resetState()
  stage.value = '正在搜索…'
  searchResults.value = []
  lastSearchSource.value = sourceLabel[source.value] || source.value
  lastSearchQuery.value = query
  searchTotal.value = 0
  try {
    const result = await runJob('/api/plugin/manga-downloader/search', { query, source: source.value }, tick)
    searchResults.value = result.items || []
    searchTotal.value = result.total || searchResults.value.length
    stage.value = searchResults.value.length ? `找到 ${searchResults.value.length} 个结果，点击即可解析` : '没有找到结果'
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
    jobId.value = ''
  }
}

function tick(state) {
  jobId.value = state.id || jobId.value
  progress.value = state.progress || 0
  stage.value = state.stage || stage.value
  logs.value = state.logs || []
}

async function loadByUrl(target) {
  if (busy.value) return
  const address = String(target || url.value || '').trim()
  if (!address) return
  url.value = address
  busy.value = true
  resetState()
  stage.value = '正在解析作品和章节…'
  comic.value = null
  try {
    const result = await runJob('/api/plugin/manga-downloader/detail', { url: address }, tick)
    comic.value = result
    descExpanded.value = false
    source.value = result.source || source.value
    picked.value = {}
    rangeStart.value = 1
    rangeEnd.value = 1
    stage.value = `解析完成：共 ${result.chapter_count} 话，请选择章节`
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
    jobId.value = ''
  }
}

function openSearchResult(item) {
  url.value = item.url
  source.value = item.source || source.value
  loadByUrl(item.url)
}

function setAll(value) {
  if (!comic.value) return
  const next = {}
  if (value) for (const c of comic.value.chapters) next[c.index] = true
  picked.value = next
}

function selectRange() {
  if (!comic.value) return
  const total = comic.value.chapter_count
  let start = Math.max(1, Math.min(total, Number(rangeStart.value) || 1))
  let end = Math.max(1, Math.min(total, Number(rangeEnd.value) || start))
  if (start > end) [start, end] = [end, start]
  rangeStart.value = start
  rangeEnd.value = end
  const next = {}
  for (let index = start; index <= end; index += 1) next[index] = true
  picked.value = next
}

async function pickOutput() {
  const path = await window.pf.openDirectory({ title: '选择漫画输出目录', defaultPath: output.value })
  if (path) output.value = path
}

function openOutput() {
  const target = lastFolder.value || output.value
  if (target) window.pf.openPath(target)
}

async function startDownload() {
  if (busy.value || !comic.value || !selectedCount.value) return
  busy.value = true
  resetState()
  stage.value = `准备下载 ${selectedCount.value} 话…`
  try {
    const result = await runJob('/api/plugin/manga-downloader/download', {
      source: comic.value.source,
      title: comic.value.title,
      author: comic.value.author,
      chapters: selectedChapters.value.map((c) => ({ index: c.index, title: c.title, url: c.url })),
      output_dir: output.value,
      format: format.value,
      group_size: Number(groupSize.value) || 1,
    }, tick)
    lastFolder.value = result.folder || ''
    resultText.value = `已生成 ${result.files.length} 个文件，共 ${result.image_count} 张图片${result.skipped ? `，跳过 ${result.skipped} 个已有文件` : ''}`
    stage.value = '全部完成'
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
    jobId.value = ''
  }
}

function stop() {
  if (jobId.value) {
    stage.value = '正在停止…'
    cancelJob(jobId.value)
  }
}
</script>

<style scoped>
.manga-page { gap: 14px; }
.source-picker { display: flex; flex-direction: column; gap: 5px; align-items: flex-end; flex: none; }
.source-picker :deep(.z-radio-group) { flex-wrap: nowrap; }
.search-row { margin-top: 8px; }
.search-summary { margin-top: 12px; }
.search-results { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; max-height: 156px; overflow: auto; padding-right: 4px; }
.search-result { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 2px 8px; text-align: left; border: 1px solid #343434; background: #1c1c1c; color: #fff; border-radius: 6px; padding: 8px 10px; cursor: pointer; }
.search-result:hover { border-color: #ffde00; background: #272727; }
.search-result:disabled { cursor: default; opacity: .65; }
.sr-title { font-weight: 800; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sr-meta { grid-column: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sr-source { grid-column: 2; grid-row: 1 / span 2; align-self: center; color: #ffde00; }
.two-col { display: grid; grid-template-columns: minmax(0, 1.08fr) minmax(0, .92fr); gap: 14px; flex: 1; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.empty-line { color: #777; padding: 8px 0; }
.comic-top { display: flex; gap: 12px; align-items: flex-start; }
.comic-cover { width: 86px; height: 116px; flex: none; object-fit: cover; border-radius: 5px; background: #181818; border: 1px solid #333; }
.comic-info { min-width: 0; flex: 1; }
.book-title { font-size: 19px; font-weight: 800; margin-bottom: 4px; }
.meta { color: #999; font-size: 12px; margin-bottom: 6px; }
.tag-line { margin-bottom: 6px; }
.desc-wrap { position: relative; }
.desc { color: #aaa; font-size: 12px; line-height: 1.55; white-space: pre-wrap; max-height: 94px; overflow: hidden; }
.desc.open { max-height: none; }
.desc-wrap.is-clamped::after { content: ''; position: absolute; left: 0; right: 0; bottom: 26px; height: 22px; background: linear-gradient(transparent, #222); pointer-events: none; }
.desc-toggle { margin-top: 4px; }
.chapter-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 14px; border-top: 1px solid #333; padding-top: 10px; }
.range-row { margin-top: 8px; flex-wrap: wrap; }
.range-input { width: 64px; flex: none; }
.group-input { width: 66px; flex: none; }
.chapters-scroll { max-height: 315px; height: auto; margin-top: 8px; }
.chapters { padding-right: 20px; }
.chapter-row { display: flex; gap: 8px; align-items: center; padding: 5px 4px; border-bottom: 1px solid #242424; cursor: pointer; font-size: 12px; }
.chapter-row:hover { background: #262626; }
.chapter-row .chk { flex: none; }
.chapter-number { color: #777; font-size: 11px; min-width: 24px; font-variant-numeric: tabular-nums; }
.chapter-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.task-card { flex: none; }
.log-card { display: flex; flex-direction: column; flex: 1; min-height: 320px; }
.stage { min-height: 20px; margin: 4px 0 10px; color: #aaa; font-size: 12px; overflow-wrap: anywhere; }
.result-text { margin-top: 8px; overflow-wrap: anywhere; }
.legal-note { margin-top: 12px; opacity: .8; }
.field :deep(.z-radio-group) { flex-wrap: wrap; }
@media (max-width: 980px) {
  .two-col { grid-template-columns: 1fr; }
  .source-picker { align-items: flex-start; }
}
</style>
