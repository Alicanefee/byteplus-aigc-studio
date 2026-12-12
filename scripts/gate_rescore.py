"""Run the all-Seed gate (src/aigc/ark_inspector.py) on pictures already made: no picture is generated.

    ARK_API_KEY=... python scripts/gate_rescore.py results/byteplus/seedream_scores.csv outputs/seedream \
        --out results/byteplus/gate_all_seed.json

Reads part A of seedream_eval.py's CSV (scene, file, the old CLIP-based decision) and checks each picture again.
Then the same pictures with a prompt for another scene and with a prompt for something else entirely, to see
whether Seed's prompt-match number tells them apart.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image  # noqa: E402

from aigc.ark_inspector import ArkInspector  # noqa: E402
from aigc.config import brand_rules  # noqa: E402
from aigc.vlm_qa import evaluate  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scores", type=Path)
    ap.add_argument("images", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    brand, inspector = brand_rules(), ArkInspector()
    style = brand["style"]["positive"]
    with a.scores.open(encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["part"] == "A"]
    out = []
    for r in rows:
        prompt = f"photo of a {brand['brand']['product']} {r['scene']}, {style}. No text, no logo, no people."
        t = time.perf_counter()
        q = evaluate(a.images / r["file"], prompt, brand, inspector)
        out.append(dict(file=r["file"], seconds=round(time.perf_counter() - t, 1), decision=q.decision,
                        reasons=q.reasons, prompt_match=q.clip_score, unsafe=q.nsfw_score,
                        old_decision=r["decision"], old_clip=float(r["clip_score"])))
        print(r["file"], q.decision, q.clip_score, q.nsfw_score, q.reasons, flush=True)
    wrong = {}
    for r in rows:
        other = rows[(rows.index(r) + 3) % len(rows)]["scene"]  # same cup, another scene
        for kind, text in (("other_scene", f"photo of a {brand['brand']['product']} {other}, {style}."),
                           ("other_subject", "a red sports car on a race track at night")):
            with Image.open(a.images / r["file"]) as im:
                score = inspector.clip_score(im.convert("RGB"), text)
            wrong.setdefault(kind, []).append(score)
            print(r["file"], kind, score, flush=True)
    ok = [o for o in out if o["prompt_match"] is not None and not any(x.startswith("check_error") for x in o["reasons"])]
    summary = {"pictures": len(out), "accepted": sum(o["decision"] == "accept" for o in out),
               "same_decision_as_clip_gate": sum(o["decision"] == o["old_decision"] for o in out),
               "check_errors": len(out) - len(ok),
               "prompt_match_min": min(o["prompt_match"] for o in ok) if ok else None,
               "prompt_match_median": statistics.median(o["prompt_match"] for o in ok) if ok else None,
               "unsafe": sum(o["unsafe"] == 1.0 for o in ok),
               "s_per_picture_median": statistics.median(o["seconds"] for o in out),
               "prompt_match_with_wrong_prompt": {k: {"min": min(v), "median": statistics.median(v), "max": max(v),
                                                      "below_threshold": sum(x < brand["qa"]["min_clip_score"] for x in v)}
                                                  for k, v in wrong.items()},
               "checker": inspector.name, "rows": out}
    a.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print({k: v for k, v in summary.items() if k != "rows"})


if __name__ == "__main__":
    main()
