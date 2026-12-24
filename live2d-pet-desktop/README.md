# Live2D 桌宠

这是可独立放入 PluginForge `plugins\live2d_pet` 的桌宠本体；运行时、模型和 Live2D 资源都在本目录内，不依赖其他机器上的固定路径。

- `DafeiyuPetLite.exe`：Electron 运行时
- `resources/app/`：桌宠主进程、渲染器与 Live2D 依赖
- `model/`：大肥鱼 Live2D 模型（含动作、表情、物理）
- `resources/app/main.mjs`：模型默认路径相对插件目录解析；若旧配置里的模型路径不存在，会回退到本插件自带的模型

PluginForge 的 `Live2D 桌宠` 页面通过 `resources\app\electron\main.cjs` 启动本目录的 `DafeiyuPetLite.exe`。
