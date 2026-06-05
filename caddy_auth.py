"""
caddy_auth.py – tiny WSGI/ASGI helper that Caddy's forward_auth calls.

Caddy sends every request to this endpoint before serving the file.
We check the SQLite DB: if the app is offline, return 403.
If online (or app not in DB), return 200.

Caddy config:
    forward_auth statichost-auth:9000 {
        uri /check?path={path}
        copy_headers X-App-Status
    }
"""

import os
import sqlite3
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

DB_PATH = Path(os.getenv("DB_PATH", "/data/db/apps.db"))

auth = FastAPI()

@auth.get("/check")
def check(path: str = ""):
    # path looks like "/my-app/index.html" → extract first segment
    parts = [p for p in path.strip("/").split("/") if p]
    if not parts:
        return JSONResponse(status_code=200, content={})

    app_id = parts[0]

    try:
        con = sqlite3.connect(DB_PATH)
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT online FROM apps WHERE id = ?", (app_id,)).fetchone()
        con.close()
    except Exception:
        # DB not available → allow through (fail open)
        return JSONResponse(status_code=200, content={})

    if row is None:
        # Unknown app → Caddy will 404 naturally
        return JSONResponse(status_code=200, content={})

    if not row["online"]:
        return JSONResponse(
            status_code=403,
            content={"error": "Diese App ist offline."}
        )

    return JSONResponse(status_code=200, content={})
