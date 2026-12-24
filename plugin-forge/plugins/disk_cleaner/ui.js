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
const reactive = N$1["reactive"];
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
function fmtSize(value) {
  let size = Number(value || 0);
  if (size <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${Math.round(size)} B` : `${size.toFixed(2)} ${units[unit]}`;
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
const _hoisted_3 = { class: "card-head" };
const _hoisted_4 = { class: "row" };
const _hoisted_5 = { class: "space-line" };
const _hoisted_6 = { class: "muted" };
const _hoisted_7 = { class: "muted small" };
const _hoisted_8 = {
  key: 0,
  class: "scan-line"
};
const _hoisted_9 = { class: "card table-card" };
const _hoisted_10 = {
  key: 0,
  class: "scan-loading"
};
const _hoisted_11 = {
  key: 1,
  class: "table-wrap"
};
const _hoisted_12 = ["title"];
const _hoisted_13 = {
  key: 2,
  class: "table-foot"
};
const _hoisted_14 = { class: "card log-card" };
const _hoisted_15 = { class: "log" };
const _hoisted_16 = { class: "confirm-list" };
const _hoisted_17 = { class: "row confirm-actions" };
const _sfc_main = {
  __name: "DiskCleanerPage",
  setup(__props) {
    const disk = ref({ free: 0, total: 0, used: 0 });
    const items = ref([]);
    const checked = reactive({});
    const loaded = ref(false);
    const busy = ref("");
    const progress = ref(0);
    const stage = ref("");
    const logs = ref([]);
    const jobId = ref("");
    const showConfirm = ref(false);
    const selectedKeys = computed(() => items.value.filter((i) => i.exists && checked[i.key]).map((i) => i.key));
    const selectedSize = computed(() => items.value.filter((i) => i.exists && checked[i.key]).reduce((a, i) => a + (i.size || 0), 0));
    const selectedItems = computed(() => items.value.filter((i) => i.exists && checked[i.key]));
    async function refreshDisk() {
      try {
        disk.value = await api("/api/disk/state");
      } catch (_) {
      }
    }
    async function scan() {
      if (busy.value) return;
      busy.value = "scan";
      progress.value = 0;
      stage.value = "正在扫描 C 盘清理项…";
      logs.value = ["开始扫描 C 盘清理项…"];
      try {
        const result = await runJob("/api/disk/scan", {}, (s) => {
          jobId.value = s.id;
          progress.value = s.progress;
          stage.value = s.stage;
          logs.value = s.logs;
        });
        items.value = result.items;
        loaded.value = true;
        for (const item of items.value) checked[item.key] = !!item.exists && !!item.default_checked && !item.advanced;
        logs.value = [...logs.value, `扫描完成：${items.value.filter((i) => i.exists).length} 个类别有可清理内容`];
        await refreshDisk();
      } catch (e) {
        logs.value = [...logs.value, "错误：" + e.message];
        loaded.value = true;
        if (e.message !== "已停止") notifyError(e.message);
      } finally {
        busy.value = "";
        jobId.value = "";
      }
    }
    async function clean() {
      showConfirm.value = false;
      if (busy.value) return;
      busy.value = "clean";
      progress.value = 0;
      stage.value = "正在清理…";
      logs.value = ["开始清理 " + selectedKeys.value.length + " 项"];
      try {
        const result = await runJob("/api/disk/clean", { keys: selectedKeys.value }, (s) => {
          jobId.value = s.id;
          progress.value = s.progress;
          stage.value = s.stage;
          logs.value = s.logs;
        });
        logs.value = [...logs.value, `清理完成：释放 ${fmtSize(result.freed)}，删除 ${result.deleted} 个文件，跳过 ${result.skipped} 个`];
        await refreshDisk();
        busy.value = "";
        await scan();
      } catch (e) {
        logs.value = [...logs.value, e.message === "已停止" ? "清理已停止，已删除的文件不会恢复。" : "错误：" + e.message];
        if (e.message !== "已停止") notifyError(e.message);
        busy.value = "";
      } finally {
        jobId.value = "";
      }
    }
    function cancel() {
      cancelJob(jobId.value);
      stage.value = "正在停止…";
    }
    function selectSafe() {
      for (const item of items.value) checked[item.key] = !!item.exists && !item.advanced;
    }
    function selectNone() {
      for (const item of items.value) checked[item.key] = false;
    }
    onMounted(() => {
      refreshDisk();
      scan();
    });
    return (_ctx, _cache) => {
      const _component_z_button = resolveComponent("z-button");
      const _component_z_progress = resolveComponent("z-progress");
      const _component_z_checkbox = resolveComponent("z-checkbox");
      const _component_z_table_column = resolveComponent("z-table-column");
      const _component_z_table = resolveComponent("z-table");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      const _component_z_modal = resolveComponent("z-modal");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          createElementVNode("div", _hoisted_3, [
            _cache[6] || (_cache[6] = createElementVNode(
              "div",
              null,
              [
                createElementVNode("h3", null, "C 盘空间"),
                createElementVNode("p", null, "只清理白名单内的缓存和临时文件，不触碰用户文档")
              ],
              -1
              /* CACHED */
            )),
            createElementVNode("div", _hoisted_4, [
              createVNode(_component_z_button, {
                type: "warning",
                size: "small",
                disabled: !!busy.value,
                onClick: scan
              }, {
                default: withCtx(() => [..._cache[3] || (_cache[3] = [
                  createTextVNode(
                    "重新扫描",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              }, 8, ["disabled"]),
              busy.value ? (openBlock(), createBlock(_component_z_button, {
                key: 0,
                type: "danger",
                size: "small",
                onClick: cancel
              }, {
                default: withCtx(() => [..._cache[4] || (_cache[4] = [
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
                type: "danger",
                size: "small",
                disabled: !!busy.value || !loaded.value || !selectedKeys.value.length,
                onClick: _cache[0] || (_cache[0] = ($event) => showConfirm.value = true)
              }, {
                default: withCtx(() => [..._cache[5] || (_cache[5] = [
                  createTextVNode(
                    "清理选中",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              }, 8, ["disabled"])
            ])
          ]),
          createElementVNode("div", _hoisted_5, [
            createElementVNode(
              "strong",
              null,
              "C: 可用 " + toDisplayString(unref(fmtSize)(disk.value.free)),
              1
              /* TEXT */
            ),
            createElementVNode("span", _hoisted_6, [
              createTextVNode(
                "共 " + toDisplayString(unref(fmtSize)(disk.value.total)) + "，已用 " + toDisplayString(unref(fmtSize)(disk.value.used)),
                1
                /* TEXT */
              ),
              disk.value.total ? (openBlock(), createElementBlock(
                Fragment,
                { key: 0 },
                [
                  createTextVNode(
                    "（" + toDisplayString((disk.value.used / disk.value.total * 100).toFixed(1)) + "%）",
                    1
                    /* TEXT */
                  )
                ],
                64
                /* STABLE_FRAGMENT */
              )) : createCommentVNode("v-if", true)
            ])
          ]),
          createVNode(_component_z_progress, {
            percent: disk.value.total ? Math.round(disk.value.used / disk.value.total * 100) : 0,
            size: 12
          }, null, 8, ["percent"]),
          createElementVNode(
            "div",
            _hoisted_7,
            "已选 " + toDisplayString(selectedKeys.value.length) + " 项，约 " + toDisplayString(unref(fmtSize)(selectedSize.value)),
            1
            /* TEXT */
          ),
          busy.value ? (openBlock(), createElementBlock("div", _hoisted_8, [
            createVNode(_component_z_progress, {
              percent: progress.value,
              size: 8
            }, null, 8, ["percent"]),
            createElementVNode(
              "span",
              null,
              toDisplayString(stage.value),
              1
              /* TEXT */
            )
          ])) : createCommentVNode("v-if", true)
        ]),
        createElementVNode("div", _hoisted_9, [
          _cache[11] || (_cache[11] = createElementVNode(
            "div",
            { class: "card-head" },
            [
              createElementVNode("div", null, [
                createElementVNode("h3", null, "清理项目"),
                createElementVNode("p", null, "勾选要清理的类别；⚠ 高级项默认不勾选")
              ])
            ],
            -1
            /* CACHED */
          )),
          !loaded.value ? (openBlock(), createElementBlock("div", _hoisted_10, [..._cache[7] || (_cache[7] = [
            createElementVNode(
              "span",
              { class: "spinner" },
              null,
              -1
              /* CACHED */
            ),
            createElementVNode(
              "span",
              null,
              "正在扫描 C 盘清理项…",
              -1
              /* CACHED */
            )
          ])])) : (openBlock(), createElementBlock("div", _hoisted_11, [
            createVNode(_component_z_scrollbar, {
              fixed: false,
              class: "clean-table-scroll"
            }, {
              default: withCtx(() => [
                createVNode(_component_z_table, {
                  data: items.value,
                  class: "clean-table"
                }, {
                  default: withCtx(() => [
                    createVNode(_component_z_table_column, {
                      width: 74,
                      align: "left"
                    }, {
                      default: withCtx(({ row }) => [
                        createVNode(_component_z_checkbox, {
                          disabled: !row.exists || !!busy.value,
                          modelValue: checked[row.key],
                          "onUpdate:modelValue": ($event) => checked[row.key] = $event,
                          size: "mini"
                        }, null, 8, ["disabled", "modelValue", "onUpdate:modelValue"])
                      ]),
                      _: 1
                      /* STABLE */
                    }),
                    createVNode(_component_z_table_column, {
                      prop: "name",
                      label: "类别",
                      width: 160,
                      align: "left"
                    }, {
                      default: withCtx(({ row }) => [
                        createElementVNode("span", {
                          title: (row.paths || []).join("\n"),
                          class: normalizeClass({ "cell-disabled": !row.exists, "cell-advanced": row.advanced })
                        }, toDisplayString(row.advanced ? "⚠ " : "") + toDisplayString(row.name), 11, _hoisted_12)
                      ]),
                      _: 1
                      /* STABLE */
                    }),
                    createVNode(_component_z_table_column, {
                      prop: "size",
                      label: "大小",
                      width: 108,
                      align: "right"
                    }, {
                      default: withCtx(({ row }) => [
                        createElementVNode(
                          "span",
                          {
                            class: normalizeClass({ "cell-disabled": !row.exists, "cell-advanced": row.advanced })
                          },
                          toDisplayString(row.exists ? unref(fmtSize)(row.size) : "未检测到"),
                          3
                          /* TEXT, CLASS */
                        )
                      ]),
                      _: 1
                      /* STABLE */
                    }),
                    createVNode(_component_z_table_column, {
                      prop: "files",
                      label: "文件数",
                      width: 86,
                      align: "right"
                    }, {
                      default: withCtx(({ row }) => [
                        createElementVNode(
                          "span",
                          {
                            class: normalizeClass({ "cell-disabled": !row.exists, "cell-advanced": row.advanced })
                          },
                          toDisplayString(row.exists ? row.files : "—"),
                          3
                          /* TEXT, CLASS */
                        )
                      ]),
                      _: 1
                      /* STABLE */
                    }),
                    createVNode(_component_z_table_column, {
                      prop: "description",
                      label: "说明",
                      align: "left"
                    }, {
                      default: withCtx(({ row }) => [
                        createElementVNode(
                          "span",
                          {
                            class: normalizeClass({ "cell-disabled": !row.exists, "cell-advanced": row.advanced })
                          },
                          toDisplayString(row.description),
                          3
                          /* TEXT, CLASS */
                        )
                      ]),
                      _: 1
                      /* STABLE */
                    })
                  ]),
                  _: 1
                  /* STABLE */
                }, 8, ["data"])
              ]),
              _: 1
              /* STABLE */
            })
          ])),
          loaded.value ? (openBlock(), createElementBlock("div", _hoisted_13, [
            createVNode(_component_z_button, {
              size: "small",
              disabled: !!busy.value || !loaded.value,
              onClick: selectSafe
            }, {
              default: withCtx(() => [..._cache[8] || (_cache[8] = [
                createTextVNode(
                  "全选安全项",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"]),
            createVNode(_component_z_button, {
              size: "small",
              disabled: !!busy.value || !loaded.value,
              onClick: selectNone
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
            }, 8, ["disabled"]),
            _cache[10] || (_cache[10] = createElementVNode(
              "span",
              { class: "muted small" },
              "删除为直接删除，不经过回收站；清理前请关闭浏览器 / QQ / WPS / Steam。",
              -1
              /* CACHED */
            ))
          ])) : createCommentVNode("v-if", true)
        ]),
        createElementVNode("div", _hoisted_14, [
          _cache[12] || (_cache[12] = createElementVNode(
            "div",
            { class: "card-head" },
            [
              createElementVNode("div", null, [
                createElementVNode("h3", null, "日志"),
                createElementVNode("p", null, "扫描与清理记录")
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
                _hoisted_15,
                toDisplayString(logs.value.join("\n") || "运行日志会显示在这里…"),
                1
                /* TEXT */
              )
            ]),
            _: 1
            /* STABLE */
          })
        ]),
        createVNode(_component_z_modal, {
          modelValue: showConfirm.value,
          "onUpdate:modelValue": _cache[2] || (_cache[2] = ($event) => showConfirm.value = $event),
          title: "确认清理",
          width: 640
        }, {
          footer: withCtx(() => [
            createElementVNode("div", _hoisted_17, [
              createVNode(_component_z_button, {
                size: "small",
                onClick: _cache[1] || (_cache[1] = ($event) => showConfirm.value = false)
              }, {
                default: withCtx(() => [..._cache[16] || (_cache[16] = [
                  createTextVNode(
                    "取消",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              }),
              createVNode(_component_z_button, {
                type: "danger",
                size: "small",
                onClick: clean
              }, {
                default: withCtx(() => [..._cache[17] || (_cache[17] = [
                  createTextVNode(
                    "确认清理",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              })
            ])
          ]),
          default: withCtx(() => [
            createElementVNode("p", null, [
              _cache[13] || (_cache[13] = createTextVNode(
                "将永久删除 ",
                -1
                /* CACHED */
              )),
              createElementVNode(
                "b",
                null,
                toDisplayString(selectedKeys.value.length),
                1
                /* TEXT */
              ),
              _cache[14] || (_cache[14] = createTextVNode(
                " 个类别，约 ",
                -1
                /* CACHED */
              )),
              createElementVNode(
                "b",
                null,
                toDisplayString(unref(fmtSize)(selectedSize.value)),
                1
                /* TEXT */
              ),
              _cache[15] || (_cache[15] = createTextVNode(
                "，无法恢复。",
                -1
                /* CACHED */
              ))
            ]),
            _cache[18] || (_cache[18] = createElementVNode(
              "p",
              { class: "muted small" },
              "清理前请关闭浏览器、QQ、WPS、Steam 等程序，否则被占用的文件会跳过。",
              -1
              /* CACHED */
            )),
            createVNode(_component_z_scrollbar, {
              fixed: false,
              class: "confirm-list-scroll"
            }, {
              default: withCtx(() => [
                createElementVNode("div", _hoisted_16, [
                  (openBlock(true), createElementBlock(
                    Fragment,
                    null,
                    renderList(selectedItems.value, (item) => {
                      return openBlock(), createElementBlock(
                        "div",
                        {
                          key: item.key
                        },
                        "· " + toDisplayString(item.name) + "：" + toDisplayString(unref(fmtSize)(item.size)) + "（" + toDisplayString(item.files) + " 个文件）",
                        1
                        /* TEXT */
                      );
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
          _: 1
          /* STABLE */
        }, 8, ["modelValue"])
      ]);
    };
  }
};
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-cbcd7179"]]);
export {
  Page as default
};
