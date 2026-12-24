const N$1 = window.PF["Vue"];
N$1["BaseTransition"];
N$1["BaseTransitionPropsValidators"];
N$1["Comment"];
N$1["DeprecationTypes"];
N$1["EffectScope"];
N$1["ErrorCodes"];
N$1["ErrorTypeStrings"];
const Fragment = N$1["Fragment"];
N$1["KeepAlive"];
N$1["ReactiveEffect"];
N$1["Static"];
N$1["Suspense"];
N$1["Teleport"];
N$1["Text"];
N$1["TrackOpTypes"];
N$1["Transition"];
N$1["TransitionGroup"];
N$1["TriggerOpTypes"];
N$1["VueElement"];
N$1["__esModule"];
N$1["assertNumber"];
N$1["callWithAsyncErrorHandling"];
N$1["callWithErrorHandling"];
N$1["camelize"];
N$1["capitalize"];
N$1["cloneVNode"];
N$1["compatUtils"];
N$1["compile"];
N$1["computed"];
N$1["createApp"];
const createBlock = N$1["createBlock"];
const createCommentVNode = N$1["createCommentVNode"];
const createElementBlock = N$1["createElementBlock"];
const createElementVNode = N$1["createElementVNode"];
N$1["createHydrationRenderer"];
N$1["createPropsRestProxy"];
N$1["createRenderer"];
N$1["createSSRApp"];
N$1["createSlots"];
N$1["createStaticVNode"];
const createTextVNode = N$1["createTextVNode"];
const createVNode = N$1["createVNode"];
N$1["customRef"];
N$1["defineAsyncComponent"];
N$1["defineComponent"];
N$1["defineCustomElement"];
N$1["defineEmits"];
N$1["defineExpose"];
N$1["defineModel"];
N$1["defineOptions"];
N$1["defineProps"];
N$1["defineSSRCustomElement"];
N$1["defineSlots"];
N$1["devtools"];
N$1["effect"];
N$1["effectScope"];
N$1["getCurrentInstance"];
N$1["getCurrentScope"];
N$1["getCurrentWatcher"];
N$1["getTransitionRawChildren"];
N$1["guardReactiveProps"];
N$1["h"];
N$1["handleError"];
N$1["hasInjectionContext"];
N$1["hydrate"];
N$1["hydrateOnIdle"];
N$1["hydrateOnInteraction"];
N$1["hydrateOnMediaQuery"];
N$1["hydrateOnVisible"];
N$1["initCustomFormatter"];
N$1["initDirectivesForSSR"];
N$1["inject"];
N$1["isMemoSame"];
N$1["isProxy"];
N$1["isReactive"];
N$1["isReadonly"];
N$1["isRef"];
N$1["isRuntimeOnly"];
N$1["isShallow"];
N$1["isVNode"];
N$1["markRaw"];
N$1["mergeDefaults"];
N$1["mergeModels"];
N$1["mergeProps"];
N$1["nextTick"];
N$1["nodeOps"];
N$1["normalizeClass"];
N$1["normalizeProps"];
N$1["normalizeStyle"];
N$1["onActivated"];
N$1["onBeforeMount"];
N$1["onBeforeUnmount"];
N$1["onBeforeUpdate"];
N$1["onDeactivated"];
N$1["onErrorCaptured"];
const onMounted = N$1["onMounted"];
N$1["onRenderTracked"];
N$1["onRenderTriggered"];
N$1["onScopeDispose"];
N$1["onServerPrefetch"];
N$1["onUnmounted"];
N$1["onUpdated"];
N$1["onWatcherCleanup"];
const openBlock = N$1["openBlock"];
N$1["patchProp"];
N$1["popScopeId"];
N$1["provide"];
N$1["proxyRefs"];
N$1["pushScopeId"];
N$1["queuePostFlushCb"];
N$1["reactive"];
N$1["readonly"];
const ref = N$1["ref"];
N$1["registerRuntimeCompiler"];
N$1["render"];
const renderList = N$1["renderList"];
N$1["renderSlot"];
const resolveComponent = N$1["resolveComponent"];
N$1["resolveDirective"];
N$1["resolveDynamicComponent"];
N$1["resolveFilter"];
N$1["resolveTransitionHooks"];
N$1["setBlockTracking"];
N$1["setDevtoolsHook"];
N$1["setTransitionHooks"];
N$1["shallowReactive"];
N$1["shallowReadonly"];
N$1["shallowRef"];
N$1["ssrContextKey"];
N$1["ssrUtils"];
N$1["stop"];
const toDisplayString = N$1["toDisplayString"];
N$1["toHandlerKey"];
N$1["toHandlers"];
N$1["toRaw"];
N$1["toRef"];
N$1["toRefs"];
N$1["toValue"];
N$1["transformVNodeArgs"];
N$1["triggerRef"];
const unref = N$1["unref"];
N$1["useAttrs"];
N$1["useCssModule"];
N$1["useCssVars"];
N$1["useHost"];
N$1["useId"];
N$1["useModel"];
N$1["useSSRContext"];
N$1["useShadowRoot"];
N$1["useSlots"];
N$1["useTemplateRef"];
N$1["useTransitionState"];
N$1["vModelCheckbox"];
N$1["vModelDynamic"];
N$1["vModelRadio"];
N$1["vModelSelect"];
N$1["vModelText"];
N$1["vShow"];
N$1["version"];
N$1["warn"];
const watch = N$1["watch"];
N$1["watchEffect"];
N$1["watchPostEffect"];
N$1["watchSyncEffect"];
N$1["withAsyncContext"];
const withCtx = N$1["withCtx"];
N$1["withDefaults"];
N$1["withDirectives"];
N$1["withKeys"];
N$1["withMemo"];
N$1["withModifiers"];
N$1["withScopeId"];
N$1.default || N$1;
let backend = null;
let appDataDir = "";
class JobCancelled extends Error {
  constructor(message = "已停止") {
    super(message);
    this.name = "JobCancelled";
  }
}
async function initBackend() {
  if (backend) return backend;
  backend = await window.pf.backend();
  if (!backend || !backend.base) {
    throw new Error(backend && backend.error || "无法连接 Python 后端");
  }
  try {
    const health = await api("/api/health");
    appDataDir = health.data_dir || "";
    if (appDataDir) globalThis.__PF_DATA_DIR = appDataDir;
  } catch (_) {
  }
  return backend;
}
function dataDir() {
  return appDataDir || globalThis.__PF_DATA_DIR || "";
}
function joinPath(...parts) {
  return parts.filter(Boolean).join("\\").replace(/\\+/g, "\\");
}
async function api(path, options = {}) {
  if (!backend) await initBackend();
  const headers = { "Content-Type": "application/json", "X-PF-Token": backend.token };
  const response = await fetch(backend.base + path, {
    method: options.method || "GET",
    headers,
    body: options.body !== void 0 ? JSON.stringify(options.body) : void 0
  });
  let data = null;
  try {
    data = await response.json();
  } catch (_) {
  }
  if (!response.ok) throw new Error(data && data.error || `请求失败：${response.status}`);
  return data;
}
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function cancelJob(jobId) {
  if (!jobId) return;
  try {
    await api(`/api/job/${jobId}/cancel`, { method: "POST", body: {} });
  } catch (_) {
  }
}
async function runJob(path, body, onTick) {
  const { job } = await api(path, { method: "POST", body });
  for (let i = 0; i < 1e5; i += 1) {
    const state = await api(`/api/job/${job}`);
    if (onTick) onTick(state);
    if (state.state === "done") return state.result;
    if (state.state === "error") throw new Error(state.error || "任务失败");
    if (state.state === "cancelled") throw new JobCancelled("已停止");
    await sleep(250);
  }
  throw new Error("任务等待超时");
}
function fmtDuration(seconds) {
  const total = Math.floor(Number(seconds || 0));
  if (!total || total < 0) return "--:--";
  const h = Math.floor(total / 3600);
  const m = Math.floor(total % 3600 / 60);
  const s = total % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}
