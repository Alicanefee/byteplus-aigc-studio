"""Pre-study and reference checks, with a fake Seedream and a fake Seed: nothing is sent."""
import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image, ImageDraw, ImageFilter

from aigc import prestudy, refcheck
from aigc.byteplus import ArkError, ArkImage
from aigc.config import ROOT, brand_rules

EXAMPLE = ROOT / "examples" / "prestudy"


# ---- reference photo checks ---------------------------------------------------------------------------------
def product_photo(path, size=1200, background="#E8E4DE", blur=0, busy=False):
    im = Image.new("RGB", (size, size), background)
    d = ImageDraw.Draw(im)
    if busy:
        rng = np.random.default_rng(1)
        blocks = rng.integers(0, 255, (12, 12, 3), dtype=np.uint8)  # a cluttered scene: big patches of colour
        im = Image.fromarray(blocks).resize((size, size), Image.NEAREST)
        d = ImageDraw.Draw(im)
    d.ellipse((size * .3, size * .3, size * .7, size * .8), fill="#1F3A34", outline="#000000", width=6)
    d.rectangle((size * .68, size * .45, size * .8, size * .6), outline="#6B3E26", width=12)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    im.save(path)
    return path


def test_a_clean_product_photo_passes(tmp_path):
    r = refcheck.check(product_photo(tmp_path / "a.png"), brand_rules()["palette"]["colors"])
    assert r.ok, r.warnings
    assert len(r.dominant) >= 2 and r.palette_coverage is not None


@pytest.mark.parametrize("kw, word", [({"size": 600}, "small"), ({"blur": 6}, "blurred"),
                                      ({"busy": True}, "busy background"), ({"background": "#050505"}, "dark")])
def test_common_problems_are_named(tmp_path, kw, word):
    r = refcheck.check(product_photo(tmp_path / "a.png", **kw))
    assert any(word in w for w in r.warnings), r.warnings


def test_the_example_photos_pass():
    assert all(r["ok"] for r in refcheck.check_folder(EXAMPLE))


# ---- pre-study ----------------------------------------------------------------------------------------------
class FakeGenerator:
    """Draws the product only when a reference was given, so 'reference' should win; colour words tint it."""

    def __init__(self, refs, fail_on=None):
        self.refs, self.results, self.name, self.fail_on = refs, [], "byteplus:fake", fail_on

    def generate(self, p):
        if self.fail_on and self.fail_on in p.prompt:
            raise ArkError("InputTextSensitiveContentDetected", "refused", 400)
        im = Image.new("RGB", (p.width, p.height), "#C89F7B" if "brown" in p.prompt else "#8899AA")
        if self.refs:
            ImageDraw.Draw(im).ellipse((20, 20, 60, 60), fill="#1F3A34")
        self.results.append(ArkImage(im, "fake", 0.01, 0.02, {}))
        return im


class FakeInspector:
    name = "fake"

    def __init__(self):
        self.judged = 0

    def ask(self, image, question):
        return json.dumps(dict(product_visible=True, logo_area_clear=True, no_unwanted_text=True,
                               no_deformation=True, style_match=True, caption_tr="t", caption_en="e", tags=["a", "b", "c"]))

    def clip_score(self, image, prompt):
        return 0.9

    def nsfw_score(self, image):
        return 0.0

    def judge(self, reference, image):
        self.judged += 1
        same = image.getpixel((40, 40)) == (31, 58, 52)
        return {"same_product": same, "score": 5 if same else 2}


@pytest.fixture
def plan(tmp_path):
    for f in EXAMPLE.glob("*.jpg"):
        shutil.copy(f, tmp_path)
    p = yaml.safe_load((EXAMPLE / "plan.yaml").read_text(encoding="utf-8"))
    p["size"] = [96, 96]
    (tmp_path / "plan.yaml").write_text(yaml.safe_dump(p), encoding="utf-8")
    return prestudy.load_plan(tmp_path / "plan.yaml")


def test_one_at_a_time_is_cheaper_than_the_grid(plan):
    assert len(prestudy.combinations(plan)) == 1 + 2 + 2 + 2
    assert len(prestudy.combinations({**plan, "design": "grid"})) == 27
    assert prestudy.estimate(plan, {"defaults": {"edit": "x"}, "image_models": {}, "unpriced_usd": 0.05}) == {
        "pictures": 28, "combinations": 7, "max_usd": 1.4}


