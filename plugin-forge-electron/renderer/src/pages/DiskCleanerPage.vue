<template>
  <div class="page">
    <div class="card">
      <div class="card-head">
        <div><h3>C 盘空间</h3><p>只清理白名单内的缓存和临时文件，不触碰用户文档</p></div>
        <div class="row">
          <z-button type="warning" size="small" :disabled="!!busy" @click="scan">重新扫描</z-button>
          <z-button v-if="busy" type="danger" size="small" @click="cancel">停止</z-button>
          <z-button type="danger" size="small" :disabled="!!busy || !loaded || !selectedKeys.length" @click="showConfirm = true">清理选中</z-button>
        </div>
      </div>
      <div class="space-line"><strong>C: 可用 {{ fmtSize(disk.free) }}</strong><span class="muted">共 {{ fmtSize(disk.total) }}，已用 {{ fmtSize(disk.used) }}<template v-if="disk.total">（{{ (disk.used / disk.total * 100).toFixed(1) }}%）</template></span></div>
      <z-progress :percent="disk.total ? Math.round(disk.used / disk.total * 100) : 0" :size="12" />
      <div class="muted small">已选 {{ selectedKeys.length }} 项，约 {{ fmtSize(selectedSize) }}</div>
      <div v-if="busy" class="scan-line"><z-progress :percent="progress" :size="8" /><span>{{ stage }}</span></div>
    </div>

    <div class="card table-card">
      <div class="card-head"><div><h3>清理项目</h3><p>勾选要清理的类别；⚠ 高级项默认不勾选</p></div></div>
      <div v-if="!loaded" class="scan-loading">
        <span class="spinner"></span>
        <span>正在扫描 C 盘清理项…</span>
      </div>
      <div v-else class="table-wrap">
        <z-scrollbar :fixed="false" class="clean-table-scroll">
          <z-table :data="items" class="clean-table">
          <z-table-column :width="74" align="left">
            <template #default="{ row }">
              <z-checkbox :disabled="!row.exists || !!busy" v-model="checked[row.key]" size="mini"></z-checkbox>
            </template>
          </z-table-column>
          <z-table-column prop="name" label="类别" :width="160" align="left">
            <template #default="{ row }">
              <span :title="(row.paths || []).join('\n')" :class="{ 'cell-disabled': !row.exists, 'cell-advanced': row.advanced }">{{ row.advanced ? '⚠ ' : '' }}{{ row.name }}</span>
            </template>
          </z-table-column>
          <z-table-column prop="size" label="大小" :width="108" align="right">
            <template #default="{ row }">
              <span :class="{ 'cell-disabled': !row.exists, 'cell-advanced': row.advanced }">{{ row.exists ? fmtSize(row.size) : '未检测到' }}</span>
            </template>
          </z-table-column>
          <z-table-column prop="files" label="文件数" :width="86" align="right">
            <template #default="{ row }">
              <span :class="{ 'cell-disabled': !row.exists, 'cell-advanced': row.advanced }">{{ row.exists ? row.files : '—' }}</span>
            </template>
          </z-table-column>
          <z-table-column prop="description" label="说明" align="left">
            <template #default="{ row }">
              <span :class="{ 'cell-disabled': !row.exists, 'cell-advanced': row.advanced }">{{ row.description }}</span>
            </template>
          </z-table-column>
          </z-table>
        </z-scrollbar>
      </div>
      <div v-if="loaded" class="table-foot">
        <z-button size="small" :disabled="!!busy || !loaded" @click="selectSafe">全选安全项</z-button>
        <z-button size="small" :disabled="!!busy || !loaded" @click="selectNone">全不选</z-button>
        <span class="muted small">删除为直接删除，不经过回收站；清理前请关闭浏览器 / QQ / WPS / Steam。</span>
      </div>
    </div>

    <div class="card log-card">
      <div class="card-head"><div><h3>日志</h3><p>扫描与清理记录</p></div></div>
      <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\n') || '运行日志会显示在这里…' }}</pre></z-scrollbar>
    </div>

    <z-modal v-model="showConfirm" title="确认清理" :width="640">
      <p>将永久删除 <b>{{ selectedKeys.length }}</b> 个类别，约 <b>{{ fmtSize(selectedSize) }}</b>，无法恢复。</p>
      <p class="muted small">清理前请关闭浏览器、QQ、WPS、Steam 等程序，否则被占用的文件会跳过。</p>
      <z-scrollbar :fixed="false" class="confirm-list-scroll">
        <div class="confirm-list">
          <div v-for="item in selectedItems" :key="item.key">· {{ item.name }}：{{ fmtSize(item.size) }}（{{ item.files }} 个文件）</div>
        </div>
      </z-scrollbar>
      <template #footer>
        <div class="row confirm-actions">
          <z-button size="small" @click="showConfirm = false">取消</z-button>
          <z-button type="danger" size="small" @click="clean">确认清理</z-button>
        </div>
      </template>
    </z-modal>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, cancelJob, fmtSize, runJob } from '../api'
import { notifyError } from '../errors'

