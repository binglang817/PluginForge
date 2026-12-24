<template>
  <div class="page">
    <div class="card">
      <div class="card-head"><div><h3>输入音频</h3><p>把歌曲拆成人声与伴奏；支持 MP3 / WAV / FLAC / M4A / OGG</p></div></div>
      <div class="row">
        <z-input size="small" v-model="source" class="flex" placeholder="选择或拖入一个音频文件" :disabled="busy"></z-input>
        <z-button type="warning" size="small" :disabled="busy" @click="pickSource">选择文件</z-button>
        <z-button size="small" :disabled="busy || !source" @click="source = ''; probe = null">移除</z-button>
      </div>
      <div v-if="probe" class="muted small">{{ basename(source) }} · {{ fmtDuration(probe.duration) }} · {{ probe.samplerate }} Hz / {{ probe.channels }} 声道 · {{ probe.format }}</div>
    </div>

    <div class="two-col">
      <div class="col">
        <div class="card">
          <div class="card-head"><div><h3>分离设置</h3><p>快速模式开箱即用；Demucs 需要本机环境</p></div></div>
          <label class="field"><span>分离引擎</span>
            <z-select size="small" v-model="mode" :disabled="busy">
              <z-option value="quick" label="快速分离（内置 DSP，开箱即用）"></z-option>
              <z-option value="demucs" label="Demucs 高质量（四轨，需要本机 Python + demucs）"></z-option>
            </z-select>
          </label>
          <template v-if="mode === 'demucs'">
            <label class="field"><span>模型</span>
              <z-select size="small" v-model="model" :disabled="busy">
                <z-option value="htdemucs" label="htdemucs · 人声 / 鼓 / 贝斯 / 其他（推荐）"></z-option>
                <z-option value="htdemucs_6s" label="htdemucs_6s · 额外拆出吉他 / 钢琴（较慢）"></z-option>
              </z-select>
            </label>
            <label class="field"><span>Demucs 引擎 python.exe</span>
              <div class="row"><z-input size="small" v-model="engine" class="flex" :disabled="busy" placeholder="自动检测或选择装有 demucs 的 python.exe"></z-input><z-button size="small" :disabled="busy" @click="detect">自动检测</z-button><z-button size="small" :disabled="busy" @click="pickEngine">浏览…</z-button></div>
            </label>
          </template>
          <label class="field"><span>输出目录</span><div class="row"><z-input size="small" v-model="output" class="flex" :disabled="busy"></z-input><z-button size="small" :disabled="busy" @click="pickOutput">浏览…</z-button></div></label>
          <div class="checks">
            <div class="check-line"><z-switch v-model="subfolder" :disabled="busy"></z-switch><span>每首歌单独子目录</span></div>
            <div class="check-line"><z-switch v-model="makeMp3" :disabled="busy"></z-switch><span>同时导出 MP3（320k）</span></div>
          </div>
        </div>

      </div>

      <div class="col">
        <div v-if="result" class="card">
          <div class="card-head"><div><h3>分轨试听</h3><p>每个音轨可以单独播放</p></div></div>
          <div v-for="(tr, key) in result.files" :key="key" class="track-row">
            <div class="track-name">{{ label(key) }} <span class="muted small">{{ tr.name }}</span></div>
            <audio class="audio" controls preload="metadata" :src="fileUrl(tr.path)"></audio>
          </div>
        </div>
        <div class="card task-card">
          <div class="card-head"><div><h3>分离任务</h3><p>输出 24-bit WAV 分轨</p></div></div>
          <z-progress :percent="progress" :size="10" />
          <div class="stage">{{ stage }}</div>
          <div class="row">
            <z-button v-if="!busy" type="warning" size="small" :disabled="!source" @click="start">开始分离</z-button>
            <z-button v-else type="danger" size="small" @click="cancel">停止</z-button>
            <z-button size="small" :disabled="busy" @click="openOutput">打开输出</z-button>
          </div>
          <div v-if="result" class="muted small">完成：{{ result.elapsed }} 秒 · {{ result.dir }}</div>
        </div>
        <div class="card log-card">
          <div class="card-head"><div><h3>日志</h3><p>解码、分离与导出过程</p></div></div>
          <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\n') || '运行日志会显示在这里…' }}</pre></z-scrollbar>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import { api, basename, cancelJob, dataDir, fmtDuration, joinPath, runJob, saveLocal, useLocal } from '../api'
