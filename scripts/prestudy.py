"""Pre-study: find out which reference photos, colour words and prompt wording work best for one product.

    python scripts/prestudy.py check examples/prestudy                      # free: are the photos good references?
    python scripts/prestudy.py plan examples/prestudy/plan.yaml            # free: combinations, pictures, max cost
    python scripts/prestudy.py run examples/prestudy/plan.yaml --live      # makes pictures; needs ARK_API_KEY
    python scripts/prestudy.py run examples/prestudy/plan.yaml --live --no-check   # pictures only, judge them by eye
    python scripts/prestudy.py report examples/prestudy/plan.yaml          # free: REPORT.md, sheet.jpg, ratings.csv

Without --live, `run` prints what it would send and stops. See docs/PLAYBOOK.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aigc import prestudy, refcheck  # noqa: E402
from aigc.config import ROOT, brand_rules, load_yaml  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("folder", type=Path)
    for name in ("plan", "run", "report"):
        p = sub.add_parser(name)
        p.add_argument("plan", type=Path)
        p.add_argument("--out", type=Path, help="default: 'out' in the plan")
    sub.choices["run"].add_argument("--live", action="store_true", help="really send requests (costs money)")
    sub.choices["run"].add_argument("--no-check", action="store_true", help="skip the Seed checks")
    sub.choices["run"].add_argument("--thinking-off", action="store_true", help="faster Seed checks, a little less exact")
    a = ap.parse_args(argv)

    brand = brand_rules()
    if a.cmd == "check":
        reports = refcheck.check_folder(a.folder, brand["palette"]["colors"])
        for r in reports:
            print(("OK   " if r["ok"] else "LOOK ") + r["file"], f"{r['width']}x{r['height']}",
                  f"sharp {r['sharpness']}", f"edges {r['border_spread']}", f"brand colours {r['palette_coverage']}",
                  "dominant " + " ".join(r["dominant"]))
            for w in r["warnings"]:
                print("       -", w)
        return 0 if all(r["ok"] for r in reports) else 1

    plan = prestudy.load_plan(a.plan)
    out = a.out or (ROOT / plan.get("out", f"outputs/prestudy/{plan.get('name', 'study')}"))
    prices = load_yaml("configs/byteplus.yaml")
    if a.cmd == "plan" or (a.cmd == "run" and not a.live):
        est = prestudy.estimate(plan, prices)
        have = len(prestudy.done(out))
        print(json.dumps(est | {"already_made": have, "budget_usd": plan.get("budget_usd", 2.0), "out": str(out)},
                         indent=2))
        if a.cmd == "run":
            first = prestudy.cells(plan)[0]
            print("first request:", prestudy.prompt_for(plan, first), "| references:",
                  [p.name for p in prestudy.references(plan, first)])
            print("Nothing was sent. Add --live to make the pictures.")
        return 0
    if a.cmd == "report":
        print(prestudy.report(plan, out))
        return 0

    from aigc.ark_inspector import ArkInspector
    from aigc.byteplus import ArkClient, SeedreamGenerator
    budget = float(plan.get("budget_usd", 2.0))
    client = ArkClient(prices=prices, max_usd=budget)  # the client's own cap backs up the runner's
    inspector = None if a.no_check else ArkInspector(client=client, thinking=False if a.thinking_off else None)
    subject = plan.get("subject", "product")

    def make(refs):
        return SeedreamGenerator(client=client, references=refs, subject=subject)

    prestudy.run(plan, out, make, inspector, brand, budget)
    print(prestudy.report(plan, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
