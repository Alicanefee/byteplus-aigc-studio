"""lookbook check | plan | run | serve | user | export | revoke | demo"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from aigc.audit import AuditError
from aigc.byteplus import ArkClient, ArkError

from .engine import Engine
from .project import PRICES, ProjectError, Workspace
from .server import ROLES, Users, create_app
from .store import StoreError


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lookbook")
    sub = ap.add_subparsers(dest="command", required=True)

    def command(name, help):
        p = sub.add_parser(name, help=help)
        p.add_argument("folder", type=Path)
        return p
    command("check", "are the photos and consents in order?")
    command("plan", "what would be made, and what would it cost? (free)")
    run = command("run", "make and check the pictures")
    run.add_argument("--mock", action="store_true", help="placeholders; free, sends nothing")
    run.add_argument("--yes", action="store_true", help="do not ask before spending money")
    serve = command("serve", "open the review page")
    serve.add_argument("--port", type=int, default=8080)
    serve.add_argument("--host", default="127.0.0.1")
    user = command("user", "add a person, or give them a new token")
    user.add_argument("name")
    user.add_argument("--role", choices=ROLES, default="viewer")
    command("export", "save the signed shortlist").add_argument("--by", required=True)
    revoke = command("revoke", "consent withdrawn: delete everything made of a person")
    revoke.add_argument("talent")
    revoke.add_argument("--by", required=True)
    command("demo", "create a demo project with drawn figures")
    return ap


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    a = parser().parse_args(argv)
    try:
        return act(a)
    except (ProjectError, StoreError, AuditError, ArkError) as exc:
        print(exc, file=sys.stderr)
        return 1


def act(a) -> int:
    if a.command == "demo":
        from .demo import create
        create(a.folder)
        print(f"Demo project in {a.folder}. Next: lookbook run {a.folder} --mock")
        return 0
    ws = Workspace(a.folder)
    if a.command == "user":
        print(f"Token for {a.name} (shown only once): {Users(ws.root).add(a.name, a.role)}")
        return 0
    engine = Engine(ws)
    if a.command == "serve":
        import uvicorn
        if not Users(ws.root).all():
            raise ProjectError(f"add a person first: lookbook user {a.folder} NAME --role director")
        print(f"http://{a.host}:{a.port}")
        uvicorn.run(create_app(engine), host=a.host, port=a.port, log_level="warning")
    elif a.command == "export":
        print(engine.export(a.by))
    elif a.command == "revoke":
        r = engine.revoke(a.by, a.talent)
        print(f"Deleted {r['pictures']} pictures, {r['exports']} exports and the original photo.\n"
              "Still to do by hand: backups, files already sent to others, and the entry in project.yaml.")
    else:
        plan = engine.plan()
        print(f"Project is in order. {len(plan['todo'])} pictures to make, about {plan['cost_usd']} USD at list price "
              f"(spent {plan['spent_usd']} of {plan['budget_usd']}).")
        if a.command == "plan":
            for v in plan["todo"]:
                print(f"  {v.talent.id} / {v.look.id} / {v.n}  {v.size[0]}x{v.size[1]}  {engine.cost(v)} USD")
        if a.command == "run":
            if a.mock:
                from .demo import MockClient
                engine.client = MockClient()
            else:
                engine.client = ArkClient(prices=PRICES)
                if plan["todo"] and not a.yes and input("Photos will be sent to BytePlus. Continue? yes/no: ") != "yes":
                    return 1
            engine.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
