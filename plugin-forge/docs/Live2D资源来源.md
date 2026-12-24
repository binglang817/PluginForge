# Live2D 资源来源与署名

本项目中的 Live2D 桌宠使用了大肥鱼（DeepSeek-chan）模型。模型、角色形象与相关美术资源版权归原作者所有；PluginForge 仅做集成与适配，不主张这些资源的版权。

## Live2D 模型

- **模型名称**：大肥鱼 / DeepSeek-chan
- **原始发布页**：Bilibili 视频 [《【免费live2D模型】大肥鱼人手一只的时代到了！？｜Deepseek小鲸鱼｜连带psd一起分享！》](https://www.bilibili.com/video/BV1KmxY66EZ3)
- **发布 / 原画 / 拆分**：[神宫凉子](https://space.bilibili.com/13737731)（Kamiya Ryoko）
- **Live2D 建模（Rigger）**：霓虹猫_NeonNeko
- **视频编辑**：泣零7ero
- **人设出处**：@上善无形、@ZipZipPipe（据原发布页说明）

模型文件位于 `plugin-forge/plugins/live2d_pet/model/`（完整发布包的 `PluginForge.zip` 中）；桌宠源码位于 `live2d-pet-desktop/`。

### 使用须知

- 模型由原作者在 B 站免费发布；原发布页说明开放以该模型为素材的二创和直播使用。
- 完整使用条款以**原作者压缩包内的《使用须知》及原发布页**为准；本仓库不代表原作者授权范围。
- 公开使用或再分发时请保留署名：**原画 / 拆分：神宫凉子；Live2D 建模：霓虹猫_NeonNeko**，并注明模型来源（[BV1KmxY66EZ3](https://www.bilibili.com/video/BV1KmxY66EZ3)）。
- 请勿把模型文件冒充原创，或超出原作者许可范围出售、再分发。

## 运行时与第三方组件

- **Electron**：桌面运行时，MIT License；Chromium / Electron 相关开源声明见桌宠目录内的 `LICENSES.chromium.html`（完整发布包中）。
- **Live2D Cubism Core**：`resources/app/vendor/live2dcubismcore.min.js`，© 2019 Live2D Inc. All rights reserved；使用受 Live2D Cubism Core 许可约束。
- **PixiJS**：v8.22.0，`resources/app/vendor/pixi.mjs`，MIT License。
- **zui**：主界面与插件 UI 使用的 Vue 3 组件库，<https://interk.net/zui/>。

如原作者对资源的使用或署名有进一步要求，请以原作者发布页与《使用须知》为准。
