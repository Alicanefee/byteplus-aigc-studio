"""Run one Turkish brief from the command line, up to a person's decision and export.

    python scripts/run_brief.py "Sonbahar için sıcak bir kahvaltı masasında fincan" --by "Ad Soyad" --mock
    python scripts/run_brief.py "..." --by "Ad Soyad" --ref data/reference/cup.png   # BytePlus, needs ARK_API_KEY
"""
from __future__ import annotations

import argparse
import json
import sys

from aigc.generators import MockGenerator
from aigc.orchestrator import Orchestrator
from aigc.vlm_qa import ScriptedInspector

GOOD = dict(product_visible=True, logo_area_clear=True, no_unwanted_text=True, no_deformation=True,
            style_match=True, caption_tr="(demo)", caption_en="(demo)", tags=["demo"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("brief")
    ap.add_argument("--by", required=True, help="name written to the audit log")
    ap.add_argument("--ref", action="append", default=[], help="approved product photo (repeat for more)")
    ap.add_argument("--mock", action="store_true", help="no key, no bill: placeholder images, scripted checks")
    ap.add_argument("--stop-at-approval", action="store_true", help="for notebooks: print the run id and stop")
    a = ap.parse_args()

    if a.mock:
        print("MOCK RUN: placeholder image; the first check is scripted to fail, to show a retry.\n")
        o = Orchestrator(MockGenerator(), ScriptedInspector([{**GOOD, "no_deformation": False}, GOOD]))
    else:
        from aigc.ark_inspector import ArkInspector
        from aigc.byteplus import SeedreamGenerator
        from aigc.config import brand_rules
        inspector = ArkInspector()
        o = Orchestrator(SeedreamGenerator(references=a.ref, trigger=brand_rules()["brand"]["trigger"]),
                         inspector, llm=inspector.complete)

    s = o.run(o.start(a.brief, a.by)["run_id"])
    run = s["run_id"]
    while s["state"] in ("AWAITING_APPROVAL", "MANUAL_REVIEW"):
        print(f"{s['state']} after {s['attempts']} attempt(s). Image: runs/{run}/{s['image']}")
        print("Report:", json.dumps(s["report"], ensure_ascii=False))
        if a.stop_at_approval:
            return
        choice = input("approve / request_changes / reject: ").strip()
        try:
            o.decide(run, choice, a.by)
        except Exception as exc:
            print(exc)
            s = o.status(run)
            continue
        s = o.run(run)
    if s["state"] == "APPROVED":
        s = o.export(run)
    print("\nAudit log:")
    for r in o.log(run).verify():
        print(f"  {r['seq']:>2}  {r['ts']}  {r['actor']:<12} {r['event']:<16} -> {r['to']:<18} {r['this_hash'][:10]}")
    print("Final:", s["state"], s.get("export", ""), s.get("error", ""))


if __name__ == "__main__":
    main()
