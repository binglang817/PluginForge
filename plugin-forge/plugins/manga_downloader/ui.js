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
const vModelCheckbox = N$1["vModelCheckbox"];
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
const withDirectives = N$1["withDirectives"];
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
const _hoisted_1 = { class: "page manga-page" };
const _hoisted_2 = { class: "card" };
const _hoisted_3 = { class: "card-head" };
const _hoisted_4 = { class: "source-picker" };
const _hoisted_5 = { class: "row" };
const _hoisted_6 = { class: "row search-row" };
const _hoisted_7 = {
  key: 0,
  class: "search-summary muted small"
};
const _hoisted_8 = { key: 0 };
const _hoisted_9 = {
  key: 1,
  class: "search-results"
};
const _hoisted_10 = ["disabled", "onClick"];
const _hoisted_11 = { class: "sr-title" };
const _hoisted_12 = { class: "sr-meta muted small" };
const _hoisted_13 = { class: "sr-source muted small" };
const _hoisted_14 = { class: "two-col" };
const _hoisted_15 = { class: "col" };
const _hoisted_16 = { class: "card" };
const _hoisted_17 = {
  key: 0,
  class: "empty-line"
};
const _hoisted_18 = { class: "comic-top" };
const _hoisted_19 = ["src"];
const _hoisted_20 = { class: "comic-info" };
const _hoisted_21 = { class: "book-title" };
const _hoisted_22 = { class: "meta" };
const _hoisted_23 = {
  key: 0,
  class: "tag-line muted small"
};
const _hoisted_24 = { class: "chapter-head" };
const _hoisted_25 = { class: "muted small" };
const _hoisted_26 = { class: "row chapter-buttons" };
const _hoisted_27 = { class: "row range-row" };
const _hoisted_28 = { class: "chapters" };
const _hoisted_29 = ["onUpdate:modelValue", "disabled"];
const _hoisted_30 = { class: "chapter-number" };
const _hoisted_31 = { class: "chapter-title" };
const _hoisted_32 = { class: "card" };
const _hoisted_33 = { class: "field" };
const _hoisted_34 = { class: "row" };
const _hoisted_35 = { class: "field" };
const _hoisted_36 = { class: "muted small" };
const _hoisted_37 = {
  key: 0,
  class: "field"
};
const _hoisted_38 = { class: "row" };
const _hoisted_39 = { class: "col" };
const _hoisted_40 = { class: "card task-card" };
const _hoisted_41 = { class: "stage" };
const _hoisted_42 = { class: "row" };
const _hoisted_43 = {
  key: 0,
  class: "muted small result-text"
};
const _hoisted_44 = { class: "card log-card" };
const _hoisted_45 = { class: "log" };
const _sfc_main = {
  __name: "MangaDownloaderPage",
  setup(__props) {
    const url = ref(useLocal("manga.last_url", ""));
    const keyword = ref("");
    const source = ref(useLocal("manga.source", "guazi"));
    const format = ref(useLocal("manga.format", "cbz"));
    const groupSize = ref(useLocal("manga.pdf_group_size", 1));
    const output = ref(useLocal("manga.output_dir", joinPath(dataDir(), "output", "manga")));
    const comic = ref(null);
    const descExpanded = ref(false);
    const picked = ref({});
    const rangeStart = ref(1);
    const rangeEnd = ref(1);
    const searchResults = ref([]);
    const searchTotal = ref(0);
    const lastSearchSource = ref("");
    const lastSearchQuery = ref("");
    const busy = ref(false);
    const progress = ref(0);
    const stage = ref("等待解析");
    const logs = ref([]);
    const jobId = ref("");
    const resultText = ref("");
    const lastFolder = ref("");
    const sourceLabel = { guazi: "瓜子漫画", bzmg: "包子漫画" };
    const selectedChapters = computed(() => {
      if (!comic.value) return [];
      return comic.value.chapters.filter((c) => picked.value[c.index]);
    });
    const selectedCount = computed(() => selectedChapters.value.length);
    const formatHint = computed(() => format.value === "pdf" ? `PDF 可直接用浏览器或 PDF 阅读器打开；当前每 ${Math.max(1, Number(groupSize.value) || 1)} 话合并一个 PDF。` : "CBZ 是图片 ZIP 漫画包，可用漫画阅读器或解压软件打开；保留站点原图格式。");
    for (const [key, item] of Object.entries({
      "manga.last_url": url,
      "manga.source": source,
      "manga.format": format,
      "manga.pdf_group_size": groupSize,
      "manga.output_dir": output
    })) watch(item, (value) => saveLocal(key, value));
    function fail(error) {
      if (error && error.name === "JobCancelled") {
        stage.value = "已停止";
        return;
      }
      const message = String(error && error.message || error || "操作失败");
      stage.value = message;
      notifyError(message);
    }
    function resetState() {
      progress.value = 0;
      logs.value = [];
      resultText.value = "";
      lastFolder.value = "";
    }
    async function search() {
      const query = keyword.value.trim();
      if (busy.value || !query) return;
      busy.value = true;
      resetState();
      stage.value = "正在搜索…";
      searchResults.value = [];
      lastSearchSource.value = sourceLabel[source.value] || source.value;
      lastSearchQuery.value = query;
      searchTotal.value = 0;
      try {
        const result = await runJob("/api/plugin/manga-downloader/search", { query, source: source.value }, tick);
        searchResults.value = result.items || [];
        searchTotal.value = result.total || searchResults.value.length;
        stage.value = searchResults.value.length ? `找到 ${searchResults.value.length} 个结果，点击即可解析` : "没有找到结果";
      } catch (e) {
        fail(e);
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function tick(state) {
      jobId.value = state.id || jobId.value;
      progress.value = state.progress || 0;
      stage.value = state.stage || stage.value;
      logs.value = state.logs || [];
    }
    async function loadByUrl(target) {
      if (busy.value) return;
      const address = String(target || url.value || "").trim();
      if (!address) return;
      url.value = address;
      busy.value = true;
      resetState();
      stage.value = "正在解析作品和章节…";
      comic.value = null;
      try {
        const result = await runJob("/api/plugin/manga-downloader/detail", { url: address }, tick);
        comic.value = result;
        descExpanded.value = false;
        source.value = result.source || source.value;
        picked.value = {};
        rangeStart.value = 1;
        rangeEnd.value = 1;
        stage.value = `解析完成：共 ${result.chapter_count} 话，请选择章节`;
      } catch (e) {
        fail(e);
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function openSearchResult(item) {
      url.value = item.url;
      source.value = item.source || source.value;
      loadByUrl(item.url);
    }
    function setAll(value) {
      if (!comic.value) return;
      const next = {};
      if (value) for (const c of comic.value.chapters) next[c.index] = true;
      picked.value = next;
    }
    function selectRange() {
      if (!comic.value) return;
      const total = comic.value.chapter_count;
      let start = Math.max(1, Math.min(total, Number(rangeStart.value) || 1));
      let end = Math.max(1, Math.min(total, Number(rangeEnd.value) || start));
      if (start > end) [start, end] = [end, start];
      rangeStart.value = start;
      rangeEnd.value = end;
      const next = {};
      for (let index = start; index <= end; index += 1) next[index] = true;
      picked.value = next;
    }
    async function pickOutput() {
      const path = await window.pf.openDirectory({ title: "选择漫画输出目录", defaultPath: output.value });
      if (path) output.value = path;
    }
    function openOutput() {
      const target = lastFolder.value || output.value;
      if (target) window.pf.openPath(target);
    }
    async function startDownload() {
      if (busy.value || !comic.value || !selectedCount.value) return;
      busy.value = true;
      resetState();
      stage.value = `准备下载 ${selectedCount.value} 话…`;
      try {
        const result = await runJob("/api/plugin/manga-downloader/download", {
          source: comic.value.source,
          title: comic.value.title,
          author: comic.value.author,
          chapters: selectedChapters.value.map((c) => ({ index: c.index, title: c.title, url: c.url })),
          output_dir: output.value,
          format: format.value,
          group_size: Number(groupSize.value) || 1
        }, tick);
        lastFolder.value = result.folder || "";
        resultText.value = `已生成 ${result.files.length} 个文件，共 ${result.image_count} 张图片${result.skipped ? `，跳过 ${result.skipped} 个已有文件` : ""}`;
        stage.value = "全部完成";
      } catch (e) {
        fail(e);
      } finally {
        busy.value = false;
        jobId.value = "";
      }
    }
    function stop() {
      if (jobId.value) {
        stage.value = "正在停止…";
        cancelJob(jobId.value);
      }
    }
    return (_ctx, _cache) => {
      const _component_z_radio_button = resolveComponent("z-radio-button");
      const _component_z_radio_group = resolveComponent("z-radio-group");
      const _component_z_input = resolveComponent("z-input");
      const _component_z_button = resolveComponent("z-button");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      const _component_z_progress = resolveComponent("z-progress");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          createElementVNode("div", _hoisted_3, [
            _cache[16] || (_cache[16] = createElementVNode(
              "div",
              null,
              [
                createElementVNode("h3", null, "漫画下载"),
                createElementVNode("p", null, "支持瓜子漫画（guazimanhua.com）与包子漫画（cn.cnbzmg.com / baozimh.com）；可直接粘贴作品链接或章节链接。")
              ],
              -1
              /* CACHED */
            )),
            createElementVNode("div", _hoisted_4, [
              _cache[15] || (_cache[15] = createElementVNode(
                "span",
                { class: "muted small" },
                "搜索来源",
                -1
                /* CACHED */
              )),
              createVNode(_component_z_radio_group, {
                modelValue: source.value,
                "onUpdate:modelValue": _cache[0] || (_cache[0] = ($event) => source.value = $event)
              }, {
                default: withCtx(() => [
                  createVNode(_component_z_radio_button, { value: "guazi" }, {
                    default: withCtx(() => [..._cache[13] || (_cache[13] = [
                      createTextVNode(
                        "瓜子漫画",
                        -1
                        /* CACHED */
                      )
                    ])]),
                    _: 1
                    /* STABLE */
                  }),
                  createVNode(_component_z_radio_button, { value: "bzmg" }, {
                    default: withCtx(() => [..._cache[14] || (_cache[14] = [
                      createTextVNode(
                        "包子漫画",
                        -1
                        /* CACHED */
                      )
                    ])]),
                    _: 1
                    /* STABLE */
                  })
                ]),
                _: 1
                /* STABLE */
              }, 8, ["modelValue"])
            ])
          ]),
          createElementVNode("div", _hoisted_5, [
            createVNode(_component_z_input, {
              size: "small",
              modelValue: url.value,
              "onUpdate:modelValue": _cache[1] || (_cache[1] = ($event) => url.value = $event),
              class: "flex",
              disabled: busy.value,
              placeholder: "粘贴漫画主页或章节链接，例如 https://www.guazimanhua.com/comic.php?id=...",
              onKeyup: _cache[2] || (_cache[2] = withKeys(($event) => loadByUrl(), ["enter"]))
            }, null, 8, ["modelValue", "disabled"]),
            createVNode(_component_z_button, {
              type: "warning",
              size: "small",
              disabled: busy.value || !url.value.trim(),
              onClick: _cache[3] || (_cache[3] = ($event) => loadByUrl())
            }, {
              default: withCtx(() => [..._cache[17] || (_cache[17] = [
                createTextVNode(
                  "解析链接",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"])
          ]),
          createElementVNode("div", _hoisted_6, [
            createVNode(_component_z_input, {
              size: "small",
              modelValue: keyword.value,
              "onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => keyword.value = $event),
              class: "flex",
              disabled: busy.value,
              placeholder: "或输入漫画名 / 作者名搜索",
              onKeyup: withKeys(search, ["enter"])
            }, null, 8, ["modelValue", "disabled"]),
            createVNode(_component_z_button, {
              size: "small",
              disabled: busy.value || !keyword.value.trim(),
              onClick: search
            }, {
              default: withCtx(() => [..._cache[18] || (_cache[18] = [
                createTextVNode(
                  "搜索",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"])
          ]),
          lastSearchSource.value || searchResults.value.length ? (openBlock(), createElementBlock("div", _hoisted_7, [
            searchResults.value.length ? (openBlock(), createElementBlock(
              Fragment,
              { key: 0 },
              [
                createTextVNode(
                  " 搜索结果 · " + toDisplayString(lastSearchSource.value) + " · 显示 " + toDisplayString(searchResults.value.length) + " / " + toDisplayString(searchTotal.value) + " 个 ",
                  1
                  /* TEXT */
                ),
                searchTotal.value > searchResults.value.length ? (openBlock(), createElementBlock("span", _hoisted_8, "（仅显示第一页；可直接粘贴作品链接）")) : createCommentVNode("v-if", true)
              ],
              64
              /* STABLE_FRAGMENT */
            )) : (openBlock(), createElementBlock(
              Fragment,
              { key: 1 },
              [
                createTextVNode(
                  "没有找到「" + toDisplayString(lastSearchQuery.value) + "」相关的漫画，请换个关键词或直接粘贴作品链接。",
                  1
                  /* TEXT */
                )
              ],
              64
              /* STABLE_FRAGMENT */
            ))
          ])) : createCommentVNode("v-if", true),
          searchResults.value.length ? (openBlock(), createElementBlock("div", _hoisted_9, [
            (openBlock(true), createElementBlock(
              Fragment,
              null,
              renderList(searchResults.value, (item) => {
                return openBlock(), createElementBlock("button", {
                  key: item.url,
                  type: "button",
                  class: "search-result",
                  disabled: busy.value,
                  onClick: ($event) => openSearchResult(item)
                }, [
                  createElementVNode(
                    "span",
                    _hoisted_11,
                    toDisplayString(item.title),
                    1
                    /* TEXT */
                  ),
                  createElementVNode("span", _hoisted_12, [
                    createTextVNode(
                      toDisplayString(item.author || "作者未知") + " ",
                      1
                      /* TEXT */
                    ),
                    item.tags && item.tags.length ? (openBlock(), createElementBlock(
                      Fragment,
                      { key: 0 },
                      [
                        createTextVNode(
                          " · " + toDisplayString(item.tags.join(" / ")),
                          1
                          /* TEXT */
                        )
                      ],
                      64
                      /* STABLE_FRAGMENT */
                    )) : createCommentVNode("v-if", true),
                    item.status ? (openBlock(), createElementBlock(
                      Fragment,
                      { key: 1 },
                      [
                        createTextVNode(
                          " · " + toDisplayString(item.status),
                          1
                          /* TEXT */
                        )
                      ],
                      64
                      /* STABLE_FRAGMENT */
                    )) : createCommentVNode("v-if", true),
                    item.score ? (openBlock(), createElementBlock(
                      Fragment,
                      { key: 2 },
                      [
                        createTextVNode(
                          " · " + toDisplayString(item.score) + " 分",
                          1
                          /* TEXT */
                        )
                      ],
                      64
                      /* STABLE_FRAGMENT */
                    )) : createCommentVNode("v-if", true)
                  ]),
                  createElementVNode(
                    "span",
                    _hoisted_13,
                    toDisplayString(item.source_name),
                    1
                    /* TEXT */
                  )
                ], 8, _hoisted_10);
              }),
              128
              /* KEYED_FRAGMENT */
            ))
          ])) : createCommentVNode("v-if", true)
        ]),
        createElementVNode("div", _hoisted_14, [
          createElementVNode("div", _hoisted_15, [
            createElementVNode("div", _hoisted_16, [
              _cache[24] || (_cache[24] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "作品与章节"),
                    createElementVNode("p", null, "解析后选择要下载的章节")
                  ])
                ],
                -1
                /* CACHED */
              )),
              !comic.value ? (openBlock(), createElementBlock("div", _hoisted_17, "尚未解析。粘贴链接后点「解析链接」，或先搜索作品。")) : (openBlock(), createElementBlock(
                Fragment,
                { key: 1 },
                [
                  createElementVNode("div", _hoisted_18, [
                    comic.value.cover ? (openBlock(), createElementBlock("img", {
                      key: 0,
                      class: "comic-cover",
                      src: comic.value.cover,
                      alt: "",
                      referrerpolicy: "no-referrer"
                    }, null, 8, _hoisted_19)) : createCommentVNode("v-if", true),
                    createElementVNode("div", _hoisted_20, [
                      createElementVNode(
                        "div",
                        _hoisted_21,
                        "《" + toDisplayString(comic.value.title) + "》",
                        1
                        /* TEXT */
                      ),
                      createElementVNode("div", _hoisted_22, [
                        createTextVNode(
                          toDisplayString(comic.value.author || "作者未知") + " · " + toDisplayString(comic.value.source_name) + " ",
                          1
                          /* TEXT */
                        ),
                        comic.value.status ? (openBlock(), createElementBlock(
                          Fragment,
                          { key: 0 },
                          [
                            createTextVNode(
                              " · " + toDisplayString(comic.value.status),
                              1
                              /* TEXT */
                            )
                          ],
                          64
                          /* STABLE_FRAGMENT */
                        )) : createCommentVNode("v-if", true),
                        createTextVNode(
                          " · 共 " + toDisplayString(comic.value.chapter_count) + " 话 ",
                          1
                          /* TEXT */
                        )
                      ]),
                      comic.value.tags && comic.value.tags.length ? (openBlock(), createElementBlock(
                        "div",
                        _hoisted_23,
                        toDisplayString(comic.value.tags.join(" / ")),
                        1
                        /* TEXT */
                      )) : createCommentVNode("v-if", true),
                      comic.value.description ? (openBlock(), createElementBlock(
                        "div",
                        {
                          key: 1,
                          class: normalizeClass(["desc-wrap", { "is-clamped": comic.value.description.length > 110 && !descExpanded.value }])
                        },
                        [
                          createElementVNode(
                            "div",
                            {
                              class: normalizeClass(["desc", { open: descExpanded.value }])
                            },
                            toDisplayString(comic.value.description),
                            3
                            /* TEXT, CLASS */
                          ),
                          comic.value.description.length > 110 ? (openBlock(), createBlock(_component_z_button, {
                            key: 0,
                            size: "small",
                            class: "desc-toggle",
                            onClick: _cache[5] || (_cache[5] = ($event) => descExpanded.value = !descExpanded.value)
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
                      )) : createCommentVNode("v-if", true)
                    ])
                  ]),
                  createElementVNode("div", _hoisted_24, [
                    createElementVNode(
                      "span",
                      _hoisted_25,
                      "已选 " + toDisplayString(selectedCount.value) + " 话 / 共 " + toDisplayString(comic.value.chapter_count) + " 话",
                      1
                      /* TEXT */
                    ),
                    createElementVNode("span", _hoisted_26, [
                      createVNode(_component_z_button, {
                        size: "small",
                        disabled: busy.value,
                        onClick: _cache[6] || (_cache[6] = ($event) => setAll(true))
                      }, {
                        default: withCtx(() => [..._cache[19] || (_cache[19] = [
                          createTextVNode(
                            "全选",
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
                        onClick: _cache[7] || (_cache[7] = ($event) => setAll(false))
                      }, {
                        default: withCtx(() => [..._cache[20] || (_cache[20] = [
                          createTextVNode(
                            "全不选",
                            -1
                            /* CACHED */
                          )
                        ])]),
                        _: 1
                        /* STABLE */
                      }, 8, ["disabled"])
                    ])
                  ]),
                  createElementVNode("div", _hoisted_27, [
                    _cache[22] || (_cache[22] = createElementVNode(
                      "span",
                      { class: "muted small" },
                      "按范围选择",
                      -1
                      /* CACHED */
                    )),
                    createVNode(_component_z_input, {
                      size: "small",
                      type: "number",
                      modelValue: rangeStart.value,
                      "onUpdate:modelValue": _cache[8] || (_cache[8] = ($event) => rangeStart.value = $event),
                      class: "range-input",
                      disabled: busy.value
                    }, null, 8, ["modelValue", "disabled"]),
                    _cache[23] || (_cache[23] = createElementVNode(
                      "span",
                      { class: "muted small" },
                      "到",
                      -1
                      /* CACHED */
                    )),
                    createVNode(_component_z_input, {
                      size: "small",
                      type: "number",
                      modelValue: rangeEnd.value,
                      "onUpdate:modelValue": _cache[9] || (_cache[9] = ($event) => rangeEnd.value = $event),
                      class: "range-input",
                      disabled: busy.value
                    }, null, 8, ["modelValue", "disabled"]),
                    createVNode(_component_z_button, {
                      size: "small",
                      disabled: busy.value,
                      onClick: selectRange
                    }, {
                      default: withCtx(() => [..._cache[21] || (_cache[21] = [
                        createTextVNode(
                          "应用范围",
                          -1
                          /* CACHED */
                        )
                      ])]),
                      _: 1
                      /* STABLE */
                    }, 8, ["disabled"])
                  ]),
                  createVNode(_component_z_scrollbar, {
                    fixed: false,
                    class: "chapters-scroll"
                  }, {
                    default: withCtx(() => [
                      createElementVNode("div", _hoisted_28, [
                        (openBlock(true), createElementBlock(
                          Fragment,
                          null,
                          renderList(comic.value.chapters, (c) => {
                            return openBlock(), createElementBlock("label", {
                              key: c.index,
                              class: "chapter-row"
                            }, [
                              withDirectives(createElementVNode("input", {
                                type: "checkbox",
                                class: "chk",
                                "onUpdate:modelValue": ($event) => picked.value[c.index] = $event,
                                disabled: busy.value
                              }, null, 8, _hoisted_29), [
                                [vModelCheckbox, picked.value[c.index]]
                              ]),
                              createElementVNode(
                                "span",
                                _hoisted_30,
                                toDisplayString(String(c.index).padStart(3, "0")),
                                1
                                /* TEXT */
                              ),
                              createElementVNode(
                                "span",
                                _hoisted_31,
                                toDisplayString(c.title),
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
            createElementVNode("div", _hoisted_32, [
              _cache[31] || (_cache[31] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "下载设置"),
                    createElementVNode("p", null, "文件名：漫画名 起-止话（单话为 漫画名 N话）；PDF 可合并多话，已有文件自动跳过")
                  ])
                ],
                -1
                /* CACHED */
              )),
              createElementVNode("div", _hoisted_33, [
                _cache[26] || (_cache[26] = createElementVNode(
                  "span",
                  null,
                  "输出目录",
                  -1
                  /* CACHED */
                )),
                createElementVNode("div", _hoisted_34, [
                  createVNode(_component_z_input, {
                    size: "small",
                    modelValue: output.value,
                    "onUpdate:modelValue": _cache[10] || (_cache[10] = ($event) => output.value = $event),
                    class: "flex",
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  createVNode(_component_z_button, {
                    size: "small",
                    disabled: busy.value,
                    onClick: pickOutput
                  }, {
                    default: withCtx(() => [..._cache[25] || (_cache[25] = [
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
              createElementVNode("div", _hoisted_35, [
                _cache[29] || (_cache[29] = createElementVNode(
                  "span",
                  null,
                  "输出格式",
                  -1
                  /* CACHED */
                )),
                createVNode(_component_z_radio_group, {
                  modelValue: format.value,
                  "onUpdate:modelValue": _cache[11] || (_cache[11] = ($event) => format.value = $event),
                  disabled: busy.value
                }, {
                  default: withCtx(() => [
                    createVNode(_component_z_radio_button, { value: "cbz" }, {
                      default: withCtx(() => [..._cache[27] || (_cache[27] = [
                        createTextVNode(
                          "CBZ 漫画包",
                          -1
                          /* CACHED */
                        )
                      ])]),
                      _: 1
                      /* STABLE */
                    }),
                    createVNode(_component_z_radio_button, { value: "pdf" }, {
                      default: withCtx(() => [..._cache[28] || (_cache[28] = [
                        createTextVNode(
                          "PDF",
                          -1
                          /* CACHED */
                        )
                      ])]),
                      _: 1
                      /* STABLE */
                    })
                  ]),
                  _: 1
                  /* STABLE */
                }, 8, ["modelValue", "disabled"]),
                createElementVNode(
                  "span",
                  _hoisted_36,
                  toDisplayString(formatHint.value),
                  1
                  /* TEXT */
                )
              ]),
              format.value === "pdf" ? (openBlock(), createElementBlock("div", _hoisted_37, [
                createElementVNode("div", _hoisted_38, [
                  createVNode(_component_z_input, {
                    size: "small",
                    type: "number",
                    modelValue: groupSize.value,
                    "onUpdate:modelValue": _cache[12] || (_cache[12] = ($event) => groupSize.value = $event),
                    class: "group-input",
                    min: 1,
                    max: 50,
                    disabled: busy.value
                  }, null, 8, ["modelValue", "disabled"]),
                  _cache[30] || (_cache[30] = createElementVNode(
                    "span",
                    { class: "muted small" },
                    "话 / PDF（1 = 每话单独一个；最多 50）",
                    -1
                    /* CACHED */
                  ))
                ])
              ])) : createCommentVNode("v-if", true)
            ])
          ]),
          createElementVNode("div", _hoisted_39, [
            createElementVNode("div", _hoisted_40, [
              _cache[35] || (_cache[35] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "下载任务"),
                    createElementVNode("p", null, "抓取章节图片并生成文件")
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
                _hoisted_41,
                toDisplayString(stage.value),
                1
                /* TEXT */
              ),
              createElementVNode("div", _hoisted_42, [
                !busy.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 0,
                  type: "warning",
                  size: "small",
                  disabled: !comic.value || !selectedCount.value,
                  onClick: startDownload
                }, {
                  default: withCtx(() => [..._cache[32] || (_cache[32] = [
                    createTextVNode(
                      "开始下载",
                      -1
                      /* CACHED */
                    )
                  ])]),
                  _: 1
                  /* STABLE */
                }, 8, ["disabled"])) : createCommentVNode("v-if", true),
                busy.value ? (openBlock(), createBlock(_component_z_button, {
                  key: 1,
                  type: "danger",
                  size: "small",
                  onClick: stop
                }, {
                  default: withCtx(() => [..._cache[33] || (_cache[33] = [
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
                  default: withCtx(() => [..._cache[34] || (_cache[34] = [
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
              resultText.value ? (openBlock(), createElementBlock(
                "div",
                _hoisted_43,
                toDisplayString(resultText.value),
                1
                /* TEXT */
              )) : createCommentVNode("v-if", true),
              _cache[36] || (_cache[36] = createElementVNode(
                "div",
                { class: "muted small legal-note" },
                "请仅下载你有权保存的漫画，支持原作者与正版平台。",
                -1
                /* CACHED */
              ))
            ]),
            createElementVNode("div", _hoisted_44, [
              _cache[37] || (_cache[37] = createElementVNode(
                "div",
                { class: "card-head" },
                [
                  createElementVNode("div", null, [
                    createElementVNode("h3", null, "日志"),
                    createElementVNode("p", null, "搜索、解析与下载过程")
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
                    _hoisted_45,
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
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-dfb73bad"]]);
export {
  Page as default
};