import { notifyError } from '../errors'

const source = ref(useLocal('stem.source', ''))
const output = ref(useLocal('stem.output_dir', joinPath(dataDir(), 'output', 'stem')))
const mode = ref(useLocal('stem.mode', 'quick'))
const model = ref(useLocal('stem.model', 'htdemucs'))
const engine = ref(useLocal('stem.engine', ''))
const torchHome = ref('')
const makeMp3 = ref(useLocal('stem.make_mp3', false))
const subfolder = ref(useLocal('stem.subfolder', false))
const probe = ref(null)
const busy = ref(false)
const progress = ref(0)
const stage = ref('等待开始')
const logs = ref([])
const jobId = ref('')
const result = ref(null)
const labels = { vocals: '人声', drums: '鼓', bass: '贝斯', other: '其他', guitar: '吉他', piano: '钢琴', instrumental: '伴奏' }
const label = (key) => labels[key] || key
for (const [k, v] of Object.entries({ 'stem.source': source, 'stem.output_dir': output, 'stem.mode': mode, 'stem.model': model, 'stem.engine': engine, 'stem.make_mp3': makeMp3, 'stem.subfolder': subfolder })) watch(v, (val) => saveLocal(k, val))
const fileUrl = (p) => window.pf.fileUrl(p)

async function detect(showError = false) {
  try {
    const env = await api('/api/stem/environment')
    if (env.engine) engine.value = env.engine
    torchHome.value = env.torch_home || ''
    if (!env.engine && showError) notifyError('没有找到装有 demucs 的 Python 环境。快速分离可以直接使用。')
  } catch (e) { if (showError) notifyError(e.message) }
}
async function pickSource() {
  const paths = await window.pf.openFile({ title: '选择音频文件', filters: [{ name: '音频', extensions: ['mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac', 'opus'] }] })
  if (paths.length) { source.value = paths[0]; await loadProbe() }
}
async function loadProbe() { if (!source.value) { probe.value = null; return } try { probe.value = await api('/api/stem/probe', { method: 'POST', body: { source: source.value } }) } catch (_) { probe.value = null } }
async function pickOutput() { const p = await window.pf.openDirectory({ title: '选择输出目录', defaultPath: output.value }); if (p) output.value = p }
async function pickEngine() { const p = await window.pf.openFile({ title: '选择装有 demucs 的 python.exe', filters: [{ name: 'Python', extensions: ['exe'] }] }); if (p.length) engine.value = p[0] }
function openOutput() { if (output.value) window.pf.openPath(output.value) }
async function start() {
  if (busy.value || !source.value) return
  busy.value = true; progress.value = 0; stage.value = '准备中…'; logs.value = ['开始分离：' + basename(source.value)]; result.value = null
  try {
    const res = await runJob('/api/stem/separate', { source: source.value, output_dir: output.value, mode: mode.value, model: model.value, engine: engine.value, make_mp3: makeMp3.value, subfolder: subfolder.value, torch_home: torchHome.value }, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs })
    result.value = res; stage.value = '处理完成'; progress.value = 100
  } catch (e) {
    if (e.message === '已停止') stage.value = '已停止'
    else { stage.value = e.message; notifyError(e.message) }
  }
  finally { busy.value = false; jobId.value = '' }
}
function cancel() { cancelJob(jobId.value) }
watch(source, () => loadProbe())
onMounted(() => { detect(); if (source.value) loadProbe() })
</script>

<style scoped>
.two-col { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 14px; flex: 1; min-height: 0; }
.col { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.checks { display: flex; gap: 18px; flex-wrap: wrap; margin-top: 8px; }
.stage { min-height: 20px; margin: 4px 0 10px; color: #aaa; font-size: 12px; }
.task-card { flex: none; }
.log-card { display: flex; flex-direction: column; flex: 1; min-height: 320px; }
.track-row { padding: 8px 0; border-bottom: 1px solid #2c2c2c; }
.track-row:last-child { border-bottom: none; }
.track-name { margin-bottom: 5px; font-size: 13px; color: #eee; }
.audio { width: 100%; height: 32px; accent-color: #ffde00; }
</style>
