<template>
  <div class="page">
    <div class="card toolbar">
      <z-button type="warning" size="small" @click="openFile">打开 Markdown</z-button>
      <z-button size="small" @click="reload">重新加载</z-button>
      <div class="path-line" :title="doc?.path || ''">{{ doc?.path || '尚未打开文件 · 支持 .md / .markdown / .txt' }}</div>
      <z-button size="small" @click="fontPt = Math.max(12, fontPt - 1)">A−</z-button>
      <z-button size="small" @click="fontPt = Math.min(28, fontPt + 1)">A+</z-button>
      <z-button size="small" @click="sourceMode = !sourceMode">{{ sourceMode ? '阅读' : '源码' }}</z-button>
    </div>

    <div v-if="error" class="notice error">{{ error }}</div>

    <div class="md-layout">
      <aside class="card outline">
        <z-scrollbar :fixed="false" class="outline-scroll">
          <div class="outline-body">
            <div class="card-title">目录</div>
            <div v-if="!doc" class="muted small">打开文件后显示标题</div>
            <div v-else-if="!doc.headings.length" class="muted small">无标题</div>
            <button
              v-for="(h, i) in doc?.headings || []"
              :key="i"
              class="outline-item"
              :style="{ paddingLeft: `${10 + (h.level - 1) * 12}px` }"
              @click="scrollTo(h)"
            >{{ h.title }}</button>
          </div>
        </z-scrollbar>
      </aside>

      <section class="card viewer" :style="{ fontSize: fontPt + 'px' }">
        <z-scrollbar :fixed="false" class="viewer-scroll">
          <div class="viewer-body">
            <div v-if="!doc" class="empty-hint">打开一份 Markdown 文档开始阅读</div>
            <pre v-else-if="sourceMode" class="source-view">{{ doc.text }}</pre>
            <div v-else class="md-content" v-html="doc.html" @click="onContentClick"></div>
            <div v-if="doc" class="viewer-stats">
              {{ doc.chars }} 字 · {{ doc.headings.length }} 个标题 · {{ doc.encoding }}
            </div>
          </div>
        </z-scrollbar>
      </section>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api, saveLocal, useLocal } from '../api'
import { notifyError } from '../errors'

const doc = ref(null)
const error = ref('')
const sourceMode = ref(false)
const fontPt = ref(useLocal('markdown.font', 15))

async function load(path) {
  if (!path) return
  error.value = ''
  try {
    doc.value = await api('/api/markdown/load', { method: 'POST', body: { path } })
    saveLocal('markdown.last_file', path)
  } catch (e) {
    error.value = e.message
    notifyError(e.message)
  }
}

async function openFile() {
  const paths = await window.pf.openFile({
    title: '打开 Markdown 文件',
    filters: [{ name: 'Markdown', extensions: ['md', 'markdown', 'txt'] }],
  })
  if (paths.length) await load(paths[0])
}

function reload() {
  if (doc.value?.path) load(doc.value.path)
}

function scrollTo(h) {
  if (!h.id) return
  const el = document.getElementById(h.id)
  if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function onContentClick(event) {
  const link = event.target.closest('a')
  if (!link) return
  const href = link.getAttribute('href') || ''
  event.preventDefault()
  if (href.startsWith('#')) scrollTo({ id: href.slice(1) })
  else if (/^https?:/i.test(href)) window.pf.openExternal(href)
}

onMounted(() => {
  const last = useLocal('markdown.last_file', '')
  if (last) load(last)
})
</script>

<style scoped>
.toolbar { display: flex; align-items: center; gap: 8px; padding: 12px 14px; flex-wrap: wrap; }
.path-line { flex: 1 1 300px; min-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #aaa; font-size: 12px; }
.md-layout { display: grid; grid-template-columns: 230px minmax(0, 1fr); gap: 14px; flex: 1; min-height: 0; }
.outline { padding: 0; overflow: hidden; }
.outline-scroll { width: 100%; height: 100%; }
.outline-body { padding: 14px 22px 14px 14px; }
.outline-item { display: block; width: 100%; border: none; background: transparent; color: #cfcfcf; text-align: left; padding: 6px 8px; border-radius: 4px; cursor: pointer; font: inherit; font-size: 13px; }
.outline-item:hover { background: #2e2e2e; color: #ffde00; }
.viewer { padding: 0; overflow: hidden; position: relative; }
.viewer-scroll { width: 100%; height: 100%; }
.viewer-body { min-height: 100%; box-sizing: border-box; padding: 18px 30px 18px 24px; display: flex; flex-direction: column; }
.source-view { margin: 0; white-space: pre-wrap; word-break: break-word; font-family: "Cascadia Mono", Consolas, monospace; font-size: 13px; line-height: 1.6; color: #c8c8c8; }
.empty-hint { height: 100%; display: flex; align-items: center; justify-content: center; color: #777; }
.viewer-stats { border-top: 1px solid #333; margin-top: 18px; padding-top: 8px; color: #777; font-size: 11px; }
</style>
