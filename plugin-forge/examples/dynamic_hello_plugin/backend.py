"""动态插件示例后端。函数签名固定为 (job, body)，job 可写日志/进度/取消。"""


def hello(job, body):
    name = str((body or {}).get("name") or "World").strip() or "World"
    job.log(f"收到名字：{name}")
    job.set_progress(50, "拼接问候")
    if job.cancel_event.is_set():
        raise RuntimeError("已停止")
    return {"message": f"你好，{name}！", "length": len(name)}