const disk = ref({ free: 0, total: 0, used: 0 })
const items = ref([])
const checked = reactive({})
const loaded = ref(false)
const busy = ref('')
const progress = ref(0)
const stage = ref('')
const logs = ref([])
const jobId = ref('')
const showConfirm = ref(false)

const selectedKeys = computed(() => items.value.filter((i) => i.exists && checked[i.key]).map((i) => i.key))
const selectedSize = computed(() => items.value.filter((i) => i.exists && checked[i.key]).reduce((a, i) => a + (i.size || 0), 0))
const selectedItems = computed(() => items.value.filter((i) => i.exists && checked[i.key]))

async function refreshDisk() {
  try { disk.value = await api('/api/disk/state') } catch (_) {}
}
async function scan() {
  if (busy.value) return
  busy.value = 'scan'; progress.value = 0; stage.value = '正在扫描 C 盘清理项…'; logs.value = ['开始扫描 C 盘清理项…']
  try {
    const result = await runJob('/api/disk/scan', {}, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs })
    items.value = result.items; loaded.value = true
    for (const item of items.value) checked[item.key] = !!item.exists && !!item.default_checked && !item.advanced
    logs.value = [...logs.value, `扫描完成：${items.value.filter((i) => i.exists).length} 个类别有可清理内容`]
    await refreshDisk()
  } catch (e) {
    logs.value = [...logs.value, '错误：' + e.message]
    loaded.value = true
    if (e.message !== '已停止') notifyError(e.message)
  }
  finally { busy.value = ''; jobId.value = '' }
}
async function clean() {
  showConfirm.value = false
  if (busy.value) return
  busy.value = 'clean'; progress.value = 0; stage.value = '正在清理…'; logs.value = ['开始清理 ' + selectedKeys.value.length + ' 项']
  try {
    const result = await runJob('/api/disk/clean', { keys: selectedKeys.value }, (s) => { jobId.value = s.id; progress.value = s.progress; stage.value = s.stage; logs.value = s.logs })
    logs.value = [...logs.value, `清理完成：释放 ${fmtSize(result.freed)}，删除 ${result.deleted} 个文件，跳过 ${result.skipped} 个`]
    await refreshDisk(); busy.value = ''; await scan()
  } catch (e) {
    logs.value = [...logs.value, e.message === '已停止' ? '清理已停止，已删除的文件不会恢复。' : '错误：' + e.message]
    if (e.message !== '已停止') notifyError(e.message)
    busy.value = ''
  }
  finally { jobId.value = '' }
}
function cancel() { cancelJob(jobId.value); stage.value = '正在停止…' }
function selectSafe() { for (const item of items.value) checked[item.key] = !!item.exists && !item.advanced }
function selectNone() { for (const item of items.value) checked[item.key] = false }

onMounted(() => { refreshDisk(); scan() })
</script>

<style scoped>
.space-line { display: flex; align-items: baseline; gap: 12px; margin-bottom: 8px; }
.space-line strong { font-size: 24px; }
.scan-line { display: flex; align-items: center; gap: 10px; margin-top: 6px; color: #aaa; font-size: 12px; }
.scan-line :deep(.z-progress) { flex: 1; }
.table-card { flex: 1; display: flex; flex-direction: column; min-height: 270px; }
.table-wrap { overflow: hidden; flex: 1; min-height: 0; display: flex; }
.clean-table-scroll { width: 100%; height: 100%; }
.clean-table { width: 100%; overflow: visible; }
.clean-table :deep(.z-table__header > .z-table__cell) {
  position: sticky;
  top: 0;
  z-index: 10;
  background: #2a2a2a;
  box-shadow: 0 -3px 0 #313131;
}
.clean-table :deep(.z-table__body) { font-size: 12px; }
.clean-table :deep(.z-table__cell > .cell) { padding: 4px 8px; }
.clean-table :deep(.z-table__header > .z-table__cell > .cell) { color: #aaa; font-size: 11px; }
.clean-table .cell-disabled { color: #666; }
.clean-table .cell-advanced { color: #ffc400; }
.clean-table .cell-disabled.cell-advanced { color: #666; }
.table-foot { display: flex; gap: 8px; align-items: center; margin-top: 10px; }
.table-foot .muted { margin-left: auto; text-align: right; max-width: 55%; }
.log-card { flex: none; }
.log-card .log-scroll { height: 110px; }
.empty-line { color: #777; padding: 20px 0; }
.scan-loading {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-height: 150px;
  color: #aaa;
  font-size: 12px;
  border: 1px dashed #333;
  border-radius: 6px;
  background: #181818;
}
.spinner {
  width: 15px;
  height: 15px;
  border: 2px solid #444;
  border-top-color: #ffde00;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.confirm-list-scroll { max-height: 240px; height: auto; border: 1px solid #393939; background: #181818; border-radius: 4px; margin: 10px 0; }
.confirm-list { padding: 10px 24px 10px 10px; font-size: 12px; line-height: 1.7; }
.confirm-actions { justify-content: flex-end; }
</style>
