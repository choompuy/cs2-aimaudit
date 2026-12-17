"""Run the local API and the built web client (web/dist): ``python -m server``.

``--open`` opens the app in the default browser once the server is up; start.bat
uses it. The desktop build (desktop/launcher.py) embeds the same app in WebView2.
"""

from __future__ import annotations

import argparse
import threading
import webbrowser

import uvicorn

from server.app import create_app


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open the app in the browser")
    args = parser.parse_args(argv)
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=args.port, log_level="warning")
    server = uvicorn.Server(config)
    if args.open:
        def _open_when_ready() -> None:
            while not server.started and not server.should_exit:
                threading.Event().wait(0.1)
            if server.started:
                webbrowser.open(f"http://127.0.0.1:{args.port}/")

        threading.Thread(target=_open_when_ready, daemon=True).start()
    try:
        server.run()
    except KeyboardInterrupt:
        # Ctrl+C is a normal way to stop this local server. Uvicorn's asyncio
        # runner may re-raise it after cancelling the serving task; do not
        # print that expected shutdown as an application traceback.
        return


if __name__ == "__main__":
    main()
