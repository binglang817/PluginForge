# live2d-pet-bridge

把 DeepSeek Harness（DSH）的会话状态写成一个文件，供 **大肥鱼 Live2D 桌面小窗**（`DafeiyuPetLite.exe`）读取。

- 输出：`~/.dsh/live2d/status.json`（先写 `.tmp` 再 rename，原子替换）
- 只观察会话事件，不拦截流程；异常全部在插件内部吞掉
- 无工具注册、无 HTTP 路由、无网络请求

## 状态

| 事件 | state |
| --- | --- |
| `turn/start` | `thinking` |
| `tool/call` | `working`（`ask_user_question` → `waiting`） |
| `tool/result` | `result` |
| `turn/end` · completed | `success` |
| `turn/end` · error / max-tokens / timeout | `error` |
| `turn/end` · blocked | `waiting` |

`success` / `error` 保留 60 秒后自动清除。多个会话同时活跃时按 `waiting > error > working > thinking > result > success` 取一个。

## 配套桌面窗

`<桌宠安装目录>\DafeiyuPetLite.exe` 每 500ms 轮询该文件，按 state 显示气泡、表情与姿势；
不启动桌面窗时本插件只是安静地写文件，不报错。
