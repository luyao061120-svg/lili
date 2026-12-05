# -*- coding: utf-8 -*-
"""桌面版启动器：本地起 Streamlit，再用 PyWebview 打开原生窗口。

理理（Lili）：理清思路，安安心心。
数据目录固定到 %APPDATA%\\Lili\\data，关闭应用后仍然保留。
"""

import multiprocessing
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

APP_NAME = "Lili"
LEGACY_APP_NAME = "MindCompanion"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "app"
    return Path(__file__).resolve().parent


def prepare_data_dir() -> Path:
    appdata = Path(os.getenv("APPDATA", Path.home()))
    base = appdata / APP_NAME
    data_dir = base / "data"
    legacy_data = appdata / LEGACY_APP_NAME / "data"
    if not data_dir.exists() and legacy_data.exists():
        import shutil
        shutil.copytree(legacy_data, data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    seed_src = app_dir() / "data" / "emotion_seed.json"
    seed_dst = data_dir / "emotion_seed.json"
    if seed_src.exists() and not seed_dst.exists():
        import shutil
        shutil.copy2(seed_src, seed_dst)
    os.environ["MIND_DATA_DIR"] = str(data_dir)
    return base


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_health(url: str, timeout: int = 60) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def redirect_streams() -> None:
    """打包成窗口程序后 stdout/stderr 为 None，重定向到日志文件。"""
    if not getattr(sys, "frozen", False):
        return
    base = Path(os.getenv("APPDATA", Path.home())) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    log = open(base / "streamlit.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log


def start_streamlit(port: int) -> None:
    redirect_streams()
    from streamlit.web import bootstrap

    root = app_dir()
    os.chdir(root)
    flags = {
        "global.developmentMode": False,
        "server.headless": True,
        "server.address": "127.0.0.1",
        "server.port": port,
        "browser.gatherUsageStats": False,
        "server.fileWatcherType": "none",
    }
    bootstrap.load_config_options(flags)
    bootstrap.run(str(root / "app.py"), False, [], flags)


def main() -> int:
    base = prepare_data_dir()
    log_path = base / "desktop.log"
    port = free_port()
    url = f"http://127.0.0.1:{port}"

    ctx = multiprocessing.get_context("spawn")
    server = ctx.Process(target=start_streamlit, args=(port,), daemon=True)
    server.start()
    if not wait_health(f"{url}/_stcore/health", timeout=90):
        server.terminate()
        log_path.write_text(f"Streamlit 未能在 90 秒内启动：{url}\n", encoding="utf-8")
        return 1

    if "--smoke-test" in sys.argv:
        print(f"OK {url}")
        server.terminate()
        server.join(timeout=5)
        return 0

    import webview

    webview.create_window(
        "理理",
        url,
        width=1280,
        height=900,
        min_size=(1024, 720),
        text_select=True,
    )
    webview.start()
    server.terminate()
    server.join(timeout=5)
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    # 让 PyInstaller 收集到 app.py 依赖的模块
    import agent.auth  # noqa: F401
    import agent.companion  # noqa: F401
    import agent.db  # noqa: F401
    import agent.diary  # noqa: F401
    import agent.emotion  # noqa: F401
    import agent.goal  # noqa: F401
    import agent.llm  # noqa: F401
    import agent.metrics  # noqa: F401
    import agent.parser  # noqa: F401
    import agent.reminders  # noqa: F401
    import agent.safety  # noqa: F401
    import agent.scheduler  # noqa: F401

    raise SystemExit(main())
