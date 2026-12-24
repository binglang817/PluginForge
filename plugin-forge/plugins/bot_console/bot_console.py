# -*- coding: utf-8 -*-
"""Bot 控制台后端逻辑：AstrBot + SnowCat(QQ) 的状态、启停与日志。

状态全是即时的（端口 / netstat / 进程），不保存全局状态。
启动、停止通过 PowerShell 脚本与进程命令完成，调用方只负责发起。
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path

try:  # 打包后在 PluginForgeBackend 内可直接导入
    from pluginforge.paths import plugin_data_dir
except Exception:  # pragma: no cover - 源码直跑时的兜底
    def plugin_data_dir(plugin_id: str) -> Path:  # type: ignore
        from pluginforge.paths import app_data_dir

        p = app_data_dir() / "plugin-data" / plugin_id
        p.mkdir(parents=True, exist_ok=True)
        return p

NO_WINDOW = 0x08000000

# 不写死任何机器/账号路径：默认按当前用户主目录推断常见布局，
# 可用环境变量或 data\plugin-data\bot-console\config.json 覆盖。
def _bot_workspace() -> str:
    return os.environ.get("PLUGINFORGE_BOT_WORKSPACE") or str(
        Path.home() / "Documents" / "deepseek-harness" / "default-workspace"
    )


DEFAULTS = {
    "workspace": _bot_workspace(),
    "astrbot_dir": os.environ.get("PLUGINFORGE_ASTRBOT_DIR")
        or str(Path(_bot_workspace()) / "AstrBot-master" / "AstrBot-master"),
    "snowcat_shell": os.environ.get("PLUGINFORGE_SNOWCAT_SHELL") or "",
    "qq_console_dir": os.environ.get("PLUGINFORGE_QQ_CONSOLE_DIR")
        or str(Path(_bot_workspace()) / "snowcat"),
    "starter": os.environ.get("PLUGINFORGE_BOT_STARTER")
        or str(Path(_bot_workspace()) / "snowcat" / "启动QQ机器人.ps1"),
    "qq_uin": os.environ.get("PLUGINFORGE_BOT_QQ_UIN") or "",
    "astrbot_port": 6185,
    "qq_port": 6099,
    "link_port": 6199,
}


# ---------------------------------------------------------------- config
def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        p = plugin_data_dir("bot-console") / "config.json"
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                cfg.update(data)
    except Exception:
        pass
    return cfg


# ---------------------------------------------------------------- probes
def _port_open(port: int, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _link_established(port: int) -> int:
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW,
        ).stdout
    except Exception:
        return 0
    needle = f":{port}"
    return sum(1 for line in out.splitlines() if needle in line and "ESTABLISHED" in line)


_GUARD_PS = (
    "(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | "
    "Where-Object { $_.CommandLine -like '*watchdog.ps1*' } | Measure-Object).Count"
)


def _guard_count() -> int:
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", _GUARD_PS],
            capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW,
        )
        return int(((r.stdout or "").strip().splitlines() or ["0"])[-1])
    except Exception:
        return -1


def _read_token(cfg: dict) -> str:
    log = Path(cfg["qq_console_dir"]) / "qq-console.log"
    try:
        text = log.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""
    found = re.findall(r"WebUi Token:\s*([0-9a-zA-Z]+)", text)
    return found[-1] if found else ""


# ---------------------------------------------------------------- api
def state() -> dict:
    cfg = load_config()
    a_ok = _port_open(cfg["astrbot_port"])
    q_ok = _port_open(cfg["qq_port"])
    l_count = _link_established(cfg["link_port"])
    g_count = _guard_count()
    token = _read_token(cfg)
    qq_url = f"http://127.0.0.1:{cfg['qq_port']}/webui"
    if token:
        qq_url += f"?token={token}"
    return {
        "astrbot": {"ok": a_ok, "port": cfg["astrbot_port"]},
        "qq": {"ok": q_ok, "port": cfg["qq_port"]},
        "link": {"ok": l_count > 0, "count": l_count, "port": cfg["link_port"]},
        "guard": {"ok": g_count > 0, "count": g_count},
        "token": token,
        "urls": {
            "astrbot": f"http://127.0.0.1:{cfg['astrbot_port']}",
            "qq": qq_url,
        },
        "checked_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


_LOGS = {
    "astrbot": lambda c: Path(c["workspace"]) / "astrbot-out.log",
    "qq": lambda c: Path(c["qq_console_dir"]) / "qq-console.log",
    "watchdog": lambda c: Path(c["qq_console_dir"]) / "watchdog.log",
}


def _decode_log(raw: bytes) -> str:
    """日志可能是 UTF-8（qq/watchdog 日志）或 GBK（Windows 控制台重定向的 AstrBot 日志）。

    从头裁掉的字节可能切在多字节字符中间，所以允许跳过 0~4 个起始字节。
    """
    for skip in range(0, 5):
        chunk = raw[skip:]
        for enc in ("utf-8-sig", "gbk"):
            try:
                return chunk.decode(enc)
            except UnicodeDecodeError:
                continue
    # 混合编码兜底：逐行尝试
    out = []
    for line in raw.splitlines():
        for enc in ("utf-8", "gbk"):
            try:
                out.append(line.decode(enc))
                break
            except UnicodeDecodeError:
                continue
        else:
            out.append(line.decode("utf-8", errors="replace"))
    return "\n".join(out)


def read_log(kind: str = "astrbot", lines: int = 200) -> dict:
    cfg = load_config()
    kind = kind if kind in _LOGS else "astrbot"
    try:
        lines = max(10, min(1000, int(lines)))
    except Exception:
        lines = 200
    path = _LOGS[kind](cfg)
    if not path.is_file():
        return {"text": f"（日志不存在：{path}）", "path": str(path)}
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 400_000))
            raw = f.read()
        text = _decode_log(raw)
        text = re.sub(r"\x1b\[[0-9;]*m", "", text)  # 去掉 QQ 日志里的终端颜色码
        return {"text": "\n".join(text.splitlines()[-lines:]), "path": str(path)}
    except Exception as exc:  # noqa: BLE001
        return {"text": f"读取日志失败：{exc}", "path": str(path)}


# ---------------------------------------------------------------- actions
def _ps(script: str, timeout: int = 40) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
    )


def _start_astrbot(cfg: dict) -> bool:
    if _port_open(cfg["astrbot_port"]):
        return False
    root = Path(cfg["astrbot_dir"])
    py = root / ".venv" / "Scripts" / "python.exe"
    if not py.is_file():
        raise ValueError(f"找不到 AstrBot 的 Python：{py}")
    log_path = Path(cfg["workspace"]) / "astrbot-out.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(log_path, "a", encoding="utf-8", errors="ignore")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    subprocess.Popen(
        [str(py), "main.py"], cwd=str(root),
        stdout=fh, stderr=subprocess.STDOUT,
        env=env,
        creationflags=NO_WINDOW, close_fds=True,
    )
    fh.close()
    return True


def _start_guard(cfg: dict) -> None:
    """守护脚本由启动文件夹里的快捷方式拉起；这里帮它补起即可。"""
    guard = Path(cfg["qq_console_dir"]) / "watchdog.ps1"
    if not guard.is_file():
        return
    ps = (
        "$c=(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | "
        "Where-Object { $_.CommandLine -like '*watchdog.ps1*' } | Measure-Object).Count; "
        f"if($c -eq 0){{ Start-Process powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','{str(guard)}' -WindowStyle Hidden }}"
    )
    try:
        _ps(ps, 20)
    except Exception:
        pass


def start() -> dict:
    cfg = load_config()
    started_ab = _start_astrbot(cfg)
    starter = Path(cfg["starter"])
    if not starter.is_file():
        raise ValueError(f"找不到启动脚本：{starter}")
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(starter)],
        creationflags=NO_WINDOW, close_fds=True,
    )
    _start_guard(cfg)
    msg = "AstrBot 已启动，" if started_ab else ""
    msg += "QQ 启动脚本已发出；约 60 秒后状态灯会变绿"
    return {"ok": True, "message": msg}


def stop() -> dict:
    cfg = load_config()
    shell = str(Path(cfg["snowcat_shell"])).replace("'", "''")
    script = (
        "Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | "
        "Where-Object { $_.CommandLine -like '*watchdog.ps1*' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
        "Where-Object { $_.CommandLine -like '*main.py*' } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
        f"Get-Process QQ -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{shell}*' -or $_.Path -like '{shell}\\*' }} | "
        "ForEach-Object { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }"
    )
    r = _ps(script, 40)
    if r.returncode != 0 and (r.stderr or "").strip():
        raise RuntimeError((r.stderr or "").strip()[:300])
    return {"ok": True, "message": "已停止 AstrBot、QQ (SnowCat) 与守护进程"}


def restart() -> dict:
    stop()
    time.sleep(4)
    return start()


def perform(action: str) -> dict:
    name = str(action or "").strip().lower()
    if name == "start":
        return start()
    if name == "stop":
        return stop()
    if name == "restart":
        return restart()
    raise ValueError(f"未知操作：{action}")
