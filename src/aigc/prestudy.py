"""Pre-study: which reference photos, colour words and prompt wording give the best pictures for one product?

A plan (YAML, see configs/prestudy.example.yaml) names the choices to compare. Each choice is a factor with a few
levels, for example `reference: {none: [], studio: [photo.png]}`. The runner makes pictures for the cells of the
plan, scores each one, and writes a report that says, factor by factor, which level did best and whether the
difference is bigger than chance at this sample size.

Two designs:
  one_at_a_time  the first level of every factor is the baseline; each other level is tried with the rest at baseline.
                 Cheap: 1 + sum(levels - 1) combinations. Misses interactions.
  grid           every combination. Finds interactions; the number of pictures grows fast.

Scores per picture (all optional except the first two, which are free and local):
  seconds, palette_coverage            always
  accepted, prompt_match, unsafe        the pipeline's gate (Seed), unless --no-check
  same_product, judge_score             Seed compares with the plan's `judge_reference` (the approved product photo)
  human                                 1-5, from ratings.csv filled in by a person (the report makes the template)

Runs are resumable: a picture already in results.csv is not made again, so a stopped run costs nothing to restart.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import math
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .byteplus import ArkError, image_cost
from .schemas import GenParams
from .vlm_qa import evaluate, palette_coverage

FIELDS = ["cell", "levels", "scene", "repeat", "file", "model", "seconds", "cost_usd", "palette_coverage", "accepted",
          "prompt_match", "unsafe", "reasons", "same_product", "judge_score", "error"]


@dataclass(frozen=True)
class Cell:
    levels: tuple[tuple[str, str], ...]  # (factor, level) in plan order
    scene: str
    repeat: int

    @property
    def id(self) -> str:
        key = json.dumps([self.levels, self.scene, self.repeat], ensure_ascii=False)
        return hashlib.sha1(key.encode()).hexdigest()[:12]

    def level(self, factor: str) -> str:
        return dict(self.levels)[factor]


class PlanError(ValueError):
    pass


def load_plan(path: str | Path) -> dict:
    import yaml
    path = Path(path)
    plan = yaml.safe_load(path.read_text(encoding="utf-8"))
    plan["_dir"] = path.parent
    for key in ("product", "scenes", "factors"):
        if not plan.get(key):
            raise PlanError(f"the plan needs '{key}'")
    for name in ("reference", "palette", "prompt"):
        if name not in plan["factors"]:
            plan["factors"][name] = {"default": [] if name == "reference" else ("" if name == "palette" else
                                     "photo of a {product} {scene}, {palette}")}
    for name, levels in plan["factors"].items():
        if not isinstance(levels, dict) or not levels:
            raise PlanError(f"factor '{name}' needs at least one named level")
    if plan.get("design", "one_at_a_time") not in ("one_at_a_time", "grid"):
        raise PlanError("design is one_at_a_time or grid")
    for refs in plan["factors"]["reference"].values():
        for ref in refs:
            if not (plan["_dir"] / ref).is_file():
                raise PlanError(f"reference photo not found: {ref}")
    if plan.get("judge_reference") and not (plan["_dir"] / plan["judge_reference"]).is_file():
        raise PlanError(f"judge_reference not found: {plan['judge_reference']}")
    return plan


def combinations(plan: dict) -> list[tuple[tuple[str, str], ...]]:
    factors = plan["factors"]
    names = list(factors)
    if plan.get("design", "one_at_a_time") == "grid":
        return [tuple(zip(names, combo)) for combo in itertools.product(*(list(factors[n]) for n in names))]
    base = {n: next(iter(factors[n])) for n in names}
    out = [tuple(base.items())]
    for n in names:
        for level in list(factors[n])[1:]:
            out.append(tuple({**base, n: level}.items()))
    return out


def cells(plan: dict) -> list[Cell]:
    return [Cell(c, scene, r) for c in combinations(plan) for scene in plan["scenes"]
            for r in range(int(plan.get("repeats", 2)))]


def prompt_for(plan: dict, cell: Cell) -> str:
    f = plan["factors"]
    text = f["prompt"][cell.level("prompt")].format(product=plan["product"], scene=cell.scene,
                                                    palette=f["palette"][cell.level("palette")])
    return " ".join(text.replace(" ,", ",").replace(", ,", ",").split()).strip(" ,")


def references(plan: dict, cell: Cell) -> list[Path]:
    return [plan["_dir"] / r for r in plan["factors"]["reference"][cell.level("reference")]]


def estimate(plan: dict, prices: dict) -> dict:
    """Upper bound in USD at list price, before anything is sent."""
    w, h = plan.get("size", [1024, 1024])
    models = [m for m in prices.get("fallbacks", {}).get("edit", [])] or [prices["defaults"]["edit"]]
    total = 0.0
    for c in cells(plan):
        n = len(references(plan, c))
        costs = [image_cost(m, w, h, n, prices) for m in models]
        total += max([x for x in costs if x is not None] or [prices.get("unpriced_usd", 0.05)])
    return {"pictures": len(cells(plan)), "combinations": len(combinations(plan)), "max_usd": round(total, 3)}


def done(out: Path) -> dict[str, dict]:
    path = out / "results.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {r["cell"]: r for r in csv.DictReader(fh) if not r["error"]}


def _write(out: Path, row: dict) -> None:
    path = out / "results.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in FIELDS})


def run(plan: dict, out: str | Path, make_generator, inspector=None, brand: dict | None = None,
        budget_usd: float | None = None, say=print) -> list[dict]:
    """make_generator(references) -> a SeedreamGenerator (or a stand-in). inspector=None skips the Seed checks."""
    out = Path(out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    have, rows = done(out), []
    budget = budget_usd if budget_usd is not None else float(plan.get("budget_usd", 2.0))
    spent = sum(float(r["cost_usd"] or 0) for r in have.values())
    w, h = plan.get("size", [1024, 1024])
    judge_ref = None
    if inspector is not None and plan.get("judge_reference"):
        with Image.open(plan["_dir"] / plan["judge_reference"]) as im:
            judge_ref = im.convert("RGB")
    gate_brand = None
    if brand is not None:
        gate_brand = {**brand, "qa": {**brand["qa"], "reference_dir": None}}  # same-product is judged separately
    todo = [c for c in cells(plan) if c.id not in have]
    for i, c in enumerate(todo, 1):
        if spent >= budget - 1e-9:
            say(f"budget reached ({spent:.3f} of {budget} USD): stopped, {len(todo) - i + 1} pictures left")
            break
        text, refs = prompt_for(plan, c), references(plan, c)
        row = {"cell": c.id, "levels": json.dumps(dict(c.levels), ensure_ascii=False), "scene": c.scene,
               "repeat": c.repeat, "file": f"{c.id}.png"}
        gen = make_generator(refs)
        t = time.perf_counter()
        try:
            image = gen.generate(GenParams(prompt=text, width=w, height=h))
        except ArkError as exc:
            row["error"] = str(exc)[:200]
            say(f"[{i}/{len(todo)}] {dict(c.levels)} {c.scene}: failed: {exc.code}")
            _write(out, row)
            if exc.code in ("BudgetExceeded", "AuthenticationError") or getattr(exc, "status", 0) in (401, 403):
                break
            continue
        result = gen.results[-1] if getattr(gen, "results", None) else None
        cost = result.cost_usd if result and result.cost_usd is not None else float(plan.get("unpriced_usd", 0.05))
        spent += cost
        path = out / "images" / row["file"]
        image.save(path)
        row |= {"model": getattr(gen, "name", ""), "seconds": round(time.perf_counter() - t, 2), "cost_usd": cost}
        colours = (brand or {}).get("palette", {})
        if colours.get("colors"):
            row["palette_coverage"] = round(palette_coverage(image, colours["colors"], colours.get("max_delta_e", 25)), 4)
        if inspector is not None and gate_brand is not None:
            q = evaluate(path, text, gate_brand, inspector)
            row |= {"accepted": int(q.decision == "accept"), "prompt_match": q.clip_score, "unsafe": q.nsfw_score,
                    "reasons": ";".join(q.reasons)}
        if judge_ref is not None:
            try:
                v = inspector.judge(judge_ref, image)
                row |= {"same_product": int(v["same_product"]), "judge_score": v["score"]}
            except (ArkError, ValueError) as exc:
                row["reasons"] = (row.get("reasons", "") + f";judge_error:{exc}")[:300]
        say(f"[{i}/{len(todo)}] {dict(c.levels)} {c.scene}: {row.get('seconds')} s"
            + (f", accepted {row['accepted']}" if "accepted" in row else "")
            + (f", same product {row['same_product']}" if "same_product" in row else ""))
        _write(out, row)
        rows.append(row)
    return rows


# ---- report -------------------------------------------------------------------------------------------------
METRICS = [("same_product", "same product"), ("accepted", "passed the gate"), ("human", "person's rating (1-5)"),
           ("judge_score", "judge score (1-5)"), ("palette_coverage", "on brand colours"),
           ("prompt_match", "prompt match"), ("seconds", "seconds")]


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load_rows(out: Path) -> list[dict]:
    rows = list(done(out).values())
    ratings = out / "ratings.csv"
    if ratings.exists():
        with ratings.open(encoding="utf-8") as fh:
            human = {r["file"]: _num(r.get("rating")) for r in csv.DictReader(fh)}
        for r in rows:
            r["human"] = human.get(r["file"])
    for r in rows:
        r["_levels"] = json.loads(r["levels"])
    return rows


def _interval(k: float, n: int) -> tuple[float, float]:
    """95% Wilson interval for k successes in n."""
    if n == 0:
        return (0.0, 1.0)
    z, p = 1.96, k / n
    mid, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (round(max(0, mid - half), 2), round(min(1, mid + half), 2))


def summarise(plan: dict, rows: list[dict]) -> dict:
    """Per factor and level: the metrics, and which level leads. 'clear' only when the leader's interval for its
    main rate does not overlap the runner-up's; with a few pictures per level that is rare, and the report says so."""
    out = {}
    base = {n: next(iter(levels)) for n, levels in plan["factors"].items()}
    one_at_a_time = plan.get("design", "one_at_a_time") == "one_at_a_time"
    for factor, levels in plan["factors"].items():
        if len(levels) < 2:
            continue
        table = {}
        for level in levels:
            sel = [r for r in rows if r["_levels"].get(factor) == level
                   and (not one_at_a_time or all(r["_levels"].get(f) == base[f] for f in base if f != factor))]
            stats = {"pictures": len(sel)}
            for key, _ in METRICS:
                vals = [x for x in (_num(r.get(key)) for r in sel) if x is not None]
                if vals:
                    stats[key] = round(statistics.mean(vals), 3) if key != "seconds" else round(statistics.median(vals), 1)
                    stats[f"{key}_n"] = len(vals)
            table[level] = stats
        main = next((k for k in ("same_product", "accepted", "human", "judge_score", "palette_coverage")
                     if sum(k in s for s in table.values()) >= 2), None)
        verdict = {"metric": main, "best": None, "clear": False}
        if main:
            ranked = sorted((lv for lv in table if main in table[lv]), key=lambda lv: -table[lv][main])
            verdict["best"] = ranked[0]
            if main in ("same_product", "accepted") and len(ranked) > 1:
                a, b = (table[ranked[k]] for k in (0, 1))
                lo_a = _interval(a[main] * a[f"{main}_n"], a[f"{main}_n"])[0]
                hi_b = _interval(b[main] * b[f"{main}_n"], b[f"{main}_n"])[1]
                verdict["clear"] = lo_a > hi_b
                verdict["interval_best"] = _interval(a[main] * a[f"{main}_n"], a[f"{main}_n"])
                verdict["interval_next"] = _interval(b[main] * b[f"{main}_n"], b[f"{main}_n"])
        out[factor] = {"levels": table, "verdict": verdict}
    return out


