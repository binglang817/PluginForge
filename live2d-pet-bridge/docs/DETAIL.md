# Live2D 桌宠桥接

把 DSH 会话状态（thinking / working / waiting / success / error）写到 `~/.dsh/live2d/status.json`，供独立的大肥鱼 Live2D 桌面小窗读取。桌面小窗每 500ms 轮询一次，切换气泡台词、表情与姿势。

## 覆盖的状态

- `turn/start` → `thinking`
- `tool/call` → `working`（`ask_user_question` → `waiting`）
- `tool/result` → `result`
- `turn/end`：`completed` → `success`；`error` / `max-tokens` / `timeout` → `error`；`blocked` → `waiting`
- `success` / `error` 保留 60 秒后自动清除；多个会话按优先级挑一个展示

## 文件格式

```json
{ "ok": true, "v": 2, "at": 1797857004821, "state": "working", "task": null,
  "tool": "pwsh", "session": "session-…", "states": ["thinking","working","result","waiting","success","error"] }
```

## 限制

- 只写状态文件；不注册工具、不开 HTTP 路由、不联网。
- 需要另行启动配套的桌面小窗（`DafeiyuPetLite.exe`）才能看到角色；不启动时只是写文件。
- `task` 目前恒为 `null`（没有绑定 todo 事件）。
