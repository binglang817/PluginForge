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
const computed = N$1["computed"];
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
const withKeys = N$1["withKeys"];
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
const _hoisted_4 = { class: "two-col" };
const _hoisted_5 = { class: "col" };
const _hoisted_6 = { class: "card result-card" };
const _hoisted_7 = {
  key: 0,
  class: "empty-line"
};
const _hoisted_8 = { class: "result-title" };
const _hoisted_9 = { class: "meta" };
const _hoisted_10 = { class: "desc" };
const _hoisted_11 = { class: "parts" };
const _hoisted_12 = { class: "muted small" };
const _hoisted_13 = { class: "part-index" };
const _hoisted_14 = { class: "part-title" };
const _hoisted_15 = { class: "muted small" };
const _hoisted_16 = { class: "card" };
const _hoisted_17 = { class: "field" };
const _hoisted_18 = { class: "row" };
const _hoisted_19 = { class: "grid2" };
const _hoisted_20 = { class: "field" };
const _hoisted_21 = { class: "field" };
const _hoisted_22 = { class: "field" };
const _hoisted_23 = {
  key: 0,
  class: "cookie-hint"
};
const _hoisted_24 = {
  key: 1,
  class: "row cookie-file-row"
};
const _hoisted_25 = {
  key: 2,
  class: "cookie-saved"
};
const _hoisted_26 = { class: "row checks" };
const _hoisted_27 = { class: "check-line" };
const _hoisted_28 = { class: "check-line" };
const _hoisted_29 = { class: "col" };
const _hoisted_30 = { class: "card" };
const _hoisted_31 = { class: "stage" };
const _hoisted_32 = { class: "row" };
const _hoisted_33 = {
  key: 0,
  class: "muted small"
};
const _hoisted_34 = { class: "card log-card" };
const _hoisted_35 = { class: "log" };
const _sfc_main = {
  __name: "BilibiliPage",
  setup(__props) {
    const qualities = [
      ["最佳画质", "bestvideo*+bestaudio/best"],
      ["2160P", "bestvideo*[height<=2160]+bestaudio/best[height<=2160]"],
      ["1080P", "bestvideo*[height<=1080]+bestaudio/best[height<=1080]"],
      ["720P", "bestvideo*[height<=720]+bestaudio/best[height<=720]"],
      ["480P", "bestvideo*[height<=480]+bestaudio/best[height<=480]"],
      ["360P", "bestvideo*[height<=360]+bestaudio/best[height<=360]"],
      ["仅音频（M4A）", "bestaudio/best"]
    ];
    const url = ref(useLocal("bili.last_url", ""));
    const output = ref(useLocal("bili.output_dir", joinPath(dataDir(), "output", "bilibili")));
    const quality = ref(useLocal("bili.quality", "bestvideo*+bestaudio/best"));
    const container = ref(useLocal("bili.container", "MP4"));
    const cookie = ref(useLocal("bili.cookie", "none"));
    const cookieFile = ref(useLocal("bili.cookie_file", ""));
    const subtitles = ref(useLocal("bili.subtitles", true));
    const cover = ref(useLocal("bili.cover", false));
    const info = ref(null);
    const picked = ref([]);
    const busy = ref(false);
    const progress = ref(0);
    const stage = ref("等待解析");
    const logs = ref([]);
    const jobId = ref("");
    const resultText = ref("");
    const canStart = computed(() => !!info.value && (!info.value.is_playlist || picked.value.some(Boolean)));
    const browserName = computed(() => ({ edge: "Edge", chrome: "Chrome", firefox: "Firefox" })[cookie.value] || "");
    for (const [k, v] of Object.entries({ "bili.last_url": url, "bili.output_dir": output, "bili.quality": quality, "bili.container": container, "bili.cookie": cookie, "bili.cookie_file": cookieFile, "bili.subtitles": subtitles, "bili.cover": cover })) watch(v, (val) => saveLocal(k, val));
    function opts() {
      return { cookie: cookie.value, cookie_file: cookieFile.value };
    }
    async function paste() {
      try {
        url.value = await navigator.clipboard.readText();
      } catch (_) {
      }
    }
    async function pickOutput() {
      const p = await window.pf.openDirectory({ title: "选择保存目录", defaultPath: output.value });
      if (p) output.value = p;
    }
    async function pickCookie() {
      const p = await window.pf.openFile({ title: "选择 cookies.txt", filters: [{ name: "Cookies", extensions: ["txt"] }] });
      if (!p.length) return;
      try {
        const saved = await api("/api/cookies/import", { method: "POST", body: { path: p[0] } });
        cookieFile.value = saved.path;
        cookie.value = "file";
      } catch (e) {
        notifyError(e.message);
      }
    }
    function openOutput() {
      if (output.value) window.pf.openPath(output.value);
    }
    async function parse() {
      if (busy.value || !url.value.trim()) return;
      busy.value = true;
      progress.value = 0;
      stage.value = "正在读取视频信息…";
      info.value = null;
      logs.value = [`解析：${url.value}`];
      resultText.value = "";
      try {
        const result = await runJob("/api/bili/parse", { url: url.value, ...opts() }, (s) => {
          jobId.value = s.id;
          progress.value = s.progress;
          stage.value = s.stage;
          if (s.logs.length) logs.value = s.logs;
        });
        info.value = result.info;
        url.value = result.url;
        picked.value = (result.info.entries || []).map(() => true);
        stage.value = "解析完成，可以开始下载";
        progress.value = 100;
      } catch (e) {
        stage.value = e.message;
        notifyError(e.message);
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function items() {
      if (!info.value) return [];
      if (info.value.is_playlist) return info.value.entries.filter((_, i) => picked.value[i]);
      return [{ title: info.value.title, url: info.value.url }];
    }
    async function download() {
      if (busy.value || !info.value) return;
      busy.value = true;
      progress.value = 0;
      stage.value = "准备下载…";
      logs.value = [`开始下载 ${items().length} 个条目`];
      resultText.value = "";
      try {
        const result = await runJob("/api/bili/download", { url: url.value, items: items(), output_dir: output.value, quality: quality.value, container: container.value.toLowerCase(), subtitles: subtitles.value, cover: cover.value, ...opts() }, (s) => {
          jobId.value = s.id;
          progress.value = s.progress;
          stage.value = s.stage;
          if (s.logs.length) logs.value = s.logs;
        });
        stage.value = `完成 ${result.count} / ${result.items} 个条目`;
        progress.value = 100;
        resultText.value = `保存目录：${result.dir}`;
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
    onMounted(async () => {
      try {
        const saved = await api("/api/cookies/bilibili");
        if (saved.exists) {
          cookieFile.value = saved.path;
          cookie.value = "file";
        }
      } catch (_) {
      }
    });
    return (_ctx, _cache) => {
      const _component_z_input = resolveComponent("z-input");
      const _component_z_button = resolveComponent("z-button");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      const _component_z_checkbox = resolveComponent("z-checkbox");
      const _component_z_option = resolveComponent("z-option");
      const _component_z_select = resolveComponent("z-select");
      const _component_z_switch = resolveComponent("z-switch");
      const _component_z_progress = resolveComponent("z-progress");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          _cache[10] || (_cache[10] = createElementVNode(
            "div",
            { class: "card-head" },
            [
              createElementVNode("div", null, [
                createElementVNode("h3", null, "视频链接"),
                createElementVNode("p", null, "支持 bilibili.com 的视频 / 番剧 / 分P / 合集，以及 b23.tv 短链")
              ])
            ],
            -1
            /* CACHED */
          )),
          createElementVNode("div", _hoisted_3, [
            createVNode(_component_z_input, {
              size: "small",
              modelValue: url.value,
              "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => url.value = $event),
              class: "flex",
              placeholder: "粘贴 Bilibili 链接或 BV 号，例如 https://www.bilibili.com/video/BV1GJ411x7h7",
              onKeyup: withKeys(parse, ["enter"])
            }, null, 8, ["modelValue"]),
            createVNode(_component_z_button, {
              size: "small",
              disabled: busy.value,
              onClick: paste
            }, {
              default: withCtx(() => [..._cache[8] || (_cache[8] = [
                createTextVNode(
                  "粘贴",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"]),
            createVNode(_component_z_button, {
              type: "warning",
              size: "small",
              disabled: busy.value,
              onClick: parse
            }, {
              default: withCtx(() => [..._cache[9] || (_cache[9] = [
                createTextVNode(
                  "解析",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"])
          ])
        ]),
        createElementVNode("div", _hoisted_4, [
          createElementVNode("div", _hoisted_5, [
            createElementVNode("div", _hoisted_6, [
              _cache[11] || (_cache[11] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "解析结果"),
                    createElementVNode("p", null, "粘贴链接后点击「解析」")
                  ])
                ],
                -1
                /* CACHED */
              )),
              !info.value ? (openBlock(), createElementBlock("div", _hoisted_7, "尚未解析")) : (openBlock(), createElementBlock(
                Fragment,
                { key: 1 },
                [
                  createElementVNode(
                    "div",
                    _hoisted_8,
                    toDisplayString(info.value.title),
                    1
                    /* TEXT */
                  ),
                  createElementVNode(
                    "div",
                    _hoisted_9,
                    toDisplayString([info.value.uploader, unref(fmtDuration)(info.value.duration), info.value.id].filter(Boolean).join("  ·  ")),
                    1
                    /* TEXT */
                  ),
                  info.value.description ? (openBlock(), createBlock(_component_z_scrollbar, {
                    key: 0,
                    fixed: false,
                    class: "desc-scroll"
                  }, {
                    default: withCtx(() => [
                      createElementVNode(
                        "div",
                        _hoisted_10,
                        toDisplayString(info.value.description),
                        1
                        /* TEXT */
                      )
                    ]),
                    _: 1
                    /* STABLE */
                  })) : createCommentVNode("v-if", true),
                  info.value.is_playlist ? (openBlock(), createBlock(_component_z_scrollbar, {
                    key: 1,
                    fixed: false,
                    class: "parts-scroll"
                  }, {
                    default: withCtx(() => [
                      createElementVNode("div", _hoisted_11, [
                        createElementVNode(
                          "div",
                          _hoisted_12,
                          "分P / 条目（" + toDisplayString(info.value.entries.length) + "）",
                          1
                          /* TEXT */
                        ),
                        (openBlock(true), createElementBlock(
                          Fragment,
                          null,
                          renderList(info.value.entries, (e, i) => {
                            return openBlock(), createElementBlock("div", {
                              key: i,
                              class: "part-row"
                            }, [
                              createVNode(_component_z_checkbox, {
                                modelValue: picked.value[i],
                                "onUpdate:modelValue": ($event) => picked.value[i] = $event,
                                disabled: busy.value,
                                size: "mini"
                              }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled"]),
                              createElementVNode(
                                "span",
                                _hoisted_13,
                                toDisplayString(String(i + 1).padStart(2, "0")),
                                1
                                /* TEXT */
                              ),
                              createElementVNode(
                                "span",
                                _hoisted_14,
                                toDisplayString(e.title),
                                1
                                /* TEXT */
                              ),
                              createElementVNode(
                                "span",
                                _hoisted_15,
                                toDisplayString(unref(fmtDuration)(e.duration)),
                                1
                                /* TEXT */
                              )
                            ]);
                          }),
                          128
                          /* KEYED_FRAGMENT */
                        ))
                      ])
                    ]),
                    _: 1
                    /* STABLE */
                  })) : createCommentVNode("v-if", true)
                ],
                64
                /* STABLE_FRAGMENT */
              ))
            ]),
            createElementVNode("div", _hoisted_16, [
              _cache[20] || (_cache[20] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "下载设置"),
                    createElementVNode("p", null, "yt-dlp + 内置 ffmpeg")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createElementVNode("label", _hoisted_17, [
                _cache[13] || (_cache[13] = createElementVNode(
                  "span",
                  null,
                  "输出目录",
                  -1
                  /* CACHED */
                )),
                createElementVNode("div", _hoisted_18, [
                  createVNode(_component_z_input, {
                    size: "small",
                    modelValue: output.value,
                    "onUpdate:modelValue": _cache[1] || (_cache[1] = ($event) => output.value = $event),
                    class: "flex",
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  createVNode(_component_z_button, {
                    size: "small",
                    disabled: busy.value,
                    onClick: pickOutput
                  }, {
                    default: withCtx(() => [..._cache[12] || (_cache[12] = [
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
              createElementVNode("div", _hoisted_19, [
                createElementVNode("label", _hoisted_20, [
                  _cache[14] || (_cache[14] = createElementVNode(
                    "span",
                    null,
                    "清晰度",
                    -1
                    /* CACHED */
                  )),
                  createVNode(_component_z_select, {
                    size: "small",
                    modelValue: quality.value,
                    "onUpdate:modelValue": _cache[2] || (_cache[2] = ($event) => quality.value = $event),
                    disabled: busy.value
                  }, {
                    default: withCtx(() => [
                      (openBlock(), createElementBlock(
                        Fragment,
                        null,
                        renderList(qualities, (q) => {
                          return createVNode(_component_z_option, {
                            key: q[1],
                            value: q[1],
                            label: q[0]
                          }, null, 8, ["value", "label"]);
                        }),
                        64
                        /* STABLE_FRAGMENT */
                      ))
                    ]),
                    _: 1
                    /* STABLE */
                  }, 8, ["modelValue", "disabled"])
                ]),
                createElementVNode("label", _hoisted_21, [
                  _cache[15] || (_cache[15] = createElementVNode(
                    "span",
                    null,
                    "封装格式",
                    -1
                    /* CACHED */
                  )),
                  createVNode(_component_z_select, {
                    size: "small",
                    modelValue: container.value,
                    "onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => container.value = $event),
                    disabled: busy.value || quality.value === "bestaudio/best"
                  }, {
                    default: withCtx(() => [
                      createVNode(_component_z_option, {
                        value: "MP4",
                        label: "MP4"
                      }),
                      createVNode(_component_z_option, {
                        value: "MKV",
                        label: "MKV"
                      })
                    ]),
                    _: 1
                    /* STABLE */
                  }, 8, ["modelValue", "disabled"])
                ])
              ]),
              createElementVNode("label", _hoisted_22, [
                _cache[16] || (_cache[16] = createElementVNode(
                  "span",
                  null,
                  "Cookie（用于登录后才能看的高画质）",
                  -1
                  /* CACHED */
                )),
                createVNode(_component_z_select, {
                  size: "small",
                  modelValue: cookie.value,
                  "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => cookie.value = $event),
                  disabled: busy.value
                }, {
                  default: withCtx(() => [
                    createVNode(_component_z_option, {
                      value: "none",
                      label: "不使用（匿名清晰度）"
                    }),
                    createVNode(_component_z_option, {
                      value: "edge",
                      label: "从 Edge 读取"
                    }),
                    createVNode(_component_z_option, {
                      value: "chrome",
                      label: "从 Chrome 读取"
                    }),
                    createVNode(_component_z_option, {
                      value: "firefox",
                      label: "从 Firefox 读取"
                    }),
                    createVNode(_component_z_option, {
                      value: "file",
                      label: "Cookies 文件（Netscape 格式）"
                    })
                  ]),
                  _: 1
                  /* STABLE */
                }, 8, ["modelValue", "disabled"])
              ]),
              browserName.value ? (openBlock(), createElementBlock(
                "div",
                _hoisted_23,
                "使用 " + toDisplayString(browserName.value) + " Cookie 时不必关闭浏览器；如果 Cookie 数据库被占用而读取失败，程序会自动改用匿名下载（可能无法获得登录后的高画质）。需要登录后的高画质时，建议改用 cookies.txt 文件。",
                1
                /* TEXT */
              )) : createCommentVNode("v-if", true),
              cookie.value === "file" ? (openBlock(), createElementBlock("div", _hoisted_24, [
                createVNode(_component_z_input, {
                  size: "small",
                  modelValue: cookieFile.value,
                  "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => cookieFile.value = $event),
                  class: "flex",
                  placeholder: "cookies.txt 路径",
                  disabled: busy.value
                }, null, 8, ["modelValue", "disabled"]),
                createVNode(_component_z_button, {
                  size: "small",
                  disabled: busy.value,
                  onClick: pickCookie
                }, {
                  default: withCtx(() => [..._cache[17] || (_cache[17] = [
                    createTextVNode(
                      "导入 cookies.txt",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])
              ])) : createCommentVNode("v-if", true),
              cookie.value === "file" && cookieFile.value ? (openBlock(), createElementBlock("div", _hoisted_25, "已记住此 Cookie 文件，下次启动自动使用。")) : createCommentVNode("v-if", true),
              createElementVNode("div", _hoisted_26, [
                createElementVNode("div", _hoisted_27, [
                  createVNode(_component_z_switch, {
                    modelValue: subtitles.value,
                    "onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => subtitles.value = $event),
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  _cache[18] || (_cache[18] = createElementVNode(
                    "span",
                    null,
                    "下载字幕（转为 SRT）",
                    -1
                    /* CACHED */
                  ))
                ]),
                createElementVNode("div", _hoisted_28, [
                  createVNode(_component_z_switch, {
                    modelValue: cover.value,
                    "onUpdate:modelValue": _cache[7] || (_cache[7] = ($event) => cover.value = $event),
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  _cache[19] || (_cache[19] = createElementVNode(
                    "span",
                    null,
                    "保存封面图",
                    -1
                    /* CACHED */
                  ))
                ])
              ])
            ])
          ]),
          createElementVNode("div", _hoisted_29, [
            createElementVNode("div", _hoisted_30, [
              _cache[24] || (_cache[24] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "下载任务"),
                    createElementVNode("p", null, "解析完成后开始下载")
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
                _hoisted_31,
                toDisplayString(stage.value),
                1
                /* TEXT */
              ),
              createElementVNode("div", _hoisted_32, [
                !busy.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 0,
                  type: "warning",
                  size: "small",
                  disabled: !canStart.value,
                  onClick: download
                }, {
                  default: withCtx(() => [..._cache[21] || (_cache[21] = [
                    createTextVNode(
                      "开始下载",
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
                  default: withCtx(() => [..._cache[22] || (_cache[22] = [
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
                  default: withCtx(() => [..._cache[23] || (_cache[23] = [
                    createTextVNode(
                      "打开目录",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])
              ]),
              resultText.value ? (openBlock(), createElementBlock(
                "div",
                _hoisted_33,
                toDisplayString(resultText.value),
                1
                /* TEXT */
              )) : createCommentVNode("v-if", true)
            ]),
            createElementVNode("div", _hoisted_34, [
              _cache[25] || (_cache[25] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "日志"),
                    createElementVNode("p", null, "解析、下载与合并过程")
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
                    _hoisted_35,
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
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-a426f2fe"]]);
export {
  Page as default
};
