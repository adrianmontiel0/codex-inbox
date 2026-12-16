
import os
import secrets
import sqlite3
import uuid

from pathlib import Path
from datetime import datetime, timezone
from fastapi import (
    FastAPI,
    UploadFile,
    File,
    Form,
    Depends,
    HTTPException,
    Request
)
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse, HTMLResponse


app = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url=None
)

root = Path(os.getenv("DATA_DIR", "data"))
root.mkdir(parents=True, exist_ok=True)

password = os.environ["INBOX_PASSWORD"]
auth = HTTPBasic(auto_error=False)


# ==========================================
# Authentication
# ==========================================

def guard(
    c: HTTPBasicCredentials = Depends(auth)
):
    if not (
        c
        and secrets.compare_digest(
            c.username.encode(), b"codex"
        )
        and secrets.compare_digest(
            c.password.encode(), password.encode()
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"}
        )


async def read_guard(request: Request):
    expected = os.getenv("INBOX_TOKEN", "").strip()
    supplied = request.headers.get(
        "X-Inbox-Token", ""
    ).strip()

    # Validate token before Basic authentication
    if supplied:
        if expected and secrets.compare_digest(
            supplied.encode(), expected.encode()
        ):
            return

        raise HTTPException(
            status_code=401,
            detail="Invalid inbox token"
        )

    # Fallback to Basic authentication
    credentials = await auth(request)
    guard(credentials)


# ==========================================
# Database
# ==========================================

def db():
    c = sqlite3.connect(root / "inbox.db")
    c.row_factory = sqlite3.Row
    return c


with db() as c:
    c.execute("""
        CREATE TABLE IF NOT EXISTS files (
            id TEXT PRIMARY KEY,
            name TEXT,
            note TEXT,
            size INTEGER,
            created TEXT
        )
    """)


# ==========================================
# Health check
# ==========================================

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "version": "2.1",
        "token_configured": bool(
            os.getenv("INBOX_TOKEN", "").strip()
        )
    }


# ==========================================
# Web interface
# ==========================================

@app.get(
    "/",
    response_class=HTMLResponse,
    dependencies=[Depends(guard)]
)
def home():
    return Path(__file__).with_name(
        "index.html"
    ).read_text()


# ==========================================
# List files
# Supports token or Basic authentication
# ==========================================

@app.get(
    "/api/files",
    dependencies=[Depends(read_guard)]
)
def listing():
    with db() as c:
        return [
            dict(r) | {
                "download_url":
                    "/api/files/" + r["id"] + "/download"
            }
            for r in c.execute(
                "SELECT * FROM files ORDER BY created DESC"
            )
        ]


# ==========================================
# Upload files
# Requires Basic authentication
# ==========================================

@app.post(
    "/api/files",
    dependencies=[Depends(guard)]
)
async def upload(
    files: list[UploadFile] = File(...),
    note: str = Form("")
):
    out = []

    for f in files:
        ident = uuid.uuid4().hex
        p = root / ident
        size = 0

        try:
            with p.open("wb") as w:
                while chunk := await f.read(1024 * 1024):
                    size += len(chunk)

                    if size > 50 * 1024 * 1024:
                        raise HTTPException(
                            status_code=413,
                            detail="50 MB maximum per file"
                        )

                    w.write(chunk)

            with db() as c:
                c.execute(
                    "INSERT INTO files VALUES (?, ?, ?, ?, ?)",
                    (
                        ident,
                        Path(f.filename or "file").name,
                        note,
                        size,
                        datetime.now(timezone.utc).isoformat()
                    )
                )

            out.append(ident)

        except Exception:
            p.unlink(missing_ok=True)
            raise

    return {"ids": out}


# ==========================================
# Download files
# Supports token or Basic authentication
# ==========================================

@app.get(
    "/api/files/{ident}/download",
    dependencies=[Depends(read_guard)]
)
def download(ident: str):
    with db() as c:
        r = c.execute(
            "SELECT * FROM files WHERE id = ?",
            (ident,)
        ).fetchone()

    if not r:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    return FileResponse(
        root / r["id"],
        filename=r["name"],
        media_type="application/octet-stream"
    )


# ==========================================
# Delete files
# Requires Basic authentication
# ==========================================

@app.delete(
    "/api/files/{ident}",
    dependencies=[Depends(guard)]
)
def delete(ident: str):
    with db() as c:
        r = c.execute(
            "SELECT id FROM files WHERE id = ?",
            (ident,)
        ).fetchone()

        if not r:
            raise HTTPException(
                status_code=404,
                detail="File not found"
            )

        c.execute(
            "DELETE FROM files WHERE id = ?",
            (ident,)
        )

    (root / r["id"]).unlink(missing_ok=True)

    return {"ok": True}
