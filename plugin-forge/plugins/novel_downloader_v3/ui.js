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
const normalizeClass = N$1["normalizeClass"];
N$1["normalizeProps"];
N$1["normalizeStyle"];
N$1["onActivated"];
N$1["onBeforeMount"];
N$1["onBeforeUnmount"];
N$1["onBeforeUpdate"];
N$1["onDeactivated"];
N$1["onErrorCaptured"];
N$1["onMounted"];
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
N$1["unref"];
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
const _hoisted_6 = { class: "card" };
const _hoisted_7 = {
  key: 0,
  class: "empty-line"
};
const _hoisted_8 = { class: "book-title" };
const _hoisted_9 = { class: "meta" };
const _hoisted_10 = { class: "volume-head" };
const _hoisted_11 = { class: "muted small" };
const _hoisted_12 = { class: "row" };
const _hoisted_13 = { class: "volumes" };
const _hoisted_14 = { class: "volume-name" };
const _hoisted_15 = { class: "muted small" };
const _hoisted_16 = { class: "card" };
const _hoisted_17 = { class: "field" };
const _hoisted_18 = { class: "row" };
const _hoisted_19 = { class: "grid3" };
const _hoisted_20 = { class: "field" };
const _hoisted_21 = { class: "col" };
const _hoisted_22 = { class: "card task-card" };
const _hoisted_23 = { class: "stage" };
const _hoisted_24 = { class: "row" };
const _hoisted_25 = {
  key: 0,
  class: "muted small"
};
const _hoisted_26 = {
  key: 1,
  class: "muted small"
};
const _hoisted_27 = { class: "card log-card" };
const _hoisted_28 = { class: "log" };
const _sfc_main = {
  __name: "NovelV3Page",
  setup(__props) {
    const url = ref(useLocal("novel3.last_url", ""));
    const output = ref(useLocal("novel3.output_dir", joinPath(dataDir(), "output", "novel-v3")));
    const fontSize = ref(useLocal("novel3.font_size", 12));
    const book = ref(null);
    const descExpanded = ref(false);
    const picked = ref({});
    const busy = ref(false);
    const progress = ref(0);
    const stage = ref("等待解析");
    const logs = ref([]);
    const jobId = ref("");
    const resultText = ref("");
    const resumePayload = ref(null);
    const verifyCookie = ref("");
    let stopRequested = false;
    const selectedCount = computed(() => book.value ? book.value.volumes.filter((v) => picked.value[v.index]).length : 0);
    const selectedChapters = computed(() => book.value ? book.value.volumes.filter((v) => picked.value[v.index]).reduce((a, v) => a + v.chapters, 0) : 0);
    for (const [k, v] of Object.entries({ "novel3.last_url": url, "novel3.output_dir": output, "novel3.font_size": fontSize })) watch(v, (val) => saveLocal(k, val));
    function setAll(v) {
      if (book.value) for (const item of book.value.volumes) picked.value[item.index] = v;
    }
    async function pickOutput() {
      const p = await window.pf.openDirectory({ title: "选择输出目录", defaultPath: output.value });
      if (p) output.value = p;
    }
    function openOutput() {
      if (output.value) window.pf.openPath(output.value);
    }
    function isChallengeError(message) {
      return /人机验证|人機驗證|人机阅读|人機閱讀|cloudflare|challenge/i.test(String(message || ""));
    }
    function verifyUrlFor(message) {
      const found = String(message || "").match(/https?:\/\/[^\s，。；）)】"'<>]+/);
      if (found) return found[0].replace(/[),.;]+$/, "");
      return url.value.trim() || "https://www.linovelib.com/";
    }
    async function askHumanVerify(message) {
      if (!window.pf?.openVerify) return false;
      stage.value = "检测到人机验证，请在弹出的窗口中亲自完成验证，完成后关闭该窗口…";
      try {
        const result = await window.pf.openVerify(verifyUrlFor(message));
        if (result && result.ok && result.cookie) {
          verifyCookie.value = result.cookie;
          return true;
        }
      } catch (e) {
        notifyError(String(e?.message || e));
      }
      return false;
    }
    async function parse() {
      if (busy.value || !url.value.trim()) return;
      busy.value = true;
      progress.value = 0;
      stage.value = "正在获取书籍信息…";
      book.value = null;
      logs.value = [`解析：${url.value}`];
      resultText.value = "";
      resumePayload.value = null;
      try {
        let verifyAttempts = 0;
        while (true) {
          try {
            const result = await runJob("/api/novel3/parse", { url: url.value, output_dir: output.value, font_size: fontSize.value, cookie: verifyCookie.value || void 0 }, (s) => {
              jobId.value = s.id;
              progress.value = s.progress;
              stage.value = s.stage;
              logs.value = s.logs;
            });
            book.value = result;
            const p = {};
            for (const v of result.volumes) p[v.index] = true;
            picked.value = p;
            descExpanded.value = false;
            stage.value = "解析完成，请选择分卷后开始生成";
            progress.value = 100;
            return;
          } catch (e) {
            if (isChallengeError(e.message) && verifyAttempts < 3) {
              verifyAttempts += 1;
              if (await askHumanVerify(e.message)) continue;
            }
            throw e;
          }
        }
      } catch (e) {
        stage.value = e.message;
        notifyError(e.message);
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function downloadPayload() {
      return {
        token: book.value.token,
        url: url.value,
        volumes: book.value.volumes.filter((v) => picked.value[v.index]).map((v) => v.index),
        output_dir: output.value,
        font_size: fontSize.value
      };
    }
    async function runDownload(payload) {
      stopRequested = false;
      busy.value = true;
      progress.value = 0;
      stage.value = payload.resume ? "从断点继续…" : `准备生成 ${selectedCount.value} 卷…`;
      logs.value = [];
      resultText.value = "";
      try {
        let current = payload;
        let verifyAttempts = 0;
        while (true) {
          try {
            const result = await runJob("/api/novel3/download", current, (s) => {
              jobId.value = s.id;
              progress.value = s.progress;
              stage.value = s.stage;
              logs.value = s.logs;
            });
            stage.value = `完成 · ${result.volumes} 卷 · ${result.chapter_count} 章 · ${result.image_count} 张插图`;
            resultText.value = result.paths.length ? `保存位置：${result.paths[0]}` : "";
            progress.value = 100;
            resumePayload.value = null;
            return;
          } catch (e) {
            if (isChallengeError(e.message) && verifyAttempts < 3) {
              verifyAttempts += 1;
              if (await askHumanVerify(e.message)) {
                if (stopRequested) throw new Error("已停止");
                current = { ...current, cookie: verifyCookie.value, resume: true };
                resumePayload.value = current;
                progress.value = 0;
                logs.value = [];
                stage.value = "人机验证完成，正在从断点继续…";
                continue;
              }
            }
            if (stopRequested) throw new Error("已停止");
            throw e;
          }
        }
      } catch (e) {
        if (e.message === "已停止" || stopRequested) stage.value = "已停止，可点击「继续（重试）」从断点继续";
        else {
          stage.value = e.message;
          notifyError(e.message);
          if (e.message.includes("已失效")) resumePayload.value = null;
        }
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    async function download() {
      if (busy.value || !book.value || !selectedCount.value) return;
      const payload = downloadPayload();
      resumePayload.value = payload;
      await runDownload(payload);
    }
    async function resumeDownload() {
      if (busy.value || !resumePayload.value) return;
      await runDownload({ ...resumePayload.value, resume: true });
    }
    function cancel() {
      stopRequested = true;
      stage.value = "正在停止…";
      window.pf.closeVerify?.();
      cancelJob(jobId.value);
    }
    return (_ctx, _cache) => {
      const _component_z_input = resolveComponent("z-input");
      const _component_z_button = resolveComponent("z-button");
      const _component_z_checkbox = resolveComponent("z-checkbox");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      const _component_z_progress = resolveComponent("z-progress");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          _cache[7] || (_cache[7] = createElementVNode(
            "div",
            { class: "card-head" },
            [
              createElementVNode("div", null, [
                createElementVNode("h3", null, "书籍链接"),
                createElementVNode("p", null, "支持书名 / pathWord / linovelib 链接 / CopyManga 链接")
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
              placeholder: "输入书名、pathWord，或粘贴 linovelib / CopyManga 链接",
              onKeyup: withKeys(parse, ["enter"])
            }, null, 8, ["modelValue"]),
            createVNode(_component_z_button, {
              type: "warning",
              size: "small",
              disabled: busy.value,
              onClick: parse
            }, {
              default: withCtx(() => [..._cache[6] || (_cache[6] = [
                createTextVNode(
                  "解析目录",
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
              _cache[10] || (_cache[10] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "书籍信息"),
                    createElementVNode("p", null, "解析后选择分卷")
                  ])
                ],
                -1
                /* CACHED */
              )),
              !book.value ? (openBlock(), createElementBlock("div", _hoisted_7, "尚未解析")) : (openBlock(), createElementBlock(
                Fragment,
                { key: 1 },
                [
                  createElementVNode(
                    "div",
                    _hoisted_8,
                    "《" + toDisplayString(book.value.title) + "》",
                    1
                    /* TEXT */
                  ),
                  createElementVNode(
                    "div",
                    _hoisted_9,
                    toDisplayString(book.value.author || "作者未知") + " · " + toDisplayString(book.value.site) + " · " + toDisplayString(book.value.volume_count) + " 卷 / " + toDisplayString(book.value.chapter_count) + " 章",
                    1
                    /* TEXT */
                  ),
                  book.value.description ? (openBlock(), createElementBlock(
                    "div",
                    {
                      key: 0,
                      class: normalizeClass(["desc-wrap", { "is-clamped": book.value.description.length > 90 && !descExpanded.value }])
                    },
                    [
                      createElementVNode(
                        "div",
                        {
                          class: normalizeClass(["desc", { open: descExpanded.value }])
                        },
                        toDisplayString(book.value.description),
                        3
                        /* TEXT, CLASS */
                      ),
                      book.value.description.length > 90 ? (openBlock(), createBlock(_component_z_button, {
                        key: 0,
                        size: "small",
                        class: "desc-toggle",
                        onClick: _cache[1] || (_cache[1] = ($event) => descExpanded.value = !descExpanded.value)
                      }, {
                        default: withCtx(() => [
                          createTextVNode(
                            toDisplayString(descExpanded.value ? "收起简介" : "展开简介"),
                            1
                            /* TEXT */
                          )
                        ]),
                        _: 1
                        /* STABLE */
                      })) : createCommentVNode("v-if", true)
                    ],
                    2
                    /* CLASS */
                  )) : createCommentVNode("v-if", true),
                  createElementVNode("div", _hoisted_10, [
                    createElementVNode(
                      "span",
                      _hoisted_11,
                      "已选 " + toDisplayString(selectedCount.value) + " 卷 · " + toDisplayString(selectedChapters.value) + " 章",
                      1
                      /* TEXT */
                    ),
                    createElementVNode("span", _hoisted_12, [
                      createVNode(_component_z_button, {
                        size: "small",
                        onClick: _cache[2] || (_cache[2] = ($event) => setAll(true))
                      }, {
                        default: withCtx(() => [..._cache[8] || (_cache[8] = [
                          createTextVNode(
                            "全选",
                            -1
                            /* CACHED */
                          )
                        ])]),
                        _: 1
                        /* STABLE */
                      }),
                      createVNode(_component_z_button, {
                        size: "small",
                        onClick: _cache[3] || (_cache[3] = ($event) => setAll(false))
                      }, {
                        default: withCtx(() => [..._cache[9] || (_cache[9] = [
                          createTextVNode(
                            "全不选",
                            -1
                            /* CACHED */
                          )
                        ])]),
                        _: 1
                        /* STABLE */
                      })
                    ])
                  ]),
                  createVNode(_component_z_scrollbar, {
                    fixed: false,
                    class: "volumes-scroll"
                  }, {
                    default: withCtx(() => [
                      createElementVNode("div", _hoisted_13, [
                        (openBlock(true), createElementBlock(
                          Fragment,
                          null,
                          renderList(book.value.volumes, (v) => {
                            return openBlock(), createElementBlock("div", {
                              key: v.index,
                              class: "volume-row"
                            }, [
                              createVNode(_component_z_checkbox, {
                                modelValue: picked.value[v.index],
                                "onUpdate:modelValue": ($event) => picked.value[v.index] = $event,
                                disabled: busy.value,
                                size: "mini"
                              }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled"]),
                              createElementVNode(
                                "span",
                                _hoisted_14,
                                toDisplayString(v.name),
                                1
                                /* TEXT */
                              ),
                              createElementVNode(
                                "span",
                                _hoisted_15,
                                toDisplayString(v.chapters) + " 章",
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
                  })
                ],
                64
                /* STABLE_FRAGMENT */
              ))
            ]),
            createElementVNode("div", _hoisted_16, [
              _cache[14] || (_cache[14] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "生成设置"),
                    createElementVNode("p", null, "每卷生成一个 DOCX，正文黑体、图片内嵌")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createElementVNode("label", _hoisted_17, [
                _cache[12] || (_cache[12] = createElementVNode(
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
                    "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => output.value = $event),
                    class: "flex",
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  createVNode(_component_z_button, {
                    size: "small",
                    disabled: busy.value,
                    onClick: pickOutput
                  }, {
                    default: withCtx(() => [..._cache[11] || (_cache[11] = [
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
                  _cache[13] || (_cache[13] = createElementVNode(
                    "span",
                    null,
                    "字号 (pt)",
                    -1
                    /* CACHED */
                  )),
                  createVNode(_component_z_input, {
                    size: "small",
                    type: "number",
                    modelValue: fontSize.value,
                    "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => fontSize.value = $event),
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"])
                ])
              ])
            ])
          ]),
          createElementVNode("div", _hoisted_21, [
            createElementVNode("div", _hoisted_22, [
              _cache[19] || (_cache[19] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "下载任务"),
                    createElementVNode("p", null, "逐章抓取并生成 DOCX")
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
                  disabled: !book.value || !selectedCount.value,
                  onClick: download
                }, {
                  default: withCtx(() => [..._cache[15] || (_cache[15] = [
                    createTextVNode(
                      "开始生成",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])) : createCommentVNode("v-if", true),
                !busy.value && resumePayload.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 1,
                  size: "small",
                  onClick: resumeDownload
                }, {
                  default: withCtx(() => [..._cache[16] || (_cache[16] = [
                    createTextVNode(
                      "继续（重试）",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                })) : createCommentVNode("v-if", true),
                busy.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 2,
                  type: "danger",
                  size: "small",
                  onClick: cancel
                }, {
                  default: withCtx(() => [..._cache[17] || (_cache[17] = [
                    createTextVNode(
                      "停止",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                })) : createCommentVNode("v-if", true),
                createVNode(_component_z_button, {
                  size: "small",
                  disabled: busy.value,
                  onClick: openOutput
                }, {
                  default: withCtx(() => [..._cache[18] || (_cache[18] = [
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
              !busy.value && resumePayload.value ? (openBlock(), createElementBlock("div", _hoisted_25, "从断点继续，已完成的卷和章节不会重下")) : createCommentVNode("v-if", true),
              resultText.value ? (openBlock(), createElementBlock(
                "div",
                _hoisted_26,
                toDisplayString(resultText.value),
                1
                /* TEXT */
              )) : createCommentVNode("v-if", true)
            ]),
            createElementVNode("div", _hoisted_27, [
              _cache[20] || (_cache[20] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "日志"),
                    createElementVNode("p", null, "逐章抓取与生成过程")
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
                    _hoisted_28,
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
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-7c993b9b"]]);
export {
  Page as default
};
