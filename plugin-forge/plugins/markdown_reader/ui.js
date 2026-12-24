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
N$1["createBlock"];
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
const normalizeStyle = N$1["normalizeStyle"];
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
N$1["watch"];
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
const _hoisted_2 = { class: "card toolbar" };
const _hoisted_3 = ["title"];
const _hoisted_4 = {
  key: 0,
  class: "notice error"
};
const _hoisted_5 = { class: "md-layout" };
const _hoisted_6 = { class: "card outline" };
const _hoisted_7 = { class: "outline-body" };
const _hoisted_8 = {
  key: 0,
  class: "muted small"
};
const _hoisted_9 = {
  key: 1,
  class: "muted small"
};
const _hoisted_10 = ["onClick"];
const _hoisted_11 = { class: "viewer-body" };
const _hoisted_12 = {
  key: 0,
  class: "empty-hint"
};
const _hoisted_13 = {
  key: 1,
  class: "source-view"
};
const _hoisted_14 = ["innerHTML"];
const _hoisted_15 = {
  key: 3,
  class: "viewer-stats"
};
const _sfc_main = {
  __name: "MarkdownPage",
  setup(__props) {
    const doc = ref(null);
    const error = ref("");
    const sourceMode = ref(false);
    const fontPt = ref(useLocal("markdown.font", 15));
    async function load(path) {
      if (!path) return;
      error.value = "";
      try {
        doc.value = await api("/api/markdown/load", { method: "POST", body: { path } });
        saveLocal("markdown.last_file", path);
      } catch (e) {
        error.value = e.message;
        notifyError(e.message);
      }
    }
    async function openFile() {
      const paths = await window.pf.openFile({
        title: "打开 Markdown 文件",
        filters: [{ name: "Markdown", extensions: ["md", "markdown", "txt"] }]
      });
      if (paths.length) await load(paths[0]);
    }
    function reload() {
      if (doc.value?.path) load(doc.value.path);
    }
    function scrollTo(h) {
      if (!h.id) return;
      const el = document.getElementById(h.id);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    function onContentClick(event) {
      const link = event.target.closest("a");
      if (!link) return;
      const href = link.getAttribute("href") || "";
      event.preventDefault();
      if (href.startsWith("#")) scrollTo({ id: href.slice(1) });
      else if (/^https?:/i.test(href)) window.pf.openExternal(href);
    }
    onMounted(() => {
      const last = useLocal("markdown.last_file", "");
      if (last) load(last);
    });
    return (_ctx, _cache) => {
      const _component_z_button = resolveComponent("z-button");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          createVNode(_component_z_button, {
            type: "warning",
            size: "small",
            onClick: openFile
          }, {
            default: withCtx(() => [..._cache[3] || (_cache[3] = [
              createTextVNode(
                "打开 Markdown",
                -1
                /* CACHED */
              )
            ])]),
            _: 1
            /* STABLE */
          }),
          createVNode(_component_z_button, {
            size: "small",
            onClick: reload
          }, {
            default: withCtx(() => [..._cache[4] || (_cache[4] = [
              createTextVNode(
                "重新加载",
                -1
                /* CACHED */
              )
            ])]),
            _: 1
            /* STABLE */
          }),
          createElementVNode("div", {
            class: "path-line",
            title: doc.value?.path || ""
          }, toDisplayString(doc.value?.path || "尚未打开文件 · 支持 .md / .markdown / .txt"), 9, _hoisted_3),
          createVNode(_component_z_button, {
            size: "small",
            onClick: _cache[0] || (_cache[0] = ($event) => fontPt.value = Math.max(12, fontPt.value - 1))
          }, {
            default: withCtx(() => [..._cache[5] || (_cache[5] = [
              createTextVNode(
                "A−",
                -1
                /* CACHED */
              )
            ])]),
            _: 1
            /* STABLE */
          }),
          createVNode(_component_z_button, {
            size: "small",
            onClick: _cache[1] || (_cache[1] = ($event) => fontPt.value = Math.min(28, fontPt.value + 1))
          }, {
            default: withCtx(() => [..._cache[6] || (_cache[6] = [
              createTextVNode(
                "A+",
                -1
                /* CACHED */
              )
            ])]),
            _: 1
            /* STABLE */
          }),
          createVNode(_component_z_button, {
            size: "small",
            onClick: _cache[2] || (_cache[2] = ($event) => sourceMode.value = !sourceMode.value)
          }, {
            default: withCtx(() => [
              createTextVNode(
                toDisplayString(sourceMode.value ? "阅读" : "源码"),
                1
                /* TEXT */
              )
            ]),
            _: 1
            /* STABLE */
          })
        ]),
        error.value ? (openBlock(), createElementBlock(
          "div",
          _hoisted_4,
          toDisplayString(error.value),
          1
          /* TEXT */
        )) : createCommentVNode("v-if", true),
        createElementVNode("div", _hoisted_5, [
          createElementVNode("aside", _hoisted_6, [
            createVNode(_component_z_scrollbar, {
              fixed: false,
              class: "outline-scroll"
            }, {
              default: withCtx(() => [
                createElementVNode("div", _hoisted_7, [
                  _cache[7] || (_cache[7] = createElementVNode(
                    "div",
                    { class: "card-title" },
                    "目录",
                    -1
                    /* CACHED */
                  )),
                  !doc.value ? (openBlock(), createElementBlock("div", _hoisted_8, "打开文件后显示标题")) : !doc.value.headings.length ? (openBlock(), createElementBlock("div", _hoisted_9, "无标题")) : createCommentVNode("v-if", true),
                  (openBlock(true), createElementBlock(
                    Fragment,
                    null,
                    renderList(doc.value?.headings || [], (h, i) => {
                      return openBlock(), createElementBlock("button", {
                        key: i,
                        class: "outline-item",
                        style: normalizeStyle({ paddingLeft: `${10 + (h.level - 1) * 12}px` }),
                        onClick: ($event) => scrollTo(h)
                      }, toDisplayString(h.title), 13, _hoisted_10);
                    }),
                    128
                    /* KEYED_FRAGMENT */
                  ))
                ])
              ]),
              _: 1
              /* STABLE */
            })
          ]),
          createElementVNode(
            "section",
            {
              class: "card viewer",
              style: normalizeStyle({ fontSize: fontPt.value + "px" })
            },
            [
              createVNode(_component_z_scrollbar, {
                fixed: false,
                class: "viewer-scroll"
              }, {
                default: withCtx(() => [
                  createElementVNode("div", _hoisted_11, [
                    !doc.value ? (openBlock(), createElementBlock("div", _hoisted_12, "打开一份 Markdown 文档开始阅读")) : sourceMode.value ? (openBlock(), createElementBlock(
                      "pre",
                      _hoisted_13,
                      toDisplayString(doc.value.text),
                      1
                      /* TEXT */
                    )) : (openBlock(), createElementBlock("div", {
                      key: 2,
                      class: "md-content",
                      innerHTML: doc.value.html,
                      onClick: onContentClick
                    }, null, 8, _hoisted_14)),
                    doc.value ? (openBlock(), createElementBlock(
                      "div",
                      _hoisted_15,
                      toDisplayString(doc.value.chars) + " 字 · " + toDisplayString(doc.value.headings.length) + " 个标题 · " + toDisplayString(doc.value.encoding),
                      1
                      /* TEXT */
                    )) : createCommentVNode("v-if", true)
                  ])
                ]),
                _: 1
                /* STABLE */
              })
            ],
            4
            /* STYLE */
          )
        ])
      ]);
    };
  }
};
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-06b39118"]]);
export {
  Page as default
};
