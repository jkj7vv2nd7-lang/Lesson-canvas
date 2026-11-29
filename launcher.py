"""Windows 11 実行形式 (.exe) 用エントリーポイント。
console=False 実行時でも Streamlit がクラッシュしないよう stdout/stderr を保護し、
空きポートを自動検出してブラウザを開きます。
"""
from __future__ import annotations

import io
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _ensure_stdio() -> None:
    if sys.stdout is None:
        sys.stdout = io.StringIO()
    if sys.stderr is None:
        sys.stderr = io.StringIO()


def _find_free_port(start: int = 8501) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return 8501


def _open_browser(url: str) -> None:
    time.sleep(1.8)
    webbrowser.open(url)


def main() -> None:
    _ensure_stdio()
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app_path = base_dir / "app.py"
    port = _find_free_port(8501)
    url = f"http://127.0.0.1:{port}"

    threading.Thread(target=_open_browser, args=(url,), daemon=True).start()

    from streamlit.web import cli as stcli
    sys.argv = [
        "streamlit",
        "run",
        str(app_path),
        f"--server.port={port}",
        "--server.address=127.0.0.1",
        "--server.headless=true",
        "--global.developmentMode=false",
        "--browser.gatherUsageStats=false",
    ]
    sys.exit(stcli.main())


if __name__ == "__main__":
    main()