function basename(path) {
  return String(path || "").split(/[\\/]/).filter(Boolean).pop() || "";
}
function useLocal(key, fallback) {
  try {
    const raw = localStorage.getItem("pf." + key);
    return raw === null ? fallback : JSON.parse(raw);
  } catch (_) {
    return fallback;
  }
}
function saveLocal(key, value) {
  try {
    localStorage.setItem("pf." + key, JSON.stringify(value));
  } catch (_) {
  }
}
const N = window.PF["Zui"];
N["ZBacktop"];
N["ZBadge"];
N["ZButton"];
N["ZCard"];
N["ZCheckbox"];
N["ZCheckboxButton"];
N["ZCheckboxGroup"];
N["ZCollapse"];
N["ZCollapseItem"];
N["ZDrawer"];
N["ZDropdown"];
N["ZDropdownItem"];
N["ZForm"];
N["ZFormItem"];
N["ZIcon"];
N["ZInput"];
N["ZLink"];
N["ZMarquee"];
N["ZMenu"];
N["ZMenuItem"];
N["ZMessage"];
N["ZModal"];
N["ZOption"];
N["ZPagination"];
N["ZPattern"];
N["ZProgress"];
N["ZRadio"];
N["ZRadioButton"];
N["ZRadioGroup"];
N["ZScrollbar"];
N["ZSelect"];
N["ZSlider"];
N["ZSwitch"];
N["ZTabPanel"];
N["ZTable"];
N["ZTableColumn"];
N["ZTabs"];
N["ZTextarea"];
N["ZTooltip"];
N["locale"];
const useConfirm = N["useConfirm"];
N["useMessage"];
N["useWipe"];
N["useZenless"];
N.default || N;
const confirm = useConfirm();
function localize(detail) {
  const text = String(detail || "").trim() || "未知错误";
  if (/Could not copy (Chrome|Edge|Firefox).*cookie database/i.test(text)) {
    return "读取浏览器 Cookie 失败：浏览器 Cookie 数据库被占用或无法解密。程序已自动尝试匿名回退但仍未成功；需要登录后的高画质请使用 cookies.txt 文件，或在「Cookie」选项中改用「不使用」。";
  }
  if (/Failed to decrypt with DPAPI/i.test(text)) {
    return "读取浏览器 Cookie 失败：系统无法解密浏览器保存的数据。请先关闭浏览器后重试，或在 Cookie 选项中改用 cookies.txt 文件。";
  }
  if (/HTTP Error 412|risk control|风控/i.test(text)) {
    return "B 站暂时拒绝了请求，请稍后再试，或使用登录后的 Cookie。";
  }
  if (/Unsupported URL|not a valid URL|Unable to extract|无法解析/i.test(text)) {
    return "无法解析这个链接，请确认它是有效的 B 站视频、番剧或分P链接。";
  }
  if (/Timeout|timed out|超时/i.test(text)) {
    return "网络请求超时，请检查网络连接后重试。";
  }
  if (/ModuleNotFoundError|No module named/i.test(text)) {
    return "缺少必要的运行组件，请重新安装或更新 PluginForge。";
  }
  if (/PermissionError|Access is denied|拒绝访问/i.test(text)) {
    return "没有访问权限，请检查文件是否被占用，或目录权限是否足够。";
  }
  if (/FileNotFoundError|No such file|找不到文件|文件不存在/i.test(text)) {
    return "找不到指定的文件，请检查路径后重试。";
  }
  return text;
}
async function notifyError(error) {
  const detail = typeof error === "string" ? error : error && error.message || String(error || "");
  const message = localize(detail);
  try {
    await confirm({
      // 与 zui Confirm 的「单按钮」alert 示例一致：全宽 band 条 + 单个「确认」按钮。
      // 点击遮罩不能关闭，必须明确点「确认」。
      message,
      showCancel: false,
      confirmText: "确认",
      maskClosable: false
    });
  } catch (_) {
  }
}
const _export_sfc = (sfc, props) => {
  const target = sfc.__vccOpts || sfc;
  for (const [key, val] of props) {
    target[key] = val;
  }
  return target;
};
const _hoisted_1 = { class: "page" };
const _hoisted_2 = { class: "card" };
const _hoisted_3 = { class: "row" };
const _hoisted_4 = {
  key: 0,
  class: "muted small"
};
const _hoisted_5 = { class: "two-col" };
const _hoisted_6 = { class: "col" };
const _hoisted_7 = { class: "card" };
const _hoisted_8 = { class: "field" };
const _hoisted_9 = { class: "field" };
const _hoisted_10 = { class: "field" };
const _hoisted_11 = { class: "row" };
const _hoisted_12 = { class: "field" };
const _hoisted_13 = { class: "row" };
const _hoisted_14 = { class: "checks" };
const _hoisted_15 = { class: "check-line" };
const _hoisted_16 = { class: "check-line" };
const _hoisted_17 = { class: "col" };
const _hoisted_18 = {
  key: 0,
  class: "card"
};
const _hoisted_19 = { class: "track-name" };
const _hoisted_20 = { class: "muted small" };
const _hoisted_21 = ["src"];
const _hoisted_22 = { class: "card task-card" };
const _hoisted_23 = { class: "stage" };
const _hoisted_24 = { class: "row" };
const _hoisted_25 = {
  key: 0,
  class: "muted small"
};
const _hoisted_26 = { class: "card log-card" };
const _hoisted_27 = { class: "log" };
const _sfc_main = {
  __name: "StemPage",
  setup(__props) {
    const source = ref(useLocal("stem.source", ""));
    const output = ref(useLocal("stem.output_dir", joinPath(dataDir(), "output", "stem")));
    const mode = ref(useLocal("stem.mode", "quick"));
    const model = ref(useLocal("stem.model", "htdemucs"));
    const engine = ref(useLocal("stem.engine", ""));
    const torchHome = ref("");
    const makeMp3 = ref(useLocal("stem.make_mp3", false));
    const subfolder = ref(useLocal("stem.subfolder", false));
    const probe = ref(null);
    const busy = ref(false);
    const progress = ref(0);
    const stage = ref("等待开始");
    const logs = ref([]);
    const jobId = ref("");
    const result = ref(null);
    const labels = { vocals: "人声", drums: "鼓", bass: "贝斯", other: "其他", guitar: "吉他", piano: "钢琴", instrumental: "伴奏" };
    const label = (key) => labels[key] || key;
    for (const [k, v] of Object.entries({ "stem.source": source, "stem.output_dir": output, "stem.mode": mode, "stem.model": model, "stem.engine": engine, "stem.make_mp3": makeMp3, "stem.subfolder": subfolder })) watch(v, (val) => saveLocal(k, val));
    const fileUrl = (p) => window.pf.fileUrl(p);
    async function detect(showError = false) {
      try {
        const env = await api("/api/stem/environment");
        if (env.engine) engine.value = env.engine;
        torchHome.value = env.torch_home || "";
        if (!env.engine && showError) notifyError("没有找到装有 demucs 的 Python 环境。快速分离可以直接使用。");
      } catch (e) {
        if (showError) notifyError(e.message);
      }
    }
    async function pickSource() {
      const paths = await window.pf.openFile({ title: "选择音频文件", filters: [{ name: "音频", extensions: ["mp3", "wav", "flac", "m4a", "ogg", "aac", "opus"] }] });
      if (paths.length) {
        source.value = paths[0];
        await loadProbe();
      }
    }
    async function loadProbe() {
      if (!source.value) {
        probe.value = null;
        return;
      }
      try {
        probe.value = await api("/api/stem/probe", { method: "POST", body: { source: source.value } });
      } catch (_) {
        probe.value = null;
      }
    }
    async function pickOutput() {
      const p = await window.pf.openDirectory({ title: "选择输出目录", defaultPath: output.value });
      if (p) output.value = p;
    }
    async function pickEngine() {
      const p = await window.pf.openFile({ title: "选择装有 demucs 的 python.exe", filters: [{ name: "Python", extensions: ["exe"] }] });
      if (p.length) engine.value = p[0];
    }
    function openOutput() {
      if (output.value) window.pf.openPath(output.value);
    }
    async function start() {
      if (busy.value || !source.value) return;
      busy.value = true;
      progress.value = 0;
      stage.value = "准备中…";
      logs.value = ["开始分离：" + basename(source.value)];
      result.value = null;
      try {
        const res = await runJob("/api/stem/separate", { source: source.value, output_dir: output.value, mode: mode.value, model: model.value, engine: engine.value, make_mp3: makeMp3.value, subfolder: subfolder.value, torch_home: torchHome.value }, (s) => {
          jobId.value = s.id;
          progress.value = s.progress;
          stage.value = s.stage;
          logs.value = s.logs;
        });
        result.value = res;
        stage.value = "处理完成";
        progress.value = 100;
      } catch (e) {
        if (e.message === "已停止") stage.value = "已停止";
        else {
          stage.value = e.message;
          notifyError(e.message);
        }
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function cancel() {
      cancelJob(jobId.value);
    }
    watch(source, () => loadProbe());
    onMounted(() => {
      detect();
      if (source.value) loadProbe();
    });
    return (_ctx, _cache) => {
      const _component_z_input = resolveComponent("z-input");
      const _component_z_button = resolveComponent("z-button");
      const _component_z_option = resolveComponent("z-option");
      const _component_z_select = resolveComponent("z-select");
      const _component_z_switch = resolveComponent("z-switch");
      const _component_z_progress = resolveComponent("z-progress");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          _cache[10] || (_cache[10] = createElementVNode(
            "div",
            { class: "card-head" },
            [
              createElementVNode("div", null, [
                createElementVNode("h3", null, "输入音频"),
                createElementVNode("p", null, "把歌曲拆成人声与伴奏；支持 MP3 / WAV / FLAC / M4A / OGG")
              ])
            ],
            -1
            /* CACHED */
          )),
          createElementVNode("div", _hoisted_3, [
            createVNode(_component_z_input, {
              size: "small",
              modelValue: source.value,
              "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => source.value = $event),
              class: "flex",
              placeholder: "选择或拖入一个音频文件",
              disabled: busy.value
            }, null, 8, ["modelValue", "disabled"]),
            createVNode(_component_z_button, {
              type: "warning",
              size: "small",
              disabled: busy.value,
              onClick: pickSource
            }, {
              default: withCtx(() => [..._cache[8] || (_cache[8] = [
                createTextVNode(
                  "选择文件",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"]),
            createVNode(_component_z_button, {
              size: "small",
              disabled: busy.value || !source.value,
              onClick: _cache[1] || (_cache[1] = ($event) => {
                source.value = "";
                probe.value = null;
              })
            }, {
              default: withCtx(() => [..._cache[9] || (_cache[9] = [
                createTextVNode(
                  "移除",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"])
          ]),
          probe.value ? (openBlock(), createElementBlock(
            "div",
            _hoisted_4,
            toDisplayString(unref(basename)(source.value)) + " · " + toDisplayString(unref(fmtDuration)(probe.value.duration)) + " · " + toDisplayString(probe.value.samplerate) + " Hz / " + toDisplayString(probe.value.channels) + " 声道 · " + toDisplayString(probe.value.format),
            1
            /* TEXT */
          )) : createCommentVNode("v-if", true)
        ]),
        createElementVNode("div", _hoisted_5, [
          createElementVNode("div", _hoisted_6, [
            createElementVNode("div", _hoisted_7, [
              _cache[20] || (_cache[20] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "分离设置"),
                    createElementVNode("p", null, "快速模式开箱即用；Demucs 需要本机环境")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createElementVNode("label", _hoisted_8, [
                _cache[11] || (_cache[11] = createElementVNode(
                  "span",
                  null,
                  "分离引擎",
                  -1
                  /* CACHED */
                )),
                createVNode(_component_z_select, {
                  size: "small",
                  modelValue: mode.value,
                  "onUpdate:modelValue": _cache[2] || (_cache[2] = ($event) => mode.value = $event),
                  disabled: busy.value
                }, {
                  default: withCtx(() => [
                    createVNode(_component_z_option, {
                      value: "quick",
                      label: "快速分离（内置 DSP，开箱即用）"
                    }),
                    createVNode(_component_z_option, {
                      value: "demucs",
                      label: "Demucs 高质量（四轨，需要本机 Python + demucs）"
                    })
                  ]),
                  _: 1
                  /* STABLE */
                }, 8, ["modelValue", "disabled"])
              ]),
              mode.value === "demucs" ? (openBlock(), createElementBlock(
                Fragment,
                { key: 0 },
                [
                  createElementVNode("label", _hoisted_9, [
                    _cache[12] || (_cache[12] = createElementVNode(
                      "span",
                      null,
                      "模型",
                      -1
                      /* CACHED */
                    )),
                    createVNode(_component_z_select, {
                      size: "small",
                      modelValue: model.value,
                      "onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => model.value = $event),
                      disabled: busy.value
                    }, {
                      default: withCtx(() => [
                        createVNode(_component_z_option, {
                          value: "htdemucs",
                          label: "htdemucs · 人声 / 鼓 / 贝斯 / 其他（推荐）"
                        }),
                        createVNode(_component_z_option, {
                          value: "htdemucs_6s",
                          label: "htdemucs_6s · 额外拆出吉他 / 钢琴（较慢）"
                        })
                      ]),
                      _: 1
                      /* STABLE */
                    }, 8, ["modelValue", "disabled"])
                  ]),
                  createElementVNode("label", _hoisted_10, [
                    _cache[15] || (_cache[15] = createElementVNode(
                      "span",
                      null,
                      "Demucs 引擎 python.exe",
                      -1
                      /* CACHED */
                    )),
                    createElementVNode("div", _hoisted_11, [
                      createVNode(_component_z_input, {
                        size: "small",
                        modelValue: engine.value,
                        "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => engine.value = $event),
                        class: "flex",
                        disabled: busy.value,
                        placeholder: "自动检测或选择装有 demucs 的 python.exe"
                      }, null, 8, ["modelValue", "disabled"]),
                      createVNode(_component_z_button, {
                        size: "small",
                        disabled: busy.value,
                        onClick: detect
                      }, {
                        default: withCtx(() => [..._cache[13] || (_cache[13] = [
                          createTextVNode(
                            "自动检测",
                            -1
                            /* CACHED */
                          )
                        ])]),
                        _: 1
                        /* STABLE */
                      }, 8, ["disabled"]),
                      createVNode(_component_z_button, {
                        size: "small",
                        disabled: busy.value,
                        onClick: pickEngine
                      }, {
                        default: withCtx(() => [..._cache[14] || (_cache[14] = [
                          createTextVNode(
                            "浏览…",
                            -1
                            /* CACHED */
                          )
                        ])]),
                        _: 1
                        /* STABLE */
                      }, 8, ["disabled"])
                    ])
                  ])
                ],
                64
                /* STABLE_FRAGMENT */
              )) : createCommentVNode("v-if", true),
              createElementVNode("label", _hoisted_12, [
                _cache[17] || (_cache[17] = createElementVNode(
                  "span",
                  null,
                  "输出目录",
                  -1
                  /* CACHED */
                )),
                createElementVNode("div", _hoisted_13, [
                  createVNode(_component_z_input, {
                    size: "small",
                    modelValue: output.value,
                    "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => output.value = $event),
                    class: "flex",
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  createVNode(_component_z_button, {
                    size: "small",
                    disabled: busy.value,
                    onClick: pickOutput
                  }, {
                    default: withCtx(() => [..._cache[16] || (_cache[16] = [
                      createTextVNode(
                        "浏览…",
                        -1
                        /* CACHED */
                      )
                    ])]),
                    _: 1
                    /* STABLE */
                  }, 8, ["disabled"])
                ])
              ]),
              createElementVNode("div", _hoisted_14, [
                createElementVNode("div", _hoisted_15, [
                  createVNode(_component_z_switch, {
                    modelValue: subfolder.value,
                    "onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => subfolder.value = $event),
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  _cache[18] || (_cache[18] = createElementVNode(
                    "span",
                    null,
                    "每首歌单独子目录",
                    -1
                    /* CACHED */
                  ))
                ]),
                createElementVNode("div", _hoisted_16, [
                  createVNode(_component_z_switch, {
                    modelValue: makeMp3.value,
                    "onUpdate:modelValue": _cache[7] || (_cache[7] = ($event) => makeMp3.value = $event),
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  _cache[19] || (_cache[19] = createElementVNode(
                    "span",
                    null,
                    "同时导出 MP3（320k）",
                    -1
                    /* CACHED */
                  ))
                ])
              ])
            ])
          ]),
          createElementVNode("div", _hoisted_17, [
            result.value ? (openBlock(), createElementBlock("div", _hoisted_18, [
              _cache[21] || (_cache[21] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "分轨试听"),
                    createElementVNode("p", null, "每个音轨可以单独播放")
                  ])
                ],
                -1
                /* CACHED */
              )),
              (openBlock(true), createElementBlock(
                Fragment,
                null,
                renderList(result.value.files, (tr, key) => {
                  return openBlock(), createElementBlock("div", {
                    key,
                    class: "track-row"
                  }, [
                    createElementVNode("div", _hoisted_19, [
                      createTextVNode(
                        toDisplayString(label(key)) + " ",
                        1
                        /* TEXT */
                      ),
                      createElementVNode(
                        "span",
                        _hoisted_20,
                        toDisplayString(tr.name),
                        1
                        /* TEXT */
                      )
                    ]),
                    createElementVNode("audio", {
                      class: "audio",
                      controls: "",
                      preload: "metadata",
                      src: fileUrl(tr.path)
                    }, null, 8, _hoisted_21)
                  ]);
                }),
                128
                /* KEYED_FRAGMENT */
              ))
            ])) : createCommentVNode("v-if", true),
            createElementVNode("div", _hoisted_22, [
              _cache[25] || (_cache[25] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "分离任务"),
                    createElementVNode("p", null, "输出 24-bit WAV 分轨")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createVNode(_component_z_progress, {
                percent: progress.value,
                size: 10
              }, null, 8, ["percent"]),
              createElementVNode(
                "div",
                _hoisted_23,
                toDisplayString(stage.value),
                1
                /* TEXT */
              ),
              createElementVNode("div", _hoisted_24, [
                !busy.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 0,
                  type: "warning",
                  size: "small",
                  disabled: !source.value,
                  onClick: start
                }, {
                  default: withCtx(() => [..._cache[22] || (_cache[22] = [
                    createTextVNode(
                      "开始分离",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])) : (openBlock(), createBlock(_component_z_button, {
                  key: 1,
                  type: "danger",
                  size: "small",
                  onClick: cancel
                }, {
                  default: withCtx(() => [..._cache[23] || (_cache[23] = [
                    createTextVNode(
                      "停止",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                })),
                createVNode(_component_z_button, {
                  size: "small",
                  disabled: busy.value,
                  onClick: openOutput
                }, {
                  default: withCtx(() => [..._cache[24] || (_cache[24] = [
                    createTextVNode(
                      "打开输出",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])
              ]),
              result.value ? (openBlock(), createElementBlock(
                "div",
                _hoisted_25,
                "完成：" + toDisplayString(result.value.elapsed) + " 秒 · " + toDisplayString(result.value.dir),
                1
                /* TEXT */
              )) : createCommentVNode("v-if", true)
            ]),
            createElementVNode("div", _hoisted_26, [
              _cache[26] || (_cache[26] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "日志"),
                    createElementVNode("p", null, "解码、分离与导出过程")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createVNode(_component_z_scrollbar, {
                fixed: false,
                class: "log-scroll"
              }, {
                default: withCtx(() => [
                  createElementVNode(
                    "pre",
                    _hoisted_27,
                    toDisplayString(logs.value.join("\n") || "运行日志会显示在这里…"),
                    1
                    /* TEXT */
                  )
                ]),
                _: 1
                /* STABLE */
              })
            ])
          ])
        ])
      ]);
    };
  }
};
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-7e0deb89"]]);
export {
  Page as default
};
