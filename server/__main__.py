"""Development entry point; desktop launcher is introduced in phase 5."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("server.app:create_app", factory=True, host="127.0.0.1", port=8765)
