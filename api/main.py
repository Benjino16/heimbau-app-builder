import os
import re
import uuid
import sqlite3
import secrets
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional

# ── Config ────────────────────────────────────────────────────────────────────
INTERNAL_TOKEN = os.getenv("INTERNAL_TOKEN", "change-me-in-production")
APPS_DIR       = Path(os.getenv("APPS_DIR", "/data/apps"))
DB_PATH        = Path(os.getenv("DB_PATH",  "/data/db/apps.db"))

APPS_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="StaticHost API", docs_url=None, redoc_url=None)

# ── Database ──────────────────────────────────────────────────────────────────
def init_db():
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS apps (
                id          TEXT PRIMARY KEY,
                name        TEXT NOT NULL,
                owner_id    TEXT NOT NULL,
                owner_email TEXT NOT NULL,
                online      INTEGER NOT NULL DEFAULT 1,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            )
        """)
        con.commit()

init_db()

@contextmanager
def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
    finally:
        con.close()

# ── Auth ──────────────────────────────────────────────────────────────────────
def verify_token(x_internal_token: str = Header(...)):
    if not secrets.compare_digest(x_internal_token, INTERNAL_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized")

def slugify(name: str) -> str:
    """Turn a display name into a URL-safe slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_-]+", "-", slug)
    slug = slug.strip("-")
    return slug or "app"

# ── Schemas ───────────────────────────────────────────────────────────────────
class CreateApp(BaseModel):
    name: str
    html: str
    owner_id: str
    owner_email: str

class UpdateApp(BaseModel):
    html: str
    owner_id: str

class AdminStatus(BaseModel):
    online: bool

# ── Helpers ───────────────────────────────────────────────────────────────────
def app_path(app_id: str) -> Path:
    return APPS_DIR / app_id / "index.html"

def row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["online"] = bool(d["online"])
    return d

# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── User routes ───────────────────────────────────────────────────────────────

@app.post("/apps", dependencies=[Depends(verify_token)], status_code=201)
def create_app(body: CreateApp):
    """Create a new static app and write its HTML to disk."""
    base_slug = slugify(body.name)

    # Ensure unique ID (slug + short random suffix if collision)
    with get_db() as con:
        app_id = base_slug
        existing = con.execute("SELECT id FROM apps WHERE id = ?", (app_id,)).fetchone()
        if existing:
            app_id = f"{base_slug}-{uuid.uuid4().hex[:6]}"

        now = datetime.utcnow().isoformat()
        con.execute(
            "INSERT INTO apps (id, name, owner_id, owner_email, online, created_at, updated_at) VALUES (?,?,?,?,1,?,?)",
            (app_id, body.name, body.owner_id, body.owner_email, now, now)
        )
        con.commit()

    path = app_path(app_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.html, encoding="utf-8")

    return {"id": app_id, "url": f"/{app_id}/"}


@app.get("/apps", dependencies=[Depends(verify_token)])
def list_apps(owner_id: str):
    """List all apps belonging to a user."""
    with get_db() as con:
        rows = con.execute(
            "SELECT * FROM apps WHERE owner_id = ? ORDER BY created_at DESC",
            (owner_id,)
        ).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/apps/{app_id}/code", dependencies=[Depends(verify_token)])
def get_app_code(app_id: str, owner_id: str):
    """Return the HTML source of an app so the LLM can edit it."""
    with get_db() as con:
        row = con.execute("SELECT * FROM apps WHERE id = ?", (app_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="App not found")
    if row["owner_id"] != owner_id:
        raise HTTPException(status_code=403, detail="Not your app")

    path = app_path(app_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk")

    return {"id": app_id, "name": row["name"], "html": path.read_text(encoding="utf-8")}


@app.put("/apps/{app_id}", dependencies=[Depends(verify_token)])
def update_app(app_id: str, body: UpdateApp):
    """Replace the HTML of an existing app (owner only)."""
    with get_db() as con:
        row = con.execute("SELECT * FROM apps WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="App not found")
        if row["owner_id"] != body.owner_id:
            raise HTTPException(status_code=403, detail="Not your app")

        now = datetime.utcnow().isoformat()
        con.execute("UPDATE apps SET updated_at = ? WHERE id = ?", (now, app_id))
        con.commit()

    path = app_path(app_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.html, encoding="utf-8")

    return {"id": app_id, "updated": True}


@app.delete("/apps/{app_id}", dependencies=[Depends(verify_token)])
def delete_app(app_id: str, owner_id: str):
    """Delete an app (owner only)."""
    with get_db() as con:
        row = con.execute("SELECT * FROM apps WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="App not found")
        if row["owner_id"] != owner_id:
            raise HTTPException(status_code=403, detail="Not your app")
        con.execute("DELETE FROM apps WHERE id = ?", (app_id,))
        con.commit()

    path = app_path(app_id)
    if path.exists():
        path.unlink()
    try:
        path.parent.rmdir()
    except OSError:
        pass

    return {"deleted": app_id}


# ── Admin routes ──────────────────────────────────────────────────────────────

@app.get("/admin/apps", dependencies=[Depends(verify_token)])
def admin_list_apps():
    """List all apps across all users."""
    with get_db() as con:
        rows = con.execute("SELECT * FROM apps ORDER BY created_at DESC").fetchall()
    return [row_to_dict(r) for r in rows]


@app.put("/admin/apps/{app_id}/status", dependencies=[Depends(verify_token)])
def admin_set_status(app_id: str, body: AdminStatus):
    """Take an app online or offline."""
    with get_db() as con:
        row = con.execute("SELECT id FROM apps WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="App not found")
        con.execute(
            "UPDATE apps SET online = ?, updated_at = ? WHERE id = ?",
            (int(body.online), datetime.utcnow().isoformat(), app_id)
        )
        con.commit()
    return {"id": app_id, "online": body.online}


@app.delete("/admin/apps/{app_id}", dependencies=[Depends(verify_token)])
def admin_delete_app(app_id: str):
    """Admin: force-delete any app."""
    with get_db() as con:
        row = con.execute("SELECT id FROM apps WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="App not found")
        con.execute("DELETE FROM apps WHERE id = ?", (app_id,))
        con.commit()

    path = app_path(app_id)
    if path.exists():
        path.unlink()
    try:
        path.parent.rmdir()
    except OSError:
        pass

    return {"deleted": app_id}
