from __future__ import annotations

import uvicorn

from backend.config import HOST, PORT


if __name__ == "__main__":
    print(f"Starting TestApp on http://{HOST}:{PORT} (open http://localhost:{PORT} or http://127.0.0.1:{PORT} in browser)")
    uvicorn.run("backend.main:app", host=HOST, port=PORT, reload=False, server_header=False)
