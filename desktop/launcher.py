"""Windows desktop entry point: FastAPI + the built React client in WebView2."""

from __future__ import annotations

import ctypes
import socket
import sys
import threading
import time

import uvicorn

from server.app import create_app


def _message(title: str, message: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)


def _reserve_socket() -> tuple[socket.socket, int]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    return sock, int(sock.getsockname()[1])


def main() -> int:
    if sys.platform != "win32":
        raise SystemExit("CS2 AimAudit desktop build is Windows-only")
    try:
        import webview
    except Exception as exc:  # noqa: BLE001
        _message("CS2 AimAudit", f"The desktop webview could not be loaded.\n\n{exc}")
        return 1

    app = create_app()
    sock, port = _reserve_socket()
    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        log_config=None,
    ))
    thread = threading.Thread(
        target=server.run,
        kwargs={"sockets": [sock]},
        name="aimaudit-api",
        daemon=True,
    )
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        thread.join(timeout=3)
        _message("CS2 AimAudit", "The local analysis service failed to start.")
        return 1

    try:
        webview.create_window(
            "CS2 AimAudit",
            f"http://127.0.0.1:{port}/",
            width=1440,
            height=940,
            min_size=(960, 640),
            text_select=True,
        )
        webview.start(gui="edgechromium", debug=False)
    except Exception as exc:  # noqa: BLE001
        _message(
            "CS2 AimAudit — WebView2 required",
            "Microsoft Edge WebView2 Runtime is required to run the desktop app. "
            "Install the Evergreen Runtime and launch AimAudit again.\n\n" + str(exc),
        )
        return 1
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if thread.is_alive():
            server.force_exit = True
            thread.join(timeout=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
