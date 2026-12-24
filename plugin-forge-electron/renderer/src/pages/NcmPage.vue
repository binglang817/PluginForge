<template>
  <div class="page">
    <div class="card top-card">
      <div class="card-head">
        <div><h3>待转换文件</h3><p>把 .ncm 文件拖到窗口，或点击添加；文件只在本机处理。</p></div>
        <div class="row">
          <z-button type="warning" size="small" :disabled="busy" @click="addFiles">添加文件</z-button>
          <z-button size="small" :disabled="!files.length || busy" @click="files = []">清空</z-button>
          <z-button size="small" :disabled="!files.length || busy" @click="removeSelected">移除选中</z-button>
        </div>
      </div>
      <z-scrollbar :fixed="false" class="file-list-scroll">
        <div class="file-list" @dragover.prevent @drop.prevent="onDrop">
          <div v-if="!files.length" class="empty-line">还没有文件，拖放 .ncm 或点击「添加文件」</div>
          <div v-for="(f, i) in files" :key="f" class="file-row">
            <z-checkbox v-model="selected[i]" size="mini"></z-checkbox>
            <span class="file-name">{{ basename(f) }}</span>
            <z-button size="small" type="danger" class="x-btn" :disabled="busy" @click="files.splice(i, 1); selected.splice(i, 1)">×</z-button>
          </div>
        </div>
      </z-scrollbar>
    </div>

    <div class="two-col">
      <div class="col">
        <div class="card">
          <div class="card-head"><div><h3>输出设置</h3><p>解密后保留原始音频格式</p></div></div>
          <label class="field"><span>输出目录</span>
            <div class="row"><z-input size="small" v-model="output" class="flex"></z-input><z-button size="small" :disabled="busy" @click="pickOutput">浏览…</z-button></div>
          </label>
          <label class="field"><span>文件命名</span>
            <z-select size="small" v-model="naming" :disabled="busy">
              <z-option :value="0" label="歌手 - 歌名"></z-option>
              <z-option :value="1" label="歌名 - 歌手"></z-option>
              <z-option :value="2" label="仅歌名"></z-option>
            </z-select>
          </label>
          <div class="check-line"><z-switch v-model="lyrics" :disabled="busy"></z-switch><span>自动嵌入同名 .lrc 歌词</span></div>
        </div>
        <div class="card">
          <div class="card-head"><div><h3>转换</h3><p>解密 → 写标签 → 保存</p></div></div>
          <z-progress :percent="progress" :size="10" />
          <div class="stage">{{ stage }}</div>
          <div class="row">
            <z-button v-if="!busy" type="warning" size="small" :disabled="!files.length" @click="start">开始转换</z-button>
            <z-button v-else type="danger" size="small" @click="cancel">停止</z-button>
            <z-button size="small" :disabled="busy" @click="openOutput">打开输出</z-button>
          </div>
          <div v-if="resultText" class="muted small">{{ resultText }}</div>
        </div>
      </div>
      <div class="card log-card">
        <div class="card-head"><div><h3>日志</h3><p>处理过程中的提示与错误</p></div></div>
        <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\n') || '运行日志会显示在这里…' }}</pre></z-scrollbar>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { basename, cancelJob, dataDir, joinPath, runJob, saveLocal, useLocal } from '../api'
import { notifyError } from '../errors'

const files = ref([])
const selected = ref([])
const output = ref(useLocal('ncm.output_dir', joinPath(dataDir(), 'output', 'ncm')))
const naming = ref(useLocal('ncm.naming', 0))
const lyrics = ref(useLocal('ncm.embed_lyrics', true))
const busy = ref(false)
const progress = ref(0)
const stage = ref('等待开始')
const logs = ref([])
const jobId = ref('')
const resultText = ref('')

watch(output, (v) => saveLocal('ncm.output_dir', v))
watch(naming, (v) => saveLocal('ncm.naming', v))
watch(lyrics, (v) => saveLocal('ncm.embed_lyrics', v))

function addFiles() {
  window.pf.openFile({ title: '选择 .ncm 文件', multiple: true, filters: [{ name: '网易云加密音频', extensions: ['ncm'] }] }).then((paths) => {
    for (const p of paths) if (!files.value.includes(p)) { files.value.push(p); selected.value.push(false) }
  })
}
function onDrop(event) {
  if (busy.value) return
  for (const file of Array.from(event.dataTransfer.files || [])) {
    const p = window.pf.getPathForFile(file)
    if (p && !files.value.includes(p)) { files.value.push(p); selected.value.push(false) }
  }
}
function removeSelected() {
  for (let i = files.value.length - 1; i >= 0; i -= 1) if (selected.value[i]) { files.value.splice(i, 1); selected.value.splice(i, 1) }
}
async function pickOutput() {
  const p = await window.pf.openDirectory({ title: '选择输出目录', defaultPath: output.value })
  if (p) output.value = p
}
function openOutput() { if (output.value) window.pf.openPath(output.value) }
async function start() {
  if (!files.value.length) return
  busy.value = true; progress.value = 0; stage.value = '准备中…'; logs.value = []; resultText.value = ''
  try {
    const result = await runJob('/api/ncm/convert', { files: files.value, output_dir: output.value, naming: ['{artist} - {title}', '{title} - {artist}', '{title}'][naming.value] || '{artist} - {title}', embed_lyrics: lyrics.value }, (s) => {
      jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs
    })
    resultText.value = `完成 ${result.ok} 个，失败 ${result.failed} 个`
    if (result.last_output) window.pf.revealPath(result.last_output)
  } catch (e) {
    if (e.name !== 'JobCancelled' && e.message !== '已停止') {
      stage.value = e.message
      notifyError(e.message)
    } else {
      stage.value = '已停止'
    }
  } finally { busy.value = false; jobId.value = '' }
}
function cancel() { cancelJob(jobId.value) }
onMounted(() => {})
</script>

<style scoped>
.top-card { padding: 16px 18px; }
.file-list-scroll { margin-top: 12px; max-height: 210px; height: auto; }
.file-list { border: 1px solid #333; border-radius: 6px; background: #111; padding-right: 24px; }
.file-row { display: flex; align-items: center; gap: 8px; padding: 8px 11px; border-bottom: 1px solid #242424; cursor: pointer; }
.file-row:last-child { border-bottom: none; }
.file-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.x-btn { flex: none; }
.two-col { display: grid; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); gap: 14px; flex: 1; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.log-card { display: flex; flex-direction: column; min-height: 0; }
.empty-line { color: #777; padding: 22px; text-align: center; }
.stage { min-height: 20px; color: #aaa; font-size: 12px; margin: 4px 0 10px; }
</style>
