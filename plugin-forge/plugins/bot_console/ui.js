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
const normalizeClass = N$1["normalizeClass"];
N$1["normalizeProps"];
N$1["normalizeStyle"];
const onActivated = N$1["onActivated"];
N$1["onBeforeMount"];
N$1["onBeforeUnmount"];
N$1["onBeforeUpdate"];
const onDeactivated = N$1["onDeactivated"];
N$1["onErrorCaptured"];
const onMounted = N$1["onMounted"];
N$1["onRenderTracked"];
N$1["onRenderTriggered"];
N$1["onScopeDispose"];
N$1["onServerPrefetch"];
const onUnmounted = N$1["onUnmounted"];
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
const vModelSelect = N$1["vModelSelect"];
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
const withDirectives = N$1["withDirectives"];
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
async function runJob(path, body, onTick) {
  const { job } = await api(path, { method: "POST", body });
  for (let i = 0; i < 1e5; i += 1) {
    const state = await api(`/api/job/${job}`);
    if (state.state === "done") return state.result;
    if (state.state === "error") throw new Error(state.error || "任务失败");
    if (state.state === "cancelled") throw new JobCancelled("已停止");
    await sleep(250);
  }
  throw new Error("任务等待超时");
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
const _hoisted_5 = { class: "muted small" };
const _hoisted_6 = { class: "stats" };
const _hoisted_7 = { class: "stat-body" };
const _hoisted_8 = { class: "stat-name" };
const _hoisted_9 = { class: "stat-val" };
const _hoisted_10 = { class: "muted small" };
const _hoisted_11 = { class: "row action-row" };
const _hoisted_12 = { class: "card log-card" };
const _hoisted_13 = { class: "card-head" };
const _hoisted_14 = { class: "row" };
const _hoisted_15 = { class: "log" };
const _hoisted_16 = {
  key: 0,
  class: "muted small"
};
const _hoisted_17 = { class: "row" };
const _sfc_main = {
  __name: "BotConsolePage",
  setup(__props) {
    const st = ref(null);
    const checkedAt = ref("");
    const busy = ref(false);
    const notice = ref("");
    const noticeError = ref(false);
    const logKind = ref("astrbot");
    const logText = ref("");
    const logPath = ref("");
    const loadingLog = ref(false);
    const confirmOpen = ref(false);
    const confirmAction = ref("stop");
    let timer = null;
    const stats = computed(() => {
      const s = st.value || {};
      const link = s.link || {};
      const guard = s.guard || {};
      return [
        { key: "astrbot", name: "AstrBot 面板", ok: !!(s.astrbot && s.astrbot.ok), value: s.astrbot && s.astrbot.ok ? "运行中" : "已停止", sub: "127.0.0.1:6185" },
        { key: "qq", name: "QQ 客户端", ok: !!(s.qq && s.qq.ok), value: s.qq && s.qq.ok ? "运行中" : "已停止", sub: "127.0.0.1:6099" },
        { key: "link", name: "QQ 链路", ok: !!link.ok, value: link.ok ? "已连接" : "未连接", sub: `6199${link.count ? " · " + link.count + " 条" : ""}` },
        { key: "guard", name: "守护进程", ok: !!guard.ok, value: guard.ok ? "运行中" : "未运行", sub: guard.count > 0 ? `watchdog · ${guard.count} 个` : "watchdog.ps1" }
      ];
    });
    const confirmLabel = computed(() => confirmAction.value === "stop" ? "确认停止" : "确认重启");
    const confirmText = computed(
      () => confirmAction.value === "stop" ? "将停止 AstrBot、QQ (SnowCat) 与守护进程，机器人会离线。" : "将停止并重新启动 AstrBot、QQ 与守护进程。"
    );
    async function refresh() {
      try {
        const r = await api("/api/bot-console/state");
        st.value = r;
        checkedAt.value = (r.checked_at || "").slice(11);
      } catch (e) {
        noticeError.value = true;
        notice.value = `获取状态失败：${e.message}`;
      }
    }
    async function loadLog() {
      loadingLog.value = true;
      try {
        const r = await api(`/api/bot-console/log?kind=${encodeURIComponent(logKind.value)}&lines=200`);
        logText.value = r.text || "（空）";
        logPath.value = r.path || "";
      } catch (e) {
        logText.value = `读取日志失败：${e.message}`;
      } finally {
        loadingLog.value = false;
      }
    }
    function ask(action) {
      confirmAction.value = action;
      confirmOpen.value = true;
    }
    async function confirmGo() {
      confirmOpen.value = false;
      await doAction(confirmAction.value);
    }
    async function doAction(action) {
      if (busy.value) return;
      busy.value = true;
      noticeError.value = false;
      notice.value = action === "start" ? "正在启动…" : action === "stop" ? "正在停止…" : "正在重启…";
      try {
        const res = await runJob("/api/bot-console/action", { action });
        notice.value = res && res.message || "操作完成";
      } catch (e) {
        noticeError.value = true;
        notice.value = e.message;
        notifyError(e.message);
      } finally {
        busy.value = false;
        refresh();
        loadLog();
      }
    }
    async function openPanel() {
      const url = st.value && st.value.urls && st.value.urls.astrbot || "http://127.0.0.1:6185";
      await window.pf.openExternal(url);
    }
    async function openQQ() {
      const url = st.value && st.value.urls && st.value.urls.qq || "http://127.0.0.1:6099/webui";
      await window.pf.openExternal(url);
    }
    function startTimer() {
      stopTimer();
      timer = setInterval(refresh, 5e3);
    }
    function stopTimer() {
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
    }
    onMounted(() => {
      refresh();
      loadLog();
      startTimer();
    });
    onActivated(() => {
      refresh();
      startTimer();
    });
    onDeactivated(stopTimer);
    onUnmounted(stopTimer);
    return (_ctx, _cache) => {
      const _component_z_button = resolveComponent("z-button");
      const _component_z_scrollbar = resolveComponent("z-scrollbar");
      const _component_z_modal = resolveComponent("z-modal");
      return openBlock(), createElementBlock("div", _hoisted_1, [
        createElementVNode("div", _hoisted_2, [
          createElementVNode("div", _hoisted_3, [
            _cache[7] || (_cache[7] = createElementVNode(
              "div",
              null,
              [
                createElementVNode("h3", null, "Bot 控制台"),
                createElementVNode("p", null, "AstrBot 面板、SnowCat QQ 客户端、OneBot 链路与守护进程的状态与控制")
              ],
              -1
              /* CACHED */
            )),
            createElementVNode("div", _hoisted_4, [
              createElementVNode(
                "span",
                _hoisted_5,
                toDisplayString(checkedAt.value ? `更新于 ${checkedAt.value}` : ""),
                1
                /* TEXT */
              ),
              createVNode(_component_z_button, {
                size: "small",
                onClick: refresh
              }, {
                default: withCtx(() => [..._cache[6] || (_cache[6] = [
                  createTextVNode(
                    "刷新",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              })
            ])
          ]),
          createElementVNode("div", _hoisted_6, [
            (openBlock(true), createElementBlock(
              Fragment,
              null,
              renderList(stats.value, (item) => {
                return openBlock(), createElementBlock(
                  "div",
                  {
                    key: item.key,
                    class: normalizeClass(["stat", item.ok ? "ok" : "bad"])
                  },
                  [
                    _cache[8] || (_cache[8] = createElementVNode(
                      "span",
                      { class: "dot" },
                      null,
                      -1
                      /* CACHED */
                    )),
                    createElementVNode("div", _hoisted_7, [
                      createElementVNode(
                        "div",
                        _hoisted_8,
                        toDisplayString(item.name),
                        1
                        /* TEXT */
                      ),
                      createElementVNode(
                        "div",
                        _hoisted_9,
                        toDisplayString(item.value),
                        1
                        /* TEXT */
                      ),
                      createElementVNode(
                        "div",
                        _hoisted_10,
                        toDisplayString(item.sub),
                        1
                        /* TEXT */
                      )
                    ])
                  ],
                  2
                  /* CLASS */
                );
              }),
              128
              /* KEYED_FRAGMENT */
            ))
          ]),
          createElementVNode("div", _hoisted_11, [
            createVNode(_component_z_button, {
              type: "warning",
              size: "small",
              disabled: busy.value,
              onClick: _cache[0] || (_cache[0] = ($event) => doAction("start"))
            }, {
              default: withCtx(() => [..._cache[9] || (_cache[9] = [
                createTextVNode(
                  "一键启动",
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
              onClick: _cache[1] || (_cache[1] = ($event) => ask("stop"))
            }, {
              default: withCtx(() => [..._cache[10] || (_cache[10] = [
                createTextVNode(
                  "全部停止",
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
              onClick: _cache[2] || (_cache[2] = ($event) => ask("restart"))
            }, {
              default: withCtx(() => [..._cache[11] || (_cache[11] = [
                createTextVNode(
                  "重启",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }, 8, ["disabled"]),
            _cache[14] || (_cache[14] = createElementVNode(
              "span",
              { class: "spacer" },
              null,
              -1
              /* CACHED */
            )),
            createVNode(_component_z_button, {
              size: "small",
              onClick: openPanel
            }, {
              default: withCtx(() => [..._cache[12] || (_cache[12] = [
                createTextVNode(
                  "打开 AstrBot 面板",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            }),
            createVNode(_component_z_button, {
              size: "small",
              onClick: openQQ
            }, {
              default: withCtx(() => [..._cache[13] || (_cache[13] = [
                createTextVNode(
                  "打开 QQ 控制台",
                  -1
                  /* CACHED */
                )
              ])]),
              _: 1
              /* STABLE */
            })
          ]),
          notice.value ? (openBlock(), createElementBlock(
            "div",
            {
              key: 0,
              class: normalizeClass(["notice", { error: noticeError.value }])
            },
            toDisplayString(notice.value),
            3
            /* TEXT, CLASS */
          )) : createCommentVNode("v-if", true),
          _cache[15] || (_cache[15] = createElementVNode(
            "div",
            { class: "muted small hint" },
            " 状态每 5 秒刷新。重启 / 停止会强制结束 QQ，可能丢失登录态（需要重新扫码）；机器人正常在线时请谨慎操作。 ",
            -1
            /* CACHED */
          ))
        ]),
        createElementVNode("div", _hoisted_12, [
          createElementVNode("div", _hoisted_13, [
            createElementVNode("div", null, [
              _cache[16] || (_cache[16] = createElementVNode(
                "h3",
                null,
                "日志",
                -1
                /* CACHED */
              )),
              createElementVNode(
                "p",
                null,
                toDisplayString(logPath.value || "选择要查看的日志"),
                1
                /* TEXT */
              )
            ]),
            createElementVNode("div", _hoisted_14, [
              withDirectives(createElementVNode(
                "select",
                {
                  class: "inp log-kind",
                  "onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => logKind.value = $event),
                  onChange: loadLog
                },
                [..._cache[17] || (_cache[17] = [
                  createElementVNode(
                    "option",
                    { value: "astrbot" },
                    "AstrBot 日志",
                    -1
                    /* CACHED */
                  ),
                  createElementVNode(
                    "option",
                    { value: "qq" },
                    "QQ (SnowCat) 日志",
                    -1
                    /* CACHED */
                  ),
                  createElementVNode(
                    "option",
                    { value: "watchdog" },
                    "守护日志",
                    -1
                    /* CACHED */
                  )
                ])],
                544
                /* NEED_HYDRATION, NEED_PATCH */
              ), [
                [vModelSelect, logKind.value]
              ]),
              createVNode(_component_z_button, {
                size: "small",
                disabled: loadingLog.value,
                onClick: loadLog
              }, {
                default: withCtx(() => [..._cache[18] || (_cache[18] = [
                  createTextVNode(
                    "刷新日志",
                    -1
                    /* CACHED */
                  )
                ])]),
                _: 1
                /* STABLE */
              }, 8, ["disabled"])
            ])
          ]),
          createVNode(_component_z_scrollbar, {
            fixed: false,
            class: "log-scroll"
          }, {
            default: withCtx(() => [
              createElementVNode(
                "pre",
                _hoisted_15,
                toDisplayString(logText.value || "加载中…"),
                1
                /* TEXT */
              )
            ]),
            _: 1
            /* STABLE */
          })
        ]),
        createVNode(_component_z_modal, {
          modelValue: confirmOpen.value,
          "onUpdate:modelValue": _cache[5] || (_cache[5] = ($event) => confirmOpen.value = $event),
          title: "确认操作",
          width: 480
        }, {
          footer: withCtx(() => [
            createElementVNode("div", _hoisted_17, [
              createVNode(_component_z_button, {
                size: "small",
                onClick: _cache[4] || (_cache[4] = ($event) => confirmOpen.value = false)
              }, {
                default: withCtx(() => [..._cache[19] || (_cache[19] = [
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
                disabled: busy.value,
                onClick: confirmGo
              }, {
                default: withCtx(() => [
                  createTextVNode(
                    toDisplayString(confirmLabel.value),
                    1
                    /* TEXT */
                  )
                ]),
                _: 1
                /* STABLE */
              }, 8, ["disabled"])
            ])
          ]),
          default: withCtx(() => [
            createElementVNode(
              "p",
              null,
              toDisplayString(confirmText.value),
              1
              /* TEXT */
            ),
            confirmAction.value === "restart" ? (openBlock(), createElementBlock("p", _hoisted_16, " 重启会先结束 QQ，再走一遍启动流程；快速登录可用时不需要扫码。 ")) : createCommentVNode("v-if", true)
          ]),
          _: 1
          /* STABLE */
        }, 8, ["modelValue"])
      ]);
    };
  }
};
const Page = /* @__PURE__ */ _export_sfc(_sfc_main, [["__scopeId", "data-v-8670332a"]]);
export {
  Page as default
};
