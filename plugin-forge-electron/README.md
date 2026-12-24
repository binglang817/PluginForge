# PluginForge 插件工坊

Windows 桌面工具框架：**Electron 45 + Vue 3 + zui** 做界面，**Python** 做本地无界面后端。插件可按目录启用；发布安装包只包含本体，不预装插件。

## 安装与目录

- 默认安装位置：`C:\Program Files\PluginForge`（安装程序会请求管理员权限）。
- 安装目录可改；以下均以“安装目录”指代实际位置：
  - `PluginForge Electron.exe` — 主程序
  - `PluginForgeBackend.exe` — Python 后端，由主程序自动以 `--backend --port 0` 启动
  - `resources\app\` — Electron 前端（`electron/main.cjs`、`preload.cjs`、`renderer_dist`）
  - `runtime\demucs\` — Demucs 的 Python 环境与模型（约 1.2 GB，供「音轨分离」使用）
  - `plugins\` — 插件目录；**只有此目录下存在对应文件夹的插件才会显示**
  - `data\` — 可写用户数据（安装/升级保留）
- `data\` 下包括：`settings.json`、`plugin-data\<插件ID>`、`output`、`electron-profile`、`cookies`。
- 安装到 Program Files 时，安装程序会授予普通用户对 `data`、`plugins` 和 Demucs 模型目录的修改权限。

### 插件与安装包

发布安装包默认**不包含任何插件**。把插件文件夹放进 `<安装目录>\plugins\` 后启动或点「重新加载」：

| 插件 ID | 插件目录 |
| --- | --- |
| `bot-console` | `bot_console` |
| `live2d-pet` | `live2d_pet` |
| `novel-downloader-v2` | `novel_downloader_v2` |

其他插件同理：目录名为插件 ID 的 `-` 换成 `_`。

目录存在才算安装；移走目录后重启/重新加载就会从菜单、插件管理和计数中消失。

### 动态插件（免构建）

不需要改 `App.vue`，也不需要重新构建前端或后端：把目录放进 `<安装目录>\plugins\<dir>\`，在应用里点「重新加载」（或重启）后扫描并热加载。最小结构是 `manifest.json` + `ui.js`；可选 `style.css` 和 `backend.py`。UI 采用 **zui 组件库**（Vue 3 模板字符串，模板里可直接写 `<z-button>`、`<z-input>` 等），组件展示页：<https://interk.net/zui/>。示例见 `docs/examples/dynamic_hello_plugin`，详细格式见 [`docs\插件开发指南.md`](docs/插件开发指南.md) 第 2 节。

当前安装的 8 个插件也全部采用同一套动态插件格式，各自带有 `plugins/<dir>/ui.js` + `style.css`；修改 `ui.js`、`style.css`、`manifest.json` 或 `backend.py` 后点「重新加载」生效。这些插件的页面 Vue 源码在 `renderer/src/pages`，改源码后运行 `node scripts/build-plugin-ui.mjs` 重新生成对应 `ui.js` / `style.css`。

当前仓库提供的插件包括：Bilibili 下载器、C 盘清理、Markdown 阅读器、NCM 格式转换器、轻小说下载器 V2 / V3、音轨分离、Live2D 桌宠（本体在 `plugins\live2d_pet`）和 Bot 控制台。插件概念与开发方式见 [`docs\插件开发指南.md`](docs/插件开发指南.md)。

## 架构

```text
PluginForge Electron.exe
  └─ resources\app\        主窗口 / IPC / preload（window.pf）
  └─ PluginForgeBackend.exe --backend    仅监听 127.0.0.1 随机端口 + 随机 token
       └─ plugins\<name>\  各插件后端逻辑
       └─ data\            配置、插件数据、输出与 Electron profile
```

- 界面全部由 Electron 渲染；Python 后端不创建窗口。
- 文件选择、打开目录、确认与错误提示由 Electron / Vue 处理。
- 长任务走 `/api/job/<id>`，界面可显示进度、日志并取消。

## 从源码开发

```powershell
cd plugin-forge-electron
npm install
npm run build:ui                 # 输出 renderer_dist

cd ..\plugin-forge
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --distpath dist_backend --workpath build_backend PluginForgeBackend.spec
```

- 前端构建产物 `renderer_dist` 放到安装目录的 `resources\app\renderer_dist`。
- `electron\main.cjs` / `preload.cjs` 修改后放到 `resources\app\electron`。
- 先退出正在运行的 PluginForge，再覆盖运行中的后端/主程序；活跃下载时不要重启或覆盖。
- 后端打包配置在 `PluginForgeBackend.spec`；`live2d_pet` 是独立 Electron 插件，不进入 Python 后端包。
- 运行路径、数据路径、模型路径都按程序实际位置解析，不依赖固定盘符或用户名。`plugin-forge` 下如果存在 `runtime\demucs` 也可用于开发运行。
- 插件页、后端路由、Job、路径与构建的完整说明见 [`docs\插件开发指南.md`](docs/插件开发指南.md)。
