# Bili23-Downloader 安全审查与插件改写说明

审查对象：`<下载目录>\【Windows电脑端备用地址】Bili23-Downloader.zip`

- ZIP SHA256：`A6275F0E5D5D990374FFB8179BB1F8EA74690591F805C407DC8675283E72FDAF`
- Bili23 版本：`2.20.0.0`
- 许可证：GPL-3.0
- 内置 EXE 的 Authenticode 签名：有效，签署者 `CN=Open Source Developer Haohan SHI`（与包内 CompanyName `Scott Sloan` 不完全一致，属于需要知悉的供应链信息）。

## 审查方法

1. 解压 ZIP，检查目录结构；没有直接运行 `Bili23.exe`。
2. 该 EXE 使用 PyStand 启动器，应用源码以 ZIP 形式嵌入 `Bili23.exe`。提取其中 466 个条目、233 个 `.py` 源文件做静态扫描。
3. 扫描危险调用模式、网络域名、外部进程、持久化、遥测、Cookie 处理和更新机制。

## 发现

### 未发现的高风险行为

- 没有发现 `eval()` / `exec()` 动态执行用户输入；命中的 `app.exec()`、`re.compile()` 都是正常调用。
- 没有发现 `pickle` / `marshal` 反序列化。
- 没有发现注册表 Run 项、计划任务、PowerShell、`cmd.exe` 或开机自启动写入。
- 没有发现 `os.system` / `shell=True`。
- `subprocess` 只出现在 ffmpeg 运行器和 MCP stdio 桥接中，没有拼接任意 shell 命令。
- Base64 只用于 MCP HTTP 头的哨兵编码，不是混淆载荷。
- 没有发现第三方统计/遥测 SDK；更新 SDK 显式设置了 `analytics = {"persistence": "none"}`。

### 网络与数据

扫描到的域名集中在：

- `api.bilibili.com`、`passport.bilibili.com`、`www.bilibili.com`、`space.bilibili.com` 等 B 站接口
- `verhub.hanloth.cn`（检查更新）
- `github.com`（更新下载）
- `127.0.0.1` / `localhost`（MCP 本地服务）

Cookie 属于登录凭据，由 Bili23 自己保存在本机配置中；代码没有把 Cookie 发送到 B 站之外的地址（更新检查使用独立客户端，不带 B 站 Cookie）。

### 仍需注意的风险

- ZIP 内的 Python 运行时、PySide6、第三方 site-packages 和 ffmpeg 是二进制文件，本次没有逐行审计其内部实现。
- 程序带有自动更新机制，会连接 `verhub.hanloth.cn` 并从返回地址下载更新包；这是额外的信任面。
- 它仍然是 GPL-3.0 的完整 GUI 客户端（233 个源文件），并包含 MCP 本地 HTTP 服务。直接复制进本项目会引入 GPL 义务，也会把大量与下载无关的登录、番剧、弹幕、更新逻辑带进来。
- EXE 虽然签名有效，但签名者名称与 Product CompanyName 不一致；仅凭文件名不能证明它来自官方发布渠道。

## 处理决定

**不把 Bili23 的 EXE、Python 运行时或源码嵌入 PluginForge。**

改为在框架内原生重写下载页：

- 使用 `yt-dlp`（Unlicense）作为解析和下载后端；
- 复用框架已有的 `imageio-ffmpeg` 做音视频合并；
- 自己实现插件界面、链接校验、分P/合集勾选、清晰度选择、Cookie 选项、进度、取消、日志和主题适配；
- 只允许 `bilibili.com`、`b23.tv`、`bili2233.cn`、`bilibili.tv` 的 http/https 链接；
- Cookie 仅在用户选择时读取，不写入日志，不上传；
- 不实现 Bili23 的自动更新、MCP 服务、登录二维码、弹幕和番剧完整客户端界面。

## 功能对照

| Bili23 功能 | 新插件 |
| --- | --- |
| 视频 / 番剧 / 分P / 合集解析 | 支持（yt-dlp 支持的 B 站条目） |
| 清晰度选择 | 最佳 / 2160P / 1080P / 720P / 480P / 360P |
| 仅下载音频 | 支持（M4A） |
| Cookie 登录态 | 从 Edge / Chrome / Firefox 读取，或 cookies.txt |
| 字幕 / 封面 | 可选下载字幕（转 SRT）、保存封面 |
| 下载进度 / 取消 | 支持 |
| 封面/字幕嵌入、弹幕、MCP、二维码登录、完整设置面板 | 未包含 |
