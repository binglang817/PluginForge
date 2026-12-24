// 动态插件页面：无需构建。模板由运行时 Vue 编译器处理，zui 组件已全局注册。
export default {
  name: 'HelloPluginPage',
  template: `
    <div class="page">
      <div class="card">
        <div class="card-head">
          <div><h3>Hello 动态插件 <span class="hello-badge">免构建</span></h3><p>直接放进 plugins 就能用</p></div>
        </div>
        <div class="row">
          <z-input size="small" v-model="name" class="flex" placeholder="输入名字"></z-input>
          <z-button type="warning" size="small" :disabled="busy" @click="run">打招呼</z-button>
        </div>
        <z-progress :percent="progress" :size="10"></z-progress>
        <div class="stage">{{ stage }}</div>
        <div v-if="answer" class="notice">{{ answer }}</div>
      </div>
      <div class="card log-card">
        <div class="card-head"><div><h3>日志</h3><p>来自 backend.py</p></div></div>
        <z-scrollbar :fixed="false" class="log-scroll"><pre class="log">{{ logs.join('\\n') }}</pre></z-scrollbar>
      </div>
    </div>
  `,
  setup() {
    const { ref } = window.PF.Vue
    const name = ref('World')
    const busy = ref(false)
    const progress = ref(0)
    const stage = ref('等待开始')
    const logs = ref([])
    const answer = ref('')

    async function run() {
      busy.value = true
      progress.value = 0
      stage.value = '准备中'
      logs.value = []
      answer.value = ''
      try {
        const result = await window.PF.runJob('/api/plugin/hello-plugin/hello', { name: name.value }, (s) => {
          progress.value = s.progress
          stage.value = s.stage
          logs.value = s.logs
        })
        answer.value = result.message
        stage.value = '完成'
      } catch (e) {
        stage.value = e.name === 'JobCancelled' ? '已停止' : '失败'
        if (e.name !== 'JobCancelled') window.PF.notifyError(e.message)
      } finally {
        busy.value = false
      }
    }

    return { name, busy, progress, stage, logs, answer, run }
  },
}
