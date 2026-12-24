# PluginForge 插件工坊

一个 Windows 桌面插件框架：**Electron 45 + Vue 3 + zui** 负责界面，**Python** 负责本地无界面后端。插件完全从 `plugins/` 目录动态加载，不需要修改主程序或重新构建即可添加。

> **AI 生成说明**：本程序由 **binglang817** 提供 prompt，**deepseek v4.1-flash 1017 及 1214** 编写。程序本体无其他功能，实际功能由插件完成；插件编写方式见 [插件开发指南](plugin-forge/docs/插件开发指南.md)，可将项目文件交给 agents 进行后续开发。

![PluginForge 主界面](plugin-forge/docs/screenshots/main-dark.png)

## 下载

安装包与完整分发包见 [GitHub Releases](https://github.com/binglang817/PluginForge/releases)。

- **`PluginForge.zip`**：完整分发包，内含安装程序、9 个已安装插件（含桌宠、漫画下载器）、`live2d-pet-bridge` 与文档。
- **`PluginForge.1.2.0.exe`**：仅本体安装程序，不含插件。默认安装到 `C:\Program Files\PluginForge`，会请求管理员权限。

安装包需要 Windows；不需要另外安装 Node.js 或 Python。

## 特性

- **动态插件**：所有插件都从 `plugins/<目录>/` 加载，`manifest.json` 描述名称、分类、简介与入口。
- **免构建 UI**：`ui.js` 导出 Vue 组件，模板里可直接使用 **zui** 组件（`<z-button>`、`<z-input>`、`<z-progress>` 等）；组件展示页：<https://interk.net/zui/>。
- **可热更新**：放入/移走插件目录，或修改 `ui.js`、`style.css`、`backend.py` 后，点「重新加载」即可生效；不做后台轮询。
- **本地 Python 后端**：只监听 `127.0.0.1` 随机端口，使用随机 token 鉴权；任务支持进度、日志和取消。
- **Electron 桌面能力**：文件选择、打开目录、打开外链等通过受控的 `window.pf` 提供。

## 仓库结构

| 路径 | 内容 |
| --- | --- |
| `plugin-forge/` | Python 后端、动态插件运行时、插件源码、文档与示例 |
| `plugin-forge-electron/` | Electron 主进程、preload、Vue 主界面与页面源码 |
| `live2d-pet-desktop/` | Live2D 桌宠渲染与交互源码 |
| `live2d-pet-bridge/` | 可选的 DeepSeek Harness 联动桥接（不属于安装包本体） |
| `plugin-forge/plugins/` | 插件目录：Bilibili 下载器、C 盘清理、Markdown 阅读器、NCM 转换器、轻小说 V2/V3、音轨分离、漫画下载器 |
| `plugin-forge/examples/dynamic_hello_plugin/` | 最小的动态插件示例 |
| `plugin-forge/docs/插件开发指南.md` | 插件格式、后端 API、热加载与构建说明 |
| `plugin-forge/docs/使用说明.txt` | 面向用户的使用说明 |

> 为控制仓库体积，`plugin-forge/plugins/live2d_pet/` 的 Electron 运行时与模型（约 342 MB）未包含在源码仓库中；完整运行资源在 Release 的 `PluginForge.zip`。`live2d-pet-desktop/` 保留了桌宠源码。

## 动态插件格式

最小插件目录：

```text
plugins/hello_plugin/
  manifest.json      # id / name / category / description / ui / style / backend
  ui.js              # export default { template, setup } —— Vue 3 + zui
  style.css          # 可选
  backend.py         # 可选：函数名为 action，签名为 (job, body)
```

- 放入目录后，启动应用或点「重新加载」即可扫描。
- `backend.py` 中的 `def hello(job, body)` 会自动对应 `POST /api/plugin/<id或目录名>/hello`；页面用 `window.PF.runJob(...)` 调用。
- UI 模板可直接使用 zui 组件，Vue 响应式 API 与前端辅助函数从 `window.PF` 获取，例如 `const { ref } = window.PF.Vue`。
- 示例与完整字段说明见 [插件开发指南](plugin-forge/docs/插件开发指南.md)。

## 从源码构建

### 前端

```powershell
cd plugin-forge-electron
npm install
npm run build:ui                    # 生成 renderer_dist
node scripts/build-plugin-ui.mjs    # 重新生成内置页面到 plugins/<dir>/ui.js + style.css
```

Electron 主进程在 `plugin-forge-electron/electron/`，Vue 源码在 `renderer/src/`。现有插件页面的 Vue SFC 源码仍在 `renderer/src/pages/`，但运行时由各插件目录的 `ui.js` 动态加载。

### Python 后端

```powershell
cd plugin-forge
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --distpath dist_backend --workpath build_backend PluginForgeBackend.spec
```

依赖和打包忽略项见 `.gitignore`。构建产物（`node_modules/`、`renderer_dist/`、`dist_backend/`、`build_backend/`、`runtime/`、`data/`）不进入仓库。

## 开发与许可

- 完整开发说明：[plugin-forge/docs/插件开发指南.md](plugin-forge/docs/插件开发指南.md)
- 用户说明：[plugin-forge/docs/使用说明.txt](plugin-forge/docs/使用说明.txt)
- 界面组件库：[zui](https://interk.net/zui/)（<https://github.com/KawaYiLab/zui>）

仓库中的 Live2D 模型、第三方运行时与依赖组件遵循各自附带的许可；项目整体未声明额外开源许可。

## Live2D 资源来源与署名

- **模型**：大肥鱼 / DeepSeek-chan
- **原始发布**：[Bilibili BV1KmxY66EZ3](https://www.bilibili.com/video/BV1KmxY66EZ3)（UP 主：神宫凉子）
- **原画 / 拆分 / 发布**：[神宫凉子](https://space.bilibili.com/13737731)（Kamiya Ryoko）
- **Live2D 建模（Rigger）**：霓虹猫_NeonNeko
- **视频编辑**：泣零7ero
- **人设出处**：@上善无形、@ZipZipPipe（据原发布页说明）

模型版权归原作者所有；完整《使用须知》见原作者发布页与压缩包。公开使用时请保留「原画/拆分：神宫凉子、Live2D 建模：霓虹猫_NeonNeko」的署名，并遵守原作者许可范围。

详见 [live2d-pet-desktop/CREDITS.md](live2d-pet-desktop/CREDITS.md) 与 [Live2D 资源来源](plugin-forge/docs/Live2D资源来源.md)。运行时中的 Live2D Cubism Core（© Live2D Inc.）、PixiJS（MIT）、Electron（MIT）等第三方组件的来源与许可也记录在 CREDITS 中。
