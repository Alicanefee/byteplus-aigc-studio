"""What happened in a project. Everything is replayed from one hash-chained log."""
from __future__ import annotations

import threading
from pathlib import Path

from aigc.audit import AuditLog

VOTES = ("yes", "maybe", "no")


class StoreError(RuntimeError):
    pass


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.images = self.root / "work" / "images"
        self.log = AuditLog(self.root / "work" / "audit.jsonl")
        self._lock = threading.Lock()

    def add(self, actor: str, event: str, **data) -> None:
        with self._lock:
            self.log.append(actor, event, data)

    def image_path(self, variant_id: str) -> Path:
        return self.images / f"{variant_id}.png"

    def state(self) -> dict:
        s = {"pictures": {}, "shortlist": [], "signed": None, "revoked": set(), "spent_usd": 0.0}
        for r in self.log.verify():
            d, event = r["data"], r["event"]
            s["spent_usd"] += d.get("cost_usd") or 0
            if event == "generated":
                s["pictures"][d["id"]] = {**d, "check": None, "votes": {}}
            elif event == "checked" and d["id"] in s["pictures"]:
                s["pictures"][d["id"]]["check"] = d
            elif event == "voted" and d["id"] in s["pictures"]:
                s["pictures"][d["id"]]["votes"][r["actor"]] = {"vote": d["vote"], "note": d["note"]}
            elif event == "shortlisted":
                s["shortlist"] = [x for x in s["shortlist"] if x != d["id"]] + ([d["id"]] if d["on"] else [])
                s["signed"] = None  # any change needs a new signature
            elif event == "signed":
                s["signed"] = {"by": r["actor"], "at": r["ts"], "ids": d["ids"]}
            elif event == "revoked":
                s["revoked"].add(d["talent"])
                gone = {i for i, p in s["pictures"].items() if p["talent"] == d["talent"]}
                s["pictures"] = {i: p for i, p in s["pictures"].items() if i not in gone}
                if gone & set(s["shortlist"]):
                    s["signed"] = None
                s["shortlist"] = [i for i in s["shortlist"] if i not in gone]
        s["spent_usd"] = round(s["spent_usd"], 4)
        return s

    # ---- people's decisions --------------------------------------------------
    def _selectable(self, variant_id: str) -> dict:
        p = self.state()["pictures"].get(variant_id)
        if p is None:
            raise KeyError(variant_id)
        if not p["check"] or p["check"]["hidden"]:
            raise StoreError("this picture has not passed the decency check")
        return p

    def vote(self, actor: str, variant_id: str, vote: str, note: str = "") -> None:
        if vote not in VOTES:
            raise StoreError(f"vote must be one of {VOTES}")
        self._selectable(variant_id)
        self.add(actor, "voted", id=variant_id, vote=vote, note=note[:500])

    def shortlist(self, actor: str, variant_id: str, on: bool) -> None:
        if on:
            self._selectable(variant_id)
        self.add(actor, "shortlisted", id=variant_id, on=on)

    def sign(self, actor: str) -> None:
        ids = self.state()["shortlist"]
        if not ids:
            raise StoreError("the shortlist is empty")
        self.add(actor, "signed", ids=ids)