def test_prompts_are_filled_and_tidy(plan):
    c = prestudy.Cell((("reference", "none"), ("palette", "none"), ("prompt", "plain")), "on a table", 0)
    assert prestudy.prompt_for(plan, c) == f"photo of a {plan['product']} on a table"
    assert prestudy.references(plan, c) == []


def test_bad_plans_are_refused(tmp_path):
    (tmp_path / "p.yaml").write_text(yaml.safe_dump({"product": "cup", "scenes": ["x"],
                                                     "factors": {"reference": {"a": ["missing.jpg"]}}}))
    with pytest.raises(prestudy.PlanError, match="not found"):
        prestudy.load_plan(tmp_path / "p.yaml")


def test_run_report_and_resume(plan, tmp_path):
    out, insp = tmp_path / "out", FakeInspector()
    rows = prestudy.run(plan, out, lambda refs: FakeGenerator(refs), insp, brand_rules(), say=lambda *_: None)
    assert len(rows) == 28 and insp.judged == 28
    # a second run makes nothing new and costs nothing
    assert prestudy.run(plan, out, lambda refs: FakeGenerator(refs), insp, brand_rules(), say=lambda *_: None) == []
    path = prestudy.report(plan, out)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    ref = summary["reference"]
    assert ref["verdict"]["metric"] == "same_product" and ref["verdict"]["best"] in ("studio", "studio+table")
    assert ref["levels"]["none"]["same_product"] == 0
    assert ref["levels"]["studio"]["pictures"] == 4  # one-at-a-time: only the pictures that vary this factor
    assert summary["palette"]["verdict"]["metric"] == "same_product"
    text = path.read_text(encoding="utf-8")
    assert "## reference" in text and "(best)" in text
    assert (out / "sheet.jpg").exists() and (out / "ratings.csv").exists()


def test_a_tie_or_a_small_gap_is_not_called_clear(plan, tmp_path):
    out = tmp_path / "out"
    prestudy.run(plan, out, lambda refs: FakeGenerator(refs), FakeInspector(), brand_rules(), say=lambda *_: None)
    v = prestudy.summarise(plan, prestudy.load_rows(out))["reference"]["verdict"]
    assert v["clear"] is False  # studio and studio+table both 4/4: a tie
    lo, _ = prestudy._interval(3, 4)
    _, hi = prestudy._interval(1, 4)
    assert lo < hi  # 3/4 against 1/4 overlaps: the playbook's example
    assert prestudy._interval(7, 8)[0] > prestudy._interval(0, 8)[1]  # the measured reference result is clear


def test_person_ratings_are_used(plan, tmp_path):
    out = tmp_path / "out"
    prestudy.run(plan, out, lambda refs: FakeGenerator(refs), None, brand_rules(), say=lambda *_: None)
    prestudy.report(plan, out)
    rows = list(csv.DictReader((out / "ratings.csv").open(encoding="utf-8")))
    for r in rows:
        r["rating"] = "5" if "short" in r["levels"] else "2"
    with (out / "ratings.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, rows[0])
        w.writeheader()
        w.writerows(rows)
    summary = prestudy.summarise(plan, prestudy.load_rows(out))
    assert summary["prompt"]["verdict"] == {"metric": "human", "best": "short", "clear": False}


def test_budget_and_refusals(plan, tmp_path):
    out = tmp_path / "out"
    rows = prestudy.run(plan, out, lambda refs: FakeGenerator(refs), None, brand_rules(), budget_usd=0.1,
                        say=lambda *_: None)
    assert len(rows) == 5  # 0.02 each
    out2 = tmp_path / "out2"
    prestudy.run(plan, out2, lambda refs: FakeGenerator(refs, fail_on="window"), None, brand_rules(),
                 say=lambda *_: None)
    failed = [r for r in csv.DictReader((out2 / "results.csv").open(encoding="utf-8")) if r["error"]]
    assert len(failed) == 14 and len(prestudy.done(out2)) == 14  # refused pictures are tried again next run


def test_cli_plan_and_dry_run_send_nothing(capsys, monkeypatch):
    import prestudy as cli  # scripts/prestudy.py
    monkeypatch.delenv("ARK_API_KEY", raising=False)
    assert cli.main(["plan", str(EXAMPLE / "plan.yaml"), "--out", "unused"]) == 0
    assert cli.main(["run", str(EXAMPLE / "plan.yaml"), "--out", "unused"]) == 0
    assert "Nothing was sent" in capsys.readouterr().out
    assert not Path("unused").exists()
