"""Review page for the art director. Every user has a personal token, so every vote has a name."""
from __future__ import annotations

import hashlib
import json
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel

from aigc.audit import AuditError

from .engine import Engine
from .project import ProjectError
from .store import StoreError

ROLES = ("director", "viewer")


class Users:
    """work/users.json holds only hashes; the token is shown once, when it is made."""

    def __init__(self, root: Path):
        self.path = Path(root) / "work" / "users.json"

    def all(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def add(self, name: str, role: str) -> str:
        if role not in ROLES or not name.strip() or ":" in name or name == "system":
            raise ProjectError("bad name or role")
        token = secrets.token_urlsafe(18)
        users = self.all() | {name: {"role": role, "token_sha256": hashlib.sha256(token.encode()).hexdigest()}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")
        return token

    def check(self, name: str, token: str) -> dict | None:
        user = self.all().get(name)
        given = hashlib.sha256(token.encode()).hexdigest()
        ok = secrets.compare_digest(given, user["token_sha256"] if user else "0" * 64)
        return {"name": name, "role": user["role"]} if user and ok else None


class VoteBody(BaseModel):
    id: str
    vote: str
    note: str = ""


class ShortlistBody(BaseModel):
    id: str
    on: bool


def create_app(engine: Engine) -> FastAPI:
    app = FastAPI(title="Pre-shoot lookbook", docs_url=None, redoc_url=None, openapi_url=None)
    basic, users, store = HTTPBasic(), Users(engine.ws.root), engine.store

    def me(cred: HTTPBasicCredentials = Depends(basic)) -> dict:
        user = users.check(cred.username, cred.password)
        if user is None:
            raise HTTPException(401, "wrong name or token", {"WWW-Authenticate": "Basic"})
        return user

    def writer(request: Request, user: dict = Depends(me)) -> dict:
        # other sites can make a browser send the password, but cannot add this header
        if request.headers.get("x-lookbook") != "1":
            raise HTTPException(403, "missing header")
        return user

    def director(user: dict = Depends(writer)) -> dict:
        if user["role"] != "director":
            raise HTTPException(403, "only an art director can do this")
        return user

    @app.exception_handler(StoreError)
    @app.exception_handler(ProjectError)
    async def refused(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(AuditError)
    async def damaged(request, exc):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": f"the audit log is damaged: {exc}"}, 500)

    @app.middleware("http")
    async def headers(request, call_next):
        r = await call_next(request)
        r.headers.update({"Cache-Control": "no-store", "X-Frame-Options": "DENY",
                          "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
        return r

    def visible(s: dict) -> dict:
        allowed = engine.allowed(s)
        return {i: p for i, p in s["pictures"].items()
                if p["talent"] in allowed and p["check"] and not p["check"]["hidden"]
                and store.image_path(i).exists()}

    @app.get("/")
    def home(user: dict = Depends(me)):
        return FileResponse(Path(__file__).parent / "static" / "index.html")

    @app.get("/api/project")
    def project(user: dict = Depends(me)):
        s, pr = store.state(), engine.ws.project
        shown = visible(s)
        return {"title": pr.title, "user": user, "spent_usd": s["spent_usd"], "budget_usd": pr.budget_usd,
                "talents": {t.id: t.name for t in pr.talents}, "looks": {x.id: x.name for x in pr.looks},
                "shortlist": [i for i in s["shortlist"] if i in shown], "signed": s["signed"],
                "hidden": len(s["pictures"]) - len(shown),
                "pictures": [{k: p[k] for k in ("id", "talent", "look", "n", "votes")}
                             | {"flags": p["check"]["flags"], "face_match": p["check"]["face_match"]}
                             for p in shown.values()]}

    @app.get("/images/{variant_id}")
    def image(variant_id: str, user: dict = Depends(me)):
        if variant_id not in visible(store.state()):
            raise HTTPException(404)
        return FileResponse(store.image_path(variant_id))

    @app.get("/originals/{talent_id}")
    def original(talent_id: str, user: dict = Depends(me)):
        if talent_id not in engine.allowed(store.state()):
            raise HTTPException(404)
        return FileResponse(engine.ws.path(next(t.photo for t in engine.ws.project.talents if t.id == talent_id)))

    def must_see(variant_id: str) -> None:
        if variant_id not in visible(store.state()):
            raise HTTPException(404, "no such picture")

    @app.post("/api/vote")
    def vote(body: VoteBody, user: dict = Depends(writer)):
        must_see(body.id)
        store.vote(user["name"], body.id, body.vote, body.note)
        return {"ok": True}

    @app.post("/api/shortlist")
    def shortlist(body: ShortlistBody, user: dict = Depends(director)):
        must_see(body.id)
        store.shortlist(user["name"], body.id, body.on)
        return {"ok": True}

    @app.post("/api/sign")
    def sign(user: dict = Depends(director)):
        store.sign(user["name"])
        return {"ok": True}

    @app.post("/api/export")
    def export(user: dict = Depends(director)):
        return {"folder": str(engine.export(user["name"]))}

    return app