def contact_sheet(rows: list[dict], images: Path, dest: Path, cols: int = 6, cell: int = 192) -> None:
    rows = [r for r in rows if (images / r["file"]).exists()]
    if not rows:
        return
    rows = sorted(rows, key=lambda r: (r["levels"], r["scene"], int(r["repeat"])))
    sheet = Image.new("RGB", (cols * cell, math.ceil(len(rows) / cols) * cell), "white")
    for k, r in enumerate(rows):
        with Image.open(images / r["file"]) as im:
            sheet.paste(im.convert("RGB").resize((cell, cell)), ((k % cols) * cell, (k // cols) * cell))
    sheet.save(dest, quality=85)


def report(plan: dict, out: str | Path) -> Path:
    out = Path(out)
    rows = load_rows(out)
    summary = summarise(plan, rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if not (out / "ratings.csv").exists() and rows:
        with (out / "ratings.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["file", "levels", "scene", "rating"])  # the levels are there to check, not to bias: rate first
            for r in sorted(rows, key=lambda r: r["file"]):
                w.writerow([r["file"], r["levels"], r["scene"], ""])
    contact_sheet(rows, out / "images", out / "sheet.jpg")
    names = dict(METRICS)
    lines = [f"# Pre-study: {plan.get('name', plan['product'])}", "",
             f"{len(rows)} pictures, design `{plan.get('design', 'one_at_a_time')}`, "
             f"spent {sum(_num(r['cost_usd']) or 0 for r in rows):.3f} USD (unpriced models counted at an estimate).", ""]
    for factor, s in summary.items():
        v = s["verdict"]
        lines += [f"## {factor}", ""]
        metrics = [k for k, _ in METRICS if any(k in st for st in s["levels"].values())]
        lines.append("| level | pictures | " + " | ".join(names[k] for k in metrics) + " |")
        lines.append("|---" * (2 + len(metrics)) + "|")
        for level, st in s["levels"].items():
            mark = " **(best)**" if level == v["best"] else ""
            cells_ = [str(st.get(k, "")) for k in metrics]
            lines.append(f"| {level}{mark} | {st['pictures']} | " + " | ".join(cells_) + " |")
        if v["metric"]:
            if v.get("interval_best"):
                how = ("clear: the 95% ranges do not overlap" if v["clear"] else
                       f"**not clear**: ranges {v['interval_best']} and {v['interval_next']} overlap; more pictures needed")
            else:
                how = "ranked by the mean; no range for this measure"
            lines += ["", f"Best by {names[v['metric']]}: `{v['best']}` ({how})."]
        lines.append("")
    lines += ["Rate the pictures in `ratings.csv` (1-5) and run the report again to add a person's view.",
              "The sheet `sheet.jpg` shows every picture, sorted by combination."]
    path = out / "REPORT.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
